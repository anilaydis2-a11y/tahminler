"""Direction-specific probabilities and selection. Only fit/check labels train rules."""
import numpy as np
from scipy.special import logit,expit
from scipy.optimize import minimize
from rc5_engine import loss,norm
from rc16_model import lower,concentration
from rc17_model import MARKETS,align
from rc17_policy import confusion,macro

def quality(p,y):
    return dict(loss=float(loss(p,y)),brier=float(np.mean(np.sum((p-np.eye(p.shape[1])[y])**2,axis=1))))

def calibrated(v,hit,fit):
    """Regularized Platt scaling around identity, with positive slope."""
    z=logit(np.clip(v,1e-7,1-1e-7))
    center=z[fit].mean()
    x=z-center
    def fn(ab):
        a,b=ab
        pred=z[fit]+a*x[fit]+b
        return np.sum(np.logaddexp(0.,pred)-hit[fit]*pred)+.5*(24*a*a+100*b*b)
    res=minimize(fn,[0.,0.],bounds=[(-.75,.75),(-.5,.5)],method='L-BFGS-B')
    a,b=res.x if res.success else (0.,0.)
    return expit(z+a*x+b),[float(1+a),float(b-a*center)]

def route(base,models,hit,fit,check):
    def cost(v,mask):
        x=np.clip(v[mask],1e-9,1-1e-9)
        y=hit[mask].astype(float)
        return [float(np.mean((x-y)**2)),float(-np.mean(y*np.log(x)+(1-y)*np.log1p(-x)))]
    candidates=[('RC17',base,[1.,0.])]
    for name,v in models.items():
        candidates.append((name,v,[1.,0.]))
        q,ab=calibrated(v,hit,fit)
        candidates.append((name+' + ayar',q,ab))
    # Rank on fit. An out-of-period veto protects each independent direction.
    reference=np.array(cost(base,check))
    selected=min(candidates,key=lambda item:cost(item[1],fit)[0])
    trial=selected[0]
    if (hit[fit].sum()<25 or hit[check].sum()<12 or
            np.any(np.array(cost(selected[1],check))>reference+1e-12)):
        selected=candidates[0]
    name,v,ab=selected
    return v,dict(source=name,trial=trial,coeff=ab,ref=reference.tolist(),validated=cost(v,check))

def reconcile(raw,base,ys,check):
    candidate={m:norm(x) for m,x in raw.items()}
    candidate['HTFT']=align(candidate['HTFT'],candidate['HT'],candidate['1X2'])
    diagnostics={}
    # Both marginals and the joint are accepted as a unit.
    for m in MARKETS:
        a,b=[quality(p[m][check],ys[m][check]) for p in (base,candidate)]
        diagnostics[m]=dict(base=a,trial=b,passed=all(b[k]<=a[k]+1e-12 for k in a))
    accepted=all(v['passed'] for v in diagnostics.values())
    return (candidate if accepted else base),accepted,diagnostics

def gate(v,hit,fit,check):
    """Binary signal. Compare enrichment to the class frequency, never require argmax."""
    def evidence(mask,cut):
        use=mask&(v>=cut)
        n=int(use.sum())
        h=int(hit[use].sum())
        rate=float(hit[mask].mean())
        return dict(n=n,hits=h,lower=float(lower(h,n)),rate=rate)
    options=[]
    for level in (.6,.7,.8,.85,.9,.925,.95):
        cut=float(np.quantile(v[fit],level))
        rec=evidence(fit,cut)
        if rec['n']>=75 and rec['hits']>=10 and rec['hits']/rec['n']>rec['rate']+.015:
            options.append(((rec['lower']-rec['rate'])*(rec['n']/fit.sum())**.25,cut))
    cut=max(options,default=(0.,1.))[1]
    val=evidence(check,cut)
    ok=bool(options and val['n']>=45 and val['hits']>=10 and val['lower']>val['rate']
            and val['hits']/val['n']>=val['rate']+.015)
    return dict(cut=cut,enabled=ok,fit=evidence(fit,cut),validation=val)

def monitor(m,labels):
    # Input is a sequence of integer direction indices, no PAS.
    count=np.bincount(labels,minlength=len(MARKETS[m]))
    n=len(labels)
    share=float(concentration(m,labels)) if n else None
    reasons=[]
    if n>=30:
        if share>=(.9 if m=='HTFT' else .95):
            reasons.append('Yön yoğunluğu')
        if m!='HTFT' and count[1]==0:
            reasons.append('X yok')
        if m=='HTFT' and (count>0).sum()<3:
            reasons.append('Üçten az yön')
    return dict(n=n,share=share,counts=count.tolist(),warnings=reasons)

def choose(m,p,signals,prior,power):
    # Independent binary experts compete only after passing their own gates.
    # Use column order as deterministic tie breaker. No forced distribution.
    top=p.argmax(1)
    eligible=signals & (p>=p.max(1,keepdims=True)*(.36 if m=='HTFT' else .58))
    score=p/(prior**power)
    best=np.where(eligible,score,-1.).argmax(1)
    candidate=np.where(eligible.any(1),best,-1)
    return np.where(candidate>=0,candidate,top),candidate

def switches(proposed,old,p,y,fit,check,labels):
    """Require a paired comparison for each change of direction, including draws."""
    result=old.copy()
    evidence={}
    gap=p.max(1)-p[np.arange(len(p)),proposed]
    for j,label in enumerate(labels):
        changed=(proposed==j)&(old!=j)
        def record(mask):
            return dict(n=int(mask.sum()),hits=int((y[mask]==j).sum()),base=int((old[mask]==y[mask]).sum()))
        # Pick the widest non-inferior margin on early fixtures only.
        cap=None
        for d in (0.,.025,.05,.075,.1,.15):
            stats=record(changed&fit&(gap<=d))
            if stats['n']>=40 and stats['hits']>=stats['base']:
                cap=d
        use=changed&(gap<=(cap if cap is not None else .15))
        val=record(use&check)
        ok=bool(cap is not None and val['n']>=25 and val['hits']>=val['base'])
        if ok:
            result[use]=j
        evidence[label]=dict(enabled=ok,margin=cap,fit=record(use&fit),validation=val)
    return result,evidence

def severe(m,stats):
    return stats['n']>=30 and stats['share']>=(.9 if m=='HTFT' else .95)

def policy(m,p,values,gates,y,fit,check,old):
    flags=np.column_stack([gates[l]['enabled']&(values[:,i]>=gates[l]['cut'])
                           for i,l in enumerate(MARKETS[m])])
    k=p.shape[1]
    prior=norm(np.bincount(y[fit],minlength=k)+2.)
    # Class weighting applies to the decision, never to displayed probabilities.
    power=.75 if m=='HTFT' else 1.
    proposal,_=choose(m,p,flags,prior,power)
    decision,switch=switches(proposal,old,p,y,fit,check,MARKETS[m])
    supported=flags[np.arange(len(p)),decision]
    candidate=np.where(supported,decision,-1)
    valid=candidate[check]
    dist=monitor(m,valid[valid>=0])
    blocked=dist['n']<30 or severe(m,dist)
    pick=np.full(len(p),-1) if blocked else candidate.copy()
    return decision,pick,flags,proposal,dict(prior=prior.tolist(),power=power,validation=dist,
                                             blocked=blocked,switch=switch)
