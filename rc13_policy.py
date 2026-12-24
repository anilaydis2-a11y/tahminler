"""Validation A sets thresholds, B confirms or rejects. No test-based switching."""
from datetime import date,timedelta
import numpy as np
from rc4_daily import LABELS
from rc5_daily import stats
from rc11_model import aligned
from rc12_metrics import lower
from rc12_model import validate_fix

NAMES=('RC10','RC11','RC12','RC13')

def check(p,y,mask,cut,base,controls):
    raw=p.argmax(1)
    use=mask & (p.max(1)>=cut)
    n=int(use.sum())
    hits=int((raw[use]==y[use]).sum())
    net={k:hits-int((v[use].argmax(1)==y[use]).sum()) for k,v in controls.items()}
    return dict(n=n,hits=hits,accuracy=hits/n if n else None,lower=lower(hits,n),
                baseline=float((y[mask]==base).mean()),binary=p.shape[1]==2,
                edge=hits-int((y[use]==base).sum()),net=net,coverage=n/int(mask.sum()))

def passes(r):
    # Strong binary subsets may tie the majority direction on the same fixtures.
    concentrated=r['binary'] and r['edge']>=0 and r['lower']>r['baseline']+.01
    return (r['n']>=40 and (r['edge']>=2 or concentrated)
            and min(r['net'].values())>=0)

def choose(p,y,learn,a,b,controls):
    fixed=int(np.bincount(y[learn]).argmax())
    options=[]
    for frac in (0,.2,.4,.5,.6,.7,.75,.8,.85,.9,.95):
        cut=round(float(np.quantile(p[learn].max(1),frac)),7)
        r=check(p,y,a,cut,fixed,controls)
        if passes(r):
            options.append((r['lower']+.08*r['coverage']**.5 + (.5 if r['edge']>=2 else 0),cut))
    score,cut=max(options,default=(-1.,2.))
    fit=check(p,y,a,cut,fixed,controls)
    confirm=check(p,y,b,cut,fixed,controls)
    return dict(enabled=passes(confirm) and bool(options),cut=cut,fit=fit,confirm=confirm,score=score)

def policy(models,y,windows):
    learn,a,b,_,_=windows
    q,rules,checks={},{},[]
    for m in LABELS:
        controls={n:models[n][m] for n in ('RC10','RC12')}
        def prediction(name):
            p=models[name][m]
            return aligned(p,q['1X2']) if m=='HTFT' else p
        anchor=prediction('RC12')
        candidates={}
        for name in ('RC12','RC10','RC11','Geçiş'):
            if m not in models[name]:
                continue
            p=prediction(name)
            r=choose(p,y[m],learn,a,b,controls)
            change=[]
            for mask in (a,b):
                change.append(stats(anchor[mask],y[m][mask])['logloss']-stats(p[mask],y[m][mask])['logloss'])
            # Prefer paired gains on A. B can veto, never search thresholds there.
            ok=r['enabled'] and min(change)>=(-1e-10 if p.shape[1]==2 else -.002)
            checks.append(dict(market=m,model=name,cut=r['cut'],ok=ok,
                fit=r['fit']['n'],confirm=r['confirm']['n'],net10=r['confirm']['net']['RC10'],
                net12=r['confirm']['net']['RC12'],edge=r['confirm']['edge'],loss_a=change[0],loss_b=change[1]))
            if ok:
                bonus=sum(r['fit']['net'].values())/r['fit']['n']
                candidates[name]=(r['score']+.25*bonus+change[0],r)
        if candidates:
            winner=max(candidates,key=lambda k:candidates[k][0])
            rule=candidates[winner][1]
        else:
            winner='RC12'
            rule=choose(anchor,y[m],learn,a,b,controls)
            rule['enabled']=False
        q[m]=prediction(winner)
        rules[m]=dict(rule,model=winner)
    masks=validate_fix(q,models['RC12'])
    return q,rules,checks,masks

def decide(q,rules,masks,blocked=()):
    # Vectorised shared policy for historical and future fixtures.
    picks,priorities={},[]
    for m in LABELS:
        p=q[m]
        r=rules[m]
        ok=(p.max(1)>=r['cut']) & r['enabled'] & (m not in blocked) & ~np.asarray(masks.get(m,False))
        picks[m]=np.where(ok,p.argmax(1),-1)
        advantage=r['confirm']['lower']-r['confirm']['baseline']
        priorities.append(np.where(ok,.6*advantage+.4*(p.max(1)-r['confirm']['baseline']),-1))
    scores=np.array(priorities).T
    best=np.where(scores.max(1)>=0,scores.argmax(1),-1)
    return picks,best,scores

def explain(i,q,rules,masks,blocked,picks,best,scores):
    items={}
    for j,(m,labels) in enumerate(LABELS.items()):
        k=int(picks[m][i])
        r=rules[m]
        p=q[m][i]
        if m in blocked:
            why='Son 30 günde negatif net fark'
        elif m in masks and masks[m][i]:
            why='Eşik sırası bozuldu, RC12 olasılığına dönüldü'
        elif not r['enabled']:
            why='Doğrulama koşulları sağlanmadı'
        elif k<0:
            why='Olasılık eşik altında'
        elif j!=best[i]:
            why='Aynı maçta daha yüksek puanlı seçim var'
        else:
            why='İki dönemde doğrulandı'
        items[m]=dict(model=r['model'],top=labels[int(p.argmax())],prob=float(p.max()),
            pick=labels[k] if k>=0 else 'PAS',listed=bool(j==best[i]),rank=float(scores[i,j]),reason=why)
    return items

def monitor(events,day):
    start=str(date.fromisoformat(day)-timedelta(days=30))
    out={}
    for m in LABELS:
        rows=[r for r in events if start<=r['day']<day and r['market']==m and r['trial']!='PAS']
        net=sum(int(r['trial']==r['actual'])-int(r['models']['RC10']==r['actual']) for r in rows)
        out[m]=dict(n=len(rows),net=net,blocked=len(rows)>=30 and net<0)
    return out

def recent(events,day):
    out=[]
    for span in (7,30,90):
        start=str(date.fromisoformat(day)-timedelta(days=span-1))
        for m in LABELS:
            rows=[r for r in events if start<=r['day']<=day and r['market']==m]
            if not rows:
                continue
            for mode in ('Tümü','Filtre','Liste'):
                group=[r for r in rows if mode=='Tümü' or (r['pick']!='PAS' if mode=='Filtre' else r['listed'])]
                for name in NAMES:
                    n=len(group)
                    hits=sum(r['models'][name]==r['actual'] for r in group)
                    out.append(dict(days=span,market=m,mode=mode,model=name,n=n,hits=hits,accuracy=hits/n if n else None))
    return out
