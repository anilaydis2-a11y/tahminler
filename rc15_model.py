"""Chronological RC15 shadow. Raw probabilities, top picks and relative signals are distinct."""
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from rc4_daily import LABELS
from rc5_engine import actual,binary,validate
from rc6_engine import shots
from rc11_model import aligned
from rc12_model import form
from rc13_model import profiles
from rc14_model import workload
from rc5_daily import encode

def windows(rows):
    # A whole day is updated only after its final fixture, including the cutoff day.
    season=np.array([r[4] for r in rows])
    day=np.array([r[0] for r in rows])
    train=np.isin(season,['2223','2324','2425'])
    old=season=='2526'
    return train,old&(day<'2026-01-01'),old&(day>='2026-01-01'),season=='2627',season=='future'

def models(rows,box):
    tr,cal,_,_,_=windows(rows)
    leagues=sorted(set(r[1] for r in rows if r[4]!='future'))
    lg=np.array([[int(r[1]==v) for v in leagues] for r in rows])
    raw=np.column_stack([form(rows,box),profiles(rows),workload(rows),lg])
    x=StandardScaler().fit(raw[tr]).transform(raw)
    y=actual(np.array([r[5] or (-1,)*6 for r in rows]))
    def fit(a,mask=tr,C=.002):
        return LogisticRegression(C=C,max_iter=500).fit(x[mask],a[mask]).predict_proba(x)
    ft=y['1X2']
    ht=y['HTFT']//3
    win=fit(ft,tr&(ft!=1))
    # Independent draw classifier with strength parity and non-linear features.
    parity=np.abs(win[:,0]-win[:,1])
    z=np.column_stack([x,parity*4,parity**2*8])
    dx=LogisticRegression(C=.002,max_iter=500).fit(z[tr],ft[tr]==1).predict_proba(z)[:,1]
    # A disjoint season segment calibrates the binary draw probability.
    logit=np.log(dx/(1-dx))[:,None]
    dx=LogisticRegression(C=1).fit(logit[cal],ft[cal]==1).predict_proba(logit)[:,1]
    result=np.column_stack([win[:,0]*(1-dx),dx,win[:,1]*(1-dx)])
    # Split by observed first-half margin at training only. At prediction time
    # marginalize all five possible states, including multi-goal leads.
    margin=np.array([np.clip(r[5][2]-r[5][3],-2,2)+2 if r[5] else 0 for r in rows])
    first=fit(margin)
    joint=np.zeros((len(rows),3,3))
    for i in range(5):
        cond=fit(ft,tr&(margin==i),.00065)
        joint[:,(0 if i>2 else 2 if i<2 else 1),:]+=first[:,i,None]*cond
    q={'1X2':result,'HTFT':aligned(.8*joint.reshape(-1,9)+.2*fit(y['HTFT']),result)}
    for m in LABELS:
        if m not in q:
            q[m]=fit(y[m])
    for prefix in ('OU ','CORNER '):
        ms=[m for m in LABELS if m.startswith(prefix)]
        sort=np.sort(np.column_stack([q[m][:,1] for m in ms]),axis=1)[:,::-1]
        for i,m in enumerate(ms):
            q[m]=binary(sort[:,i])
    q['BTTS']=binary(np.minimum(q['BTTS'][:,1],q['OU 1.5'][:,1]))
    validate(q)
    return q,y

def gain(p,y,base):
    return float(np.mean(np.log(np.maximum(1e-10,p[np.arange(len(y)),y])/base[y])))

def audit(p,y,cal,valid,test,labels):
    k=len(labels)
    base=np.bincount(y[cal],minlength=k)+1.
    base/=base.sum()
    top=p.argmax(1)
    common=base.argmax()
    n=int(valid.sum())
    dominant=float(np.bincount(top[valid]).max()/n)
    delta=int((top[valid]==y[valid]).sum()-(y[valid]==common).sum())
    g=gain(p[valid],y[valid],base)
    reasons=[]
    if dominant>=.95: reasons.append('Tek yön yoğunluğu')
    if delta<max(3,n*.003): reasons.append('Sabit tercihe karşı yetersiz fark')
    if g<=0: reasons.append('Olasılık kaybı yüksek')
    # The absolute top pick never changes. Secondary signals are independently
    # validated against the unconditional frequency of each outcome.
    signals={}
    for j,label in enumerate(labels):
        v=p[:,j]
        cut=float(max(np.quantile(v[cal],.8),base[j]*1.04))
        sel=valid&(v>=cut)
        total=int(sel.sum())
        pos=int((y[sel]==j).sum())
        ref=float((y[valid]==j).mean())
        use=test&(v>=cut)
        enabled=bool(total>=75 and pos>=12 and pos/total>ref+.015 and pos/total>base[j])
        signals[label]=dict(cut=cut,enabled=enabled,validation_n=total,validation_hits=pos,
            reference=ref,n=int(use.sum()),hits=int((y[use]==j).sum()),actual=int((y[test]==j).sum()),
            first=int((top[test]==j).sum()))
    return dict(n=int(test.sum()),hits=int((top[test]==y[test]).sum()),fixed=labels[common],
        fixed_hits=int((y[test]==common).sum()),dominant=dominant,delta=delta,gain=g,
        test_gain=gain(p[test],y[test],base),enabled=not reasons,reasons=reasons,signals=signals)

def decide(q,rules):
    out={}
    for m,probs in q.items():
        top=max(probs,key=probs.get)
        rule=rules[m]
        alerts=[label for label,v in rule['signals'].items() if v['enabled'] and probs[label]>=v['cut']]
        out[m]=dict(top=top,selection=top if rule['enabled'] and top in alerts else None,
                    signals=alerts if m in ('1X2','HTFT') else [])
    return out

def run(history,hashes,fixtures):
    rows=sorted(history+[(*k,'future',None) for k in fixtures],key=lambda r:r[:4])
    train,cal,valid,test,future=windows(rows)
    q,y=models(rows,shots(hashes))
    rules={m:audit(q[m],y[m],cal,valid,test,v) for m,v in LABELS.items()}
    period=[dict(n=int(mask.sum()),start=rows[ix[0]][0],end=rows[ix[-1]][0])
            for mask in (train,cal,valid,test) for ix in [np.flatnonzero(mask)]]
    return {rows[i][:4]:encode(q,i) for i in np.flatnonzero(future)},rules,period
