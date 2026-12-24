"""Paired comparisons, grouped by ISO week. Frozen historical records are read only."""
import csv,json,math
from pathlib import Path
from collections import defaultdict
import numpy as np
from rc4_daily import LABELS
from rc10_metrics import bootstrap,week
from rc5_daily import stats
from rc13_policy import NAMES

def interval(days,diff):
    if not len(days):
        return dict(weeks=0,lo=None,hi=None)
    labels,ids=np.unique([week(d) for d in days],return_inverse=True)
    n=len(labels)
    if n<8:
        return dict(weeks=n,lo=None,hi=None)
    ix=np.random.default_rng(1313).integers(n,size=(4000,n))
    ratios=np.bincount(ids,weights=diff)[ix].sum(1)/np.bincount(ids)[ix].sum(1)
    lo,hi=np.quantile(ratios,[.025,.975])
    return dict(weeks=n,lo=float(lo),hi=float(hi))

def evaluate(models,q,y,days,test,picks,best):
    scores,classes,audit=[],[],[]
    for j,(m,labels) in enumerate(LABELS.items()):
        top=q[m].argmax(1)
        for i,label in enumerate(labels):
            a=test & (top==i)
            classes.append(dict(market=m,label=label,actual=int((test&(y[m]==i)).sum()),
                top=int(a.sum()),hits=int((a&(y[m]==i)).sum()),selected=int((test&(picks[m]==i)).sum()),
                listed=int((a&(best==j)).sum())))
        for mode,use in [('Tümü',test),('Filtre',test&(picks[m]>=0)),('Liste',test&(best==j))]:
            target=y[m][use]
            truth=(top[use]==target).astype(int)
            for name in NAMES:
                p=(q if name=='RC13' else models[name])[m][use]
                data=stats(p,target) if len(target) else dict(n=0,logloss=None,brier=None,accuracy=None,auc=None)
                hits=(p.argmax(1)==target).astype(int)
                scores.append(dict(market=m,model=name,mode=mode,hits=int(hits.sum()),
                                   coverage=len(target)/int(test.sum()),**data))
                if name in ('RC10','RC12'):
                    diff=truth-hits
                    loss=bootstrap(days[use],p,q[m][use],target) if mode=='Tümü' else {}
                    audit.append(dict(market=m,mode=mode,against=name,n=len(target),net=int(diff.sum()),
                        won=int((diff>0).sum()),lost=int((diff<0).sum()),**interval(days[use],diff),
                        loss=loss.get('gain'),low_loss=loss.get('lo'),high_loss=loss.get('hi'),
                        reproduced=loss.get('verified')))
    return dict(scores=scores,classes=classes,audit=audit)

def legacy(root=Path('prospective_archive'),docs=Path('docs')):
    # The projection is a diagnostic copy, never a replacement for a recorded prediction.
    info=dict(records=0,mismatches=0,max_gap=0.,projected_gap=0.,snapshots='Eski girdi kayıtları eksik',
              eligible=0,reproduced=0,bootstrap='Veri bekleniyor')
    protocol=root/'protocol.json'
    if not protocol.exists():
        return info
    store={}
    for f in sorted(root.glob('*.json')):
        if f==protocol:
            continue
        row=json.loads(f.read_text(encoding='utf8'))
        k=tuple(row['fixture'][x] for x in ('league_code','date','home','away'))
        store[k]=row
        info['records']+=1
        for key in ('champion','challenger'):
            group=row[key]
            if not {'1X2','HTFT'}<=group.keys():
                continue
            joint=np.array([group['HTFT'][x] for x in LABELS['HTFT']]).reshape(3,3)
            ft=np.array([group['1X2'][x] for x in LABELS['1X2']])
            gap=float(abs(joint.sum(0)-ft).max())
            info['max_gap']=max(gap,info['max_gap'])
            info['mismatches']+=int(gap>1e-7)
            corrected=np.maximum(joint,1e-15)
            corrected*=ft/corrected.sum(0)
            info['projected_gap']=max(info['projected_gap'],float(abs(corrected.sum(0)-ft).max()))
    def load(name):
        with (docs/name).open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    if not (docs/'prospective-summary.csv').exists():
        return info
    eligible=[r for r in load('prospective-summary.csv') if r['p']]
    info['eligible']=len(eligible)
    if not eligible or not (docs/'prospective.csv').exists():
        return info
    groups=defaultdict(lambda:defaultdict(list))
    for r in load('prospective.csv'):
        if r['status']!='paired':
            continue
        k=tuple(r[x] for x in ('league','date','home','away'))
        item=store[k]
        def ll(name):
            return -math.log(max(1e-15,item[name][r['market']][r['actual']]))
        for league in ('ALL',k[0]):
            groups[league,r['market']][week(k[1])].append(ll('champion')-ll('challenger'))
    rng=np.random.default_rng(389)
    reps=json.loads(protocol.read_text())['original']['bootstrap']
    for r in sorted(eligible,key=lambda x:(x['league'],x['market'])):
        blocks=list(groups[r['league'],r['market']].values())
        if not blocks:
            raise ValueError('Missing historical pairs')
        counts=np.array(list(map(len,blocks)))
        totals=np.array(list(map(sum,blocks)))
        idx=rng.integers(len(blocks),size=(reps,len(blocks)))
        sizes=counts[idx].sum(1)
        delta=float(r['delta'])
        vals=totals[idx].sum(1)/sizes
        null=(totals-delta*counts)[idx].sum(1)/sizes
        pv=(1+int((abs(null)>=abs(delta)).sum()))/(1+reps)
        ok=np.allclose([*np.quantile(vals,[.025,.975]),pv],
                       [float(r[x]) for x in ('ci_low','ci_high','p')],atol=1e-7,rtol=0)
        info['reproduced']+=int(ok)
    info['bootstrap']='Doğrulandı' if info['reproduced']==len(eligible) else 'Uyuşmazlık'
    return info
