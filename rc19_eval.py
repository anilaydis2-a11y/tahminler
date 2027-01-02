"""Locked model selection and prospective comparisons of RC19."""
import numpy as np
from rc5_engine import loss
from rc17_model import infer,MARKETS
from rc17_policy import bind,measure,rules_for,decisions
from rc17_daily import prediction
from rc18_model import route,gate,reconcile,policy,monitor,severe,quality
from rc19_model import predict,distribution,monthly

def baseline(models,ys,fit,check):
    # Replay the actual RC18 decision, which may differ from the probability maximum.
    base,_=bind(models,ys,fit,check)
    gates,signals={},{}
    for m,labels in MARKETS.items():
        cols=[]
        gates[m]={}
        for j,l in enumerate(labels):
            hit=ys[m]==j
            v,_=route(base[m][:,j],{k:z[m][:,j] for k,z in models.items()},hit,fit,check)
            gates[m][l]=gate(v,hit,fit,check)
            cols.append(v)
        signals[m]=np.column_stack(cols)
    p,_,_=reconcile(signals,base,ys,check)
    refs={}
    for m,q in base.items():
        y=ys[m]
        r,v=rules_for(m,q,y,fit,check,models)
        old,_,pick17,_=decisions(q,r,m,v)
        last,pick18,*_=policy(m,p[m],signals[m],gates[m],y,fit,check,old)
        refs[m]=(old,last,pick17,pick18)
    return refs

def select(anchor,calibrated,y,fit,check):
    def curve(weight):
        return distribution(anchor*(1-weight)+calibrated*weight)
    def score(q,mask):
        return {m:float(loss(v[mask],y[m][mask])) for m,v in q.items()}
    grid=[0.,.25,.5,.75,1.]
    costs=[sum(score(curve(w),fit).values()) for w in grid]
    trial=grid[int(np.argmin(costs))]
    a,b=score(curve(0),check),score(curve(trial),check)
    weight=trial if all(b[m]<=a[m]+1e-10 for m in MARKETS) else 0.
    return curve(weight),dict(grid=grid,costs=costs,trial=trial,weight=weight,base=a,validation=b)

def summary(y,indices,**sources):
    return dict(n=int(indices.sum()),**{k:int((v[indices]==y[indices]).sum()) for k,v in sources.items()})

def consensus(m,old,last,active,top,confidence,cut,blocked):
    same=(old==last)&(last==active)
    pick=same&(active==top)&(confidence>=cut)&(not blocked)
    return same,pick

def active_archive(m,labels,keys,y,test,future,matches):
    active=np.full(len(keys),-1,dtype=int)
    conflicts=0
    for i in np.flatnonzero(test|future):
        match=matches.get(keys[i])
        if not match:
            if future[i]:
                raise ValueError('Missing Package3 forecast')
            continue
        if test[i]:
            results=match['results']
            truth=results.get(m) if m!='HT' else results.get('HTFT','').split('/')[0]
            if not truth:
                continue
            if truth!=labels[y[i]]:
                conflicts+=1
                continue
        active[i]=labels.index(prediction(match['p'],m))
    return active,conflicts

def evaluate(cache,grid,info,matches):
    keys,models,ys,masks=cache
    fit,check,test,future=masks
    dates=np.array([k[0] for k in keys])
    if (len(set(keys))!=len(keys) or len(keys)!=len(grid) or np.any(np.sum(masks,axis=0)>1)
            or not all(k.any() for k in (fit,check,test))
            or any(max(dates[x])>=min(dates[z]) for x,z in [(fit,check),(check,test),(test,future)] if z.any())):
        raise ValueError('Chronology or alignment')
    adjusted,support=monthly(keys,grid,ys['HTFT'],future)
    q,blend=select(models['Skor']['HTFT'],adjusted,ys,fit,check)
    refs=baseline(models,ys,fit,check)
    periods=np.array([x[:7] for x in dates])
    leagues=np.array([k[1] for k in keys])
    out={keys[i]:dict(profile=info[keys[i]],markets={}) for i in np.flatnonzero(future)}
    meta=dict(n=int(test.sum()),start=min(dates[test]),end=max(dates[test]),fit=int(fit.sum()),
        check=int(check.sum()),blend=blend,league_history=support,markets={})
    for m,labels in MARKETS.items():
        p=q[m]
        top=p.argmax(1)
        confidence=p.max(1)
        y=ys[m]
        old,last,pick17,pick18=refs[m]
        cut=float(np.quantile(confidence[fit],.60))
        # No use of realized Package3 accuracy for tuning. Detect dominance before deployment.
        eligible=check&(confidence>=cut)
        dist=monitor(m,top[eligible])
        blocked=bool(dist['n']<30 or severe(m,dist))
        active,conflicts=active_archive(m,labels,keys,y,test,future,matches)
        same,ok=consensus(m,old,last,active,top,confidence,cut,blocked)
        common=test&(active>=0)
        candidates={'rc17':old,'rc18':last,'rc19':top}
        def comparison(ix):
            return summary(y,ix,**candidates)
        groups={k:summary(y,ix,package3=active,**candidates) for k,ix in [
            ('all',common),('agree',common&same),('strict',common&same&(pick17==active)&(pick18==active)),
            ('selected',common&ok)]}
        details={}
        for j,l in enumerate(labels):
            use=test&(top==j)
            details[l]=dict(actual=int((y[test]==j).sum()),predicted=int(use.sum()),correct=int((y[use]==j).sum()))
        stats=dict(all=comparison(test),on18=comparison(test&(pick18>=0)),
            metric={**measure(y[test],p[test]),**quality(p[test],y[test])},
            directions=details,threshold=cut,blocked=blocked,validation=dist,
            archive=groups,conflicts=conflicts,concentration=monitor(m,top[test]),
            months={month:comparison(test&(periods==month)) for month in sorted(set(periods[test]))},
            leagues={l:comparison(test&(leagues==l)) for l in sorted(set(leagues[test]))})
        draw_signal=np.zeros(len(keys),dtype=bool)
        if m!='HTFT':
            rule=gate(p[:,1],y==1,fit,check)
            draw_signal=(p[:,1]>=rule['cut'])&rule['enabled']
            stats['draw_watch']=dict(rule=rule,n=int((test&draw_signal).sum()),
                                     hits=int((test&draw_signal&(y==1)).sum()))
            n=int(test.sum())//5
            idx=np.argsort(-p[test,1],kind='stable')[:n]
            stats['draw']=dict(n=n,hits=int((y[test][idx]==1).sum()),
                brier=float(np.mean((p[test,1]-(y[test]==1))**2)))
        meta['markets'][m]=stats
        for i in np.flatnonzero(future):
            out[keys[i]]['markets'][m]=dict(q=dict(zip(labels,map(float,p[i]))),top=labels[top[i]],
                rc17=labels[old[i]],rc18=labels[last[i]],package3=labels[active[i]],agree=bool(same[i]),
                draw_watch=bool(draw_signal[i]),threshold=cut,validation_block=blocked,candidate=labels[top[i]] if ok[i] else None)
    return out,meta

def run(history,files,keys,matches):
    cache=infer(history,files,keys)
    ids,grid,info=predict(history,files,keys)
    if ids!=cache[0]:
        raise ValueError('Row order changed')
    return evaluate(cache,grid,info,matches)
