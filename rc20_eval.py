"""RC20 paired comparisons. Package3 enters only after thresholds are locked."""
import numpy as np
from rc17_model import infer,MARKETS
from rc18_model import gate,quality,monitor,severe
from rc19_model import predict
from rc19_eval import baseline,summary,active_archive
from rc20_model import candidates,route,limits

def signals(m,scores,y,fit,check,test):
    flags=np.zeros_like(scores,dtype=bool)
    report={}
    for j,label in enumerate(MARKETS[m]):
        if m!='HTFT' and label!='X':
            continue
        v=scores[:,j]
        rule=gate(v,y==j,fit,check)
        flags[:,j]=rule['enabled']&(v>=rule['cut'])
        sel=test&flags[:,j]
        n=int(test.sum())//5
        ix=np.argsort(-v[test],kind='stable')[:n]
        report[label]=dict(rule=rule,n=int(sel.sum()),hits=int((y[sel]==j).sum()),
            actual=int((y[test]==j).sum()),rank_n=n,rank_hits=int((y[test][ix]==j).sum()),
            brier=float(np.mean((v[test]-(y[test]==j))**2)))
    return flags,report

def evaluate(cache,grid,info,matches):
    keys,models,y,masks=cache
    fit,check,test,future=masks
    dates=np.array([k[0] for k in keys])
    months=np.array([s[:7] for s in dates])
    leagues=np.array([k[1] for k in keys])
    pool,draw,scenarios=candidates(cache,grid)
    q,choices=route(pool,leagues,y,fit,check)
    refs=baseline(models,y,fit,check)
    out={keys[i]:dict(markets={},source=choices[leagues[i]]['source']) for i in np.flatnonzero(future)}
    meta=dict(n=int(test.sum()),fit=int(fit.sum()),check=int(check.sum()),start=min(dates[test]),
              end=max(dates[test]),leagues=choices,markets={})
    for m,labels in MARKETS.items():
        z=y[m]
        p=q[m]
        old,last,pick17,pick18=refs[m]
        prior=pool['RC19'][m]
        prev=prior.argmax(1)
        top=p.argmax(1)
        confidence=p.max(1)
        votes,cut,rule=limits(p,z,leagues,fit,check,old,last,prev)
        # Package3 is an independent veto. No historical selection without an archived prediction.
        eligible=(confidence>=cut)&(votes>=rule['needed'])
        dist=monitor(m,top[eligible&check])
        blocked=bool(dist['n']<30 or severe(m,dist))
        active,conflicts=active_archive(m,labels,keys,z,test,future,matches)
        selected=eligible&(top==active)&(not blocked)
        common=test&(active>=0)
        agree=(old==active)&(last==active)&(prev==active)
        previous_cut=float(np.quantile(prior[fit].max(1),.6))
        valid=check&(prior.max(1)>=previous_cut)
        stats=monitor(m,prev[valid])
        prior_selected=agree&(prior.max(1)>=previous_cut)&(stats['n']>=30)&(not severe(m,stats))
        methods=dict(rc17=old,rc18=last,rc19=prev,rc20=top)
        scores=scenarios if m=='HTFT' else p.copy()
        if m=='1X2':
            scores[:,1]=draw
        flags,special=signals(m,scores,z,fit,check,test)
        archive={k:summary(z,common&mask,package3=active,**methods) for k,mask in [
            ('all',common),('agree',agree),('rc19',prior_selected),('rc20',selected),('both',prior_selected&selected)]}
        details={}
        for j,label in enumerate(labels):
            ix=test&(top==j)
            details[label]=dict(n=int(ix.sum()),correct=int((z[ix]==j).sum()),actual=int((z[test]==j).sum()))
        reports={k:quality(v[test],z[test]) for k,v in [('rc19',prior),('rc20',p)]}
        switch=summary(z,test&(top!=prev),**methods)
        meta['markets'][m]=dict(all=summary(z,test,**methods),changes=switch,quality=reports,
            directions=details,special=special,archive=archive,conflicts=conflicts,rule=rule,
            blocked=blocked,validation=dist,concentration=monitor(m,top[test]),
            leagues={l:summary(z,test&(leagues==l),**methods) for l in sorted(set(leagues[test]))},
            months={l:summary(z,test&(months==l),**methods) for l in sorted(set(months[test]))})
        for i in np.flatnonzero(future):
            out[keys[i]]['markets'][m]=dict(q=dict(zip(labels,map(float,p[i]))),top=labels[top[i]],
                rc17=labels[old[i]],rc18=labels[last[i]],rc19=labels[prev[i]],package3=labels[active[i]],
                votes=int(votes[i]),needed=rule['needed'],threshold=float(cut[i]),validation_block=blocked,
                candidate=labels[top[i]] if selected[i] else None,
                signals=[labels[j] for j in np.flatnonzero(flags[i])],
                expert={l:float(scores[i,j]) for j,l in enumerate(labels) if l in special})
    return out,meta

def run(history,files,keys,matches):
    cache=infer(history,files,keys)
    ids,grid,info=predict(history,files,keys)
    if ids!=cache[0]:
        raise ValueError('Different fixture ordering')
    return evaluate(cache,grid,info,matches)
