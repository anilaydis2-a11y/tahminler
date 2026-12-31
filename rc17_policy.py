"""Training-only threshold search. Keep probabilities separate from class decisions."""
import numpy as np
from rc5_engine import loss,norm
from rc16_model import lower
from rc17_model import MARKETS,align,infer

def bind(models,y,fit,check):
    out,selection={},{}
    for m in MARKETS:
        choices={k:q[m] for k,q in models.items()}
        if m=='HTFT':
            choices={k:align(p,out['HT'],out['1X2']) for k,p in choices.items()}
        def risk(p,mask):
            value=loss(p[mask],y[m][mask])
            if m!='HTFT':
                value+=np.mean((p[mask,1]-(y[m][mask]==1))**2)
            return float(value)
        costs={k:[risk(q,mask) for mask in (fit,check)] for k,q in choices.items()}
        trial=min(costs,key=lambda k:costs[k][0])
        picked=trial if costs[trial][1]<=costs['Skor'][1] else 'Skor'
        selection[m]=dict(source=picked,trial=trial,cost=costs)
        out[m]=choices[picked]
    return out,selection

def confusion(y,guess,k):
    return np.bincount(y*k+guess,minlength=k*k).reshape(k,k)

def macro(mat):
    return float(np.mean(2*mat.diagonal()/np.maximum(1,mat.sum(0)+mat.sum(1))))

def adjusted(p,prior,power):
    return (p/prior**power).argmax(1)

def balance(p,y,fit,check):
    k=p.shape[1]
    counts=np.bincount(y[fit],minlength=k)+2.
    prior=counts/counts.sum()
    def quality(power,ix):
        matrix=confusion(y[ix],adjusted(p[ix],prior,power),k)
        return macro(matrix),float(matrix.trace()/matrix.sum())
    baseline,ref=quality(0,fit)
    candidates=[(quality(g,fit),float(g)) for g in np.arange(0,1.01,.05)]
    # Seek higher macro F1 within a four percentage point accuracy budget.
    _,g=max((v,g) for v,g in candidates if v[1]>=ref-.04)
    val,acc=quality(g,check)
    mf,ma=quality(0,check)
    return dict(power=g,prior=prior.tolist(),passed=bool(val>mf and acc>=ma-.04),
                macro=val,base_macro=mf,accuracy=acc,base_accuracy=ma)

def threshold(v,hit,fit,check):
    """Optimize a single class against its own prevalence, never force a pick."""
    def count(mask,cut):
        keep=mask&(v>=cut)
        n=int(keep.sum())
        h=int(hit[keep].sum())
        rate=float(hit[mask].mean())
        return dict(n=n,hits=h,rate=rate,lower=float(lower(h,n)))
    options=[]
    for frac in (.55,.65,.75,.8,.85,.9,.925,.95):
        cut=float(np.quantile(v[fit],frac))
        t=count(fit,cut)
        if t['n']>=75 and t['hits']>=10 and t['hits']/t['n']>t['rate']:
            merit=(t['lower']-t['rate'])*(t['n']/fit.sum())**.25
            options.append((merit,cut))
    cut=max(options,default=(0.,1.))[1]
    a=count(fit,cut)
    b=count(check,cut)
    ok=bool(options and b['n']>=45 and b['hits']>=10 and
            b['lower']>b['rate'] and b['hits']/b['n']>=b['rate']+.015)
    return dict(cut=cut,enabled=ok,fit=a,validation=b)

def measure(y,p):
    matrix=confusion(y,p.argmax(1),p.shape[1])
    return dict(hits=int(matrix.trace()),macro=macro(matrix),loss=float(loss(p,y)))

def rules_for(m,p,y,fit,check,models):
    balanced=balance(p,y,fit,check)
    cuts={}
    source=[]
    for j,label in enumerate(MARKETS[m]):
        candidates={name:threshold(probs[m][:,j],y==j,fit,check) for name,probs in models.items()}
        # Rank validation survivors by the weaker of the two early periods.
        best=max(candidates,key=lambda k:(candidates[k]['enabled'],
            min(candidates[k]['fit']['lower'],candidates[k]['validation']['lower'])))
        cuts[label]=dict(**candidates[best],source=best)
        source.append(models[best][m][:,j])
    values=np.column_stack(source)
    rule=dict(balance=balanced,cuts=cuts,blocked=False)
    picks=decisions(p,rule,m,values)[2][check]
    ok=picks[picks>=0]
    if m=='HTFT':
        dominant=np.isin(ok,[0,8]).sum()
    else:
        dominant=np.bincount(ok,minlength=p.shape[1]).max()
    rule.update(dominance=float(dominant/max(1,len(ok))),valid_selected=len(ok),
                blocked=bool(len(ok)<30 or dominant/max(1,len(ok))>=(.90 if m=='HTFT' else .95)))
    return rule,values

def decisions(p,r,m,values):
    labels=MARKETS[m]
    b=r['balance']
    natural=p.argmax(1)
    alt=adjusted(p,np.array(b['prior']),b['power'])
    # Signals can overlap, but at most one experimental selection per market.
    signals=np.column_stack([v['enabled']&(values[:,j]>=v['cut']) for j,v in enumerate(r['cuts'][k] for k in labels)])
    choice=alt if b['passed'] else natural
    valid=signals[np.arange(len(p)),choice] & (not r["blocked"])
    return natural,alt,np.where(valid,choice,-1),signals

def describe(m,p,t,rule,test,values):
    y=t[test];v=p[test];k=len(MARKETS[m])
    first,alt,pick,flags=decisions(v,rule,m,values[test])
    mat=confusion(y,alt,k)
    directions={}
    for j,label in enumerate(MARKETS[m]):
        actual=y==j
        rec=dict(actual=int(actual.sum()))
        for key,mask in [('first',first==j),('alt',alt==j),('alert',flags[:,j]),('pick',pick==j)]:
            hits=int((actual&mask).sum())
            rec[key]=dict(n=int(mask.sum()),hits=hits,false=int(mask.sum())-hits)
        directions[label]=rec
    return dict(n=len(y),alt_hits=int(mat.trace()),alt_macro=macro(mat),matrix=mat.tolist(),
        picked=int((pick>=0).sum()),correct=int((pick==y).sum()),directions=directions)

def summarize(keys,models,ys,masks):
    fit,check,test,future=masks
    q,markets=bind(models,ys,fit,check)
    predictions={keys[i]:{} for i in np.flatnonzero(future)}
    for m,labels in MARKETS.items():
        y=ys[m]
        p=q[m]
        rule,values=rules_for(m,p,y,fit,check,models)
        stats=describe(m,p,y,rule,test,values)
        methods={name:est[m] for name,est in models.items()}
        methods['RC17']=p
        reports={name:measure(y[test],v[test]) for name,v in methods.items()}
        if m!='HTFT':
            n=max(1,int(test.sum())//5)
            for name,v in methods.items():
                vx=v[test,1]
                take=np.argsort(-vx,kind='stable')[:n]
                reports[name].update(equal_n=n,equal_hits=int((y[test][take]==1).sum()),
                                    brier=float(np.mean((vx-(y[test]==1))**2)))
        markets[m].update(**stats,**rule,reports=reports)
        first,alt,pick,flags=decisions(p,rule,m,values)
        for i in np.flatnonzero(future):
            predictions[keys[i]][m]=dict(q=dict(zip(labels,map(float,p[i]))),top=labels[first[i]],
                alt=labels[alt[i]],pick=labels[pick[i]] if pick[i]>=0 else None,
                signal_p=dict(zip(labels,map(float,values[i]))),alerts=[labels[j] for j in np.flatnonzero(flags[i])],
                score_top=labels[models['Skor'][m][i].argmax()])
    day=[keys[i][0] for i in np.flatnonzero(test)]
    return predictions,dict(markets=markets,n=int(test.sum()),fit=int(fit.sum()),check=int(check.sum()),
                            start=min(day),end=max(day))

def run(history,files,keys):
    return summarize(*infer(history,files,keys))
