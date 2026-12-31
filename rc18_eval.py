"""Replay exactly RC17's historical policy and compare on identical fixtures."""
import numpy as np
from rc17_model import infer
from rc17_policy import bind,rules_for,decisions,measure
from rc18_model import MARKETS,route,reconcile,gate,policy,monitor,quality,confusion,macro

def pairs(y,old,new,first,second,mask):
    joint=(old==y)&(new==y)
    return dict(n=int(mask.sum()),rc17=int(((old==y)&mask).sum()),rc18=int(((new==y)&mask).sum()),
        both=int((joint&mask).sum()),only17=int(((old==y)&~joint&mask).sum()),
        only18=int(((new==y)&~joint&mask).sum()),
        pick17=int(((first==y)&mask&(first>=0)).sum()),pick18=int(((second==y)&mask&(second>=0)).sum()),
        n17=int(((first>=0)&mask).sum()),n18=int(((second>=0)&mask).sum()))

def report(m,y,a,b,decision,pick,flags,oldpick,mask,proposal):
    t=y[mask]
    pa,pb=a[mask],b[mask]
    top=pb.argmax(1)
    old=pa.argmax(1)
    new,chosen,signals,prev=decision[mask],pick[mask],flags[mask],oldpick[mask]
    out={}
    for key,p in [('rc17',pa),('rc18',pb)]:
        out[key]={**measure(t,p),**quality(p,t)}
        if m!='HTFT':
            n=len(t)//5
            idx=np.argsort(-p[:,1],kind='stable')[:n]
            out[key].update(draw_n=n,draw_hits=int((t[idx]==1).sum()),
                            draw_brier=float(np.mean((p[:,1]-(t==1))**2)))
    out['pairs']={k:pairs(t,old,new,prev,chosen,z) for k,z in [
        ('all',t>=0),('on18',chosen>=0),('on17',prev>=0),('both',(chosen>=0)&(prev>=0))]}
    out['monitor']={name:monitor(m,v) for name,v in [('rc17',old),('top',top),('proposal',proposal[mask]),('decision',new),('pick',chosen[chosen>=0])]}
    matrix=confusion(t,new,len(MARKETS[m]))
    out.update(macro=macro(matrix),matrix=matrix.tolist(),directions={})
    for j,label in enumerate(MARKETS[m]):
        row=dict(actual=int((t==j).sum()))
        for k,z in [('rc17',old==j),('top',top==j),('proposal',proposal[mask]==j),('decision',new==j),('pick',chosen==j),('signal',signals[:,j])]:
            row[k]=dict(n=int(z.sum()),hits=int(((t==j)&z).sum()),false=int(((t!=j)&z).sum()))
        out['directions'][label]=row
    return out

def archive(m,keys,mask,y,old,new,pick,matches):
    from rc17_daily import prediction
    labels=MARKETS[m]
    counts={'all':dict(n=0,rc17=0,rc18=0,package3=0),'selected':dict(n=0,rc17=0,rc18=0,package3=0)}
    conflicts=0
    for i in np.flatnonzero(mask):
        match=matches.get(keys[i])
        if not match:
            continue
        results=match['results']
        truth=results.get(m) if m!='HT' else results.get('HTFT','').split('/')[0]
        if not truth:
            continue
        if truth!=labels[y[i]]:
            conflicts+=1
            continue
        active=prediction(match['p'],m)
        for group,v in counts.items():
            if group=='selected' and pick[i]<0:
                continue
            v['n']+=1
            v['rc17']+=int(y[i]==old[i])
            v['rc18']+=int(y[i]==new[i])
            v['package3']+=int(truth==active)
    return dict(**counts,conflicts=conflicts)

def evaluate(keys,models,ys,masks,matches=None):
    fit,check,test,future=masks
    if (len(set(keys))!=len(keys) or np.any(np.sum(masks,axis=0)>1)
        or not all(k.any() for k in (fit,check,test))):
        raise ValueError('Invalid windows or duplicate fixtures')
    dates=np.array([k[0] for k in keys])
    if any(max(dates[a])>=min(dates[b]) for a,b in [(fit,check),(check,test),(test,future)] if b.any()):
        raise ValueError('Chronology')
    base,_=bind(models,ys,fit,check)
    signals={}
    gates={}
    for m,labels in MARKETS.items():
        gates[m]={}
        values=[]
        for j,label in enumerate(labels):
            hit=ys[m]==j
            v,info=route(base[m][:,j],{k:ps[m][:,j] for k,ps in models.items()},hit,fit,check)
            gates[m][label]={**info,**gate(v,hit,fit,check)}
            values.append(v)
        signals[m]=np.column_stack(values)
    probs,accepted,diag=reconcile(signals,base,ys,check)
    meta=dict(start=min(dates[test]),end=max(dates[test]),n=int(test.sum()),fit=int(fit.sum()),
              check=int(check.sum()),accepted=accepted,validation=diag,markets={})
    result={keys[i]:{} for i in np.flatnonzero(future)}
    for m,labels in MARKETS.items():
        y=ys[m]
        r,v=rules_for(m,base[m],y,fit,check,models)
        old,_,oldpick,_=decisions(base[m],r,m,v)
        p=probs[m]
        new,pick,flags,proposal,rule=policy(m,p,signals[m],gates[m],y,fit,check,old)
        stats=report(m,y,base[m],p,new,pick,flags,oldpick,test,proposal)
        stats['archive']=archive(m,keys,test,y,old,new,pick,matches or {})
        meta['markets'][m]=dict(**stats,gates=gates[m],rule=rule)
        for i in np.flatnonzero(future):
            result[keys[i]][m]=dict(q=dict(zip(labels,map(float,p[i]))),top=labels[p[i].argmax()],
                proposal=labels[proposal[i]],decision=labels[new[i]],pick=labels[pick[i]] if pick[i]>=0 else None,
                alerts=[label for j,label in enumerate(labels) if flags[i,j]],
                signal_p=dict(zip(labels,map(float,signals[m][i]))),baseline=labels[old[i]])
    return result,meta

def run(history,files,keys,matches):
    return evaluate(*infer(history,files,keys),matches=matches)
