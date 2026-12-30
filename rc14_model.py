"""RC14 shadow model. No test outcomes in fitting, routing or thresholds."""
from collections import defaultdict,deque
from datetime import date
from itertools import groupby
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from rc4_daily import LABELS
from rc5_engine import actual,loss,norm,binary,validate
from rc5_daily import stats
from rc6_engine import shots
from rc11_model import aligned
from rc12_model import form
from rc12_metrics import lower
from rc13_model import profiles,prepare

CORNERS=[m for m in LABELS if m.startswith('CORNER')]
GOALS=[m for m in LABELS if m.startswith('OU')]

def workload(rows):
    """Club rest and load refer to available league fixtures only."""
    past=defaultdict(lambda:deque(maxlen=15))
    out=[]
    for day,block in groupby(rows,lambda x:x[0]):
        n=date.fromisoformat(day).toordinal()
        update=[]
        for _,league,h,a,_,score in block:
            features=[]
            for i,team in enumerate((h,a)):
                q=past[league,team]
                days=[n-v[0] for v in q]
                features.extend([min(days[-1],28) if days else 7,
                    sum(d<=7 for d in days),sum(d<=14 for d in days),
                    (25+sum(v[1] for v in q))/(5+len(q)),(25+sum(v[2] for v in q))/(5+len(q))])
                if score is not None:
                    update.append((q,(n,score[4+i],score[5-i])))
            out.append(features)
        for q,obs in update:
            q.append(obs)
    return np.asarray(out,float)

def experts(rows,box):
    train=np.array([r[4] in ('2223','2324','2425') for r in rows])
    x=np.column_stack((form(rows,box),profiles(rows),workload(rows)))
    z=StandardScaler().fit(x[train]).transform(x)
    scores=np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    y=actual(scores)
    def fit(labels,mask=train):
        return LogisticRegression(C=.004,max_iter=500).fit(z[mask],labels[mask]).predict_proba(z[~train])
    # A separate draw classifier, then win probabilities conditional on a decisive game.
    final=y['1X2']
    xrate=fit((final==1).astype(int))[:,1]
    winner=fit(final,train & (final!=1))
    ft=np.column_stack((winner[:,0]*(1-xrate),xrate,winner[:,1]*(1-xrate)))
    half=y['HTFT']//3
    transitions=np.stack([fit(final,train & (half==i)) for i in range(3)],axis=1)
    joint=(fit(half)[:,:,None]*transitions).reshape(-1,9)
    out={'1X2':ft,'HTFT':aligned(.7*joint+.3*fit(y['HTFT']),ft),'BTTS':fit(y['BTTS'])}
    for fields,lines,edges in [((0,1),GOALS,[2,3,4]),((4,5),CORNERS,[9,10,11])]:
        # One ordered distribution per family prevents crossing lines.
        classes=np.digitize(scores[:,fields].sum(1),edges)
        p=fit(classes)
        for i,m in enumerate(lines):
            out[m]=binary(p[:,i+1:].sum(1))
    return out

def calibrate(p,y,lg,learn):
    result=p.copy()
    for code in sorted(set(lg[learn])):
        subset=lg==code
        use=subset & learn
        residual=np.eye(p.shape[1])[y[use]]-p[use]
        shift=residual.sum(0)/(use.sum()+250)
        result[subset]=norm(np.maximum(.00001,p[subset]+shift))
    return result

def mix(base,candidates,y,a,b):
    # Select one candidate on A. B may only veto it.
    def ll(p,use):
        return float(loss(p[use],y[use]))
    name=min(candidates,key=lambda k:ll(candidates[k],a))
    p=candidates[name]
    gain=[ll(base,u)-ll(p,u) for u in (a,b)]
    accept=min(gain)>.00001
    return (p if accept else base),dict(model=name if accept else 'RC12',trial=name,gain=gain)

def selection(p,y,learn,a,b):
    top=p.argmax(1)
    score=p.max(1)
    common=int(np.bincount(y[learn]).argmax())
    def check(mask,cut):
        use=mask & (score>=cut)
        n=int(use.sum())
        hits=int((top[use]==y[use]).sum())
        edge=hits-int((y[use]==common).sum())
        share=max(np.bincount(top[use],minlength=p.shape[1]))/max(1,n)
        return dict(n=n,hits=hits,edge=edge,lower=lower(hits,n),dominant=float(share),
                    ok=bool(n>=50 and edge>=2 and share<.98))
    options=[]
    for cut in np.unique(np.quantile(score[learn],[0,.25,.5,.65,.8,.9,.95])):
        r=check(a,cut)
        if r['ok']:
            options.append((r['lower']+.08*(r['n']/a.sum())**.5,float(cut)))
    cut=max(options,default=(0.,2.))[1]
    confirm=check(b,cut)
    return dict(cut=cut,enabled=bool(options and confirm['ok']),fit=check(a,cut),confirm=confirm,
                base=float((y[learn]==common).mean()))

def pick(q,rules,blocked=()):
    choices={}
    ranks={}
    for m,v in q.items():
        rule=rules[m]
        top=max(v,key=v.get)
        reason=('Canlı izleme' if m in blocked else 'Doğrulama veya yön çeşitliliği yetersiz'
                if not rule['enabled'] else 'Olasılık eşik altında' if v[top]<rule['cut'] else '')
        choices[m]=dict(top=top,prob=v[top],reason=reason,listed=False)
        if not reason:
            ranks[m]=rule['confirm']['lower']-rule['base']+.25*(v[top]-rule['cut'])
    if ranks and max(ranks.values())>0:
        choices[max(ranks,key=ranks.get)]['listed']=True
    for m in ranks:
        if not choices[m]['listed']:
            choices[m]['reason']='Puan yetersiz veya daha güçlü seçim var'
    return choices

def run(history,hashes,keys):
    rows,days,lg,y,w,models,*_=prepare(history,hashes,keys)
    learn,a,b,test,future=w
    full=sorted(history+[(*k,'future',None) for k in keys],key=lambda r:r[:4])
    if [r[:4] for r in full if r[4] in ('2526','2627','future')]!=[r[:4] for r in rows]:
        raise ValueError('RC14 fixture alignment')
    expert=experts(full,shots(hashes))
    out,routes={},{}
    for m in LABELS:
        base=models['RC12'][m]
        trials={'RC10':models['RC10'][m],'RC11':models['RC11'][m],'RC14':expert[m]}
        if m in models['Geçiş']:
            trials['Geçiş']=models['Geçiş'][m]
        options={}
        for name,p in trials.items():
            hybrid=.5*base+.5*p
            options[name+' + RC12']=hybrid
            options[name+' + RC12 / lig']=calibrate(hybrid,y[m],lg,learn)
        if m=='HTFT':
            base=aligned(base,out['1X2'])
            options={k:aligned(v,out['1X2']) for k,v in options.items()}
        out[m],routes[m]=mix(base,options,y[m],a,b)
    for family in [GOALS,CORNERS]:
        values=np.sort(np.column_stack([out[m][:,1] for m in family]),axis=1)[:,::-1]
        for i,m in enumerate(family):
            out[m]=binary(values[:,i])
    out['BTTS']=binary(np.minimum(out['BTTS'][:,1],out[GOALS[0]][:,1]))
    validate(out)
    rules={m:selection(p,y[m],learn,a,b) for m,p in out.items()}
    scores={}
    for m,p in out.items():
        t=y[m][test]
        score=stats(p[test],t)
        score.update(baseline=stats(models['RC12'][m][test],t),
            directions={label:int((p[test].argmax(1)==j).sum()) for j,label in enumerate(LABELS[m])})
        scores[m]=score
    # This is a report only. Neither these league slices nor test scores set thresholds.
    by_league=[]
    for league in sorted(set(lg[test])):
        mask=test & (lg==league)
        for m,p in out.items():
            hits=int((p[mask].argmax(1)==y[m][mask]).sum())
            by_league.append(dict(league=str(league),market=m,n=int(mask.sum()),hits=hits,
                lower=lower(hits,int(mask.sum())),loss=float(loss(p[mask],y[m][mask]))))
    # Separate draw alert never changes the most likely outcome.
    def signal(mask,cut):
        use=mask & (out['1X2'][:,1]>=cut)
        hits=int((y['1X2'][use]==1).sum())
        return dict(n=int(use.sum()),hits=hits,rate=hits/max(1,int(use.sum())),
                    base=float((y['1X2'][mask]==1).mean()))
    cuts=[float(np.quantile(out['1X2'][learn,1],p)) for p in (.6,.7,.8,.9)]
    cut=max(cuts,key=lambda c:lower(**{k:v for k,v in signal(a,c).items() if k in ('hits','n')}))
    draw=dict(cut=cut,confirm=signal(b,cut),test=signal(test,cut),
              enabled=all(signal(u,cut)['n']>=50 and signal(u,cut)['rate']>signal(u,cut)['base'] for u in (a,b)))
    periods=[dict(n=int(u.sum()),start=str(min(days[u])),end=str(max(days[u]))) for u in (learn,a,b,test)]
    return rows,out,np.flatnonzero(future),dict(routes=routes,rules=rules,scores=scores,draw=draw,periods=periods,leagues=by_league)
