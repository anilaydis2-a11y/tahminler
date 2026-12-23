"""Unconditional, league and direction-specific benchmarks for all nine markets."""
from math import log
import numpy as np
from rc4_daily import LABELS
from rc5_engine import loss


def references(train):
    leagues,outcomes,_=train
    out={}
    for m,labels in LABELS.items():
        v=outcomes[m]
        count=lambda a:np.bincount(a,minlength=len(labels))
        pooled=(count(v)+1)/(len(v)+len(labels))
        local={}
        for lg in sorted(set(leagues.tolist())):
            y=v[leagues==lg]
            local[lg]=((count(y)+160*pooled)/(len(y)+160)).tolist()
        out[m]=dict(global_rate=pooled.tolist(),league=local)
    return out


def priors(reference,leagues):
    return np.array([reference["league"].get(k,reference["global_rate"]) for k in leagues])


def direction_rules(sets,reference):
    # The relative signal targets class recall. It is not the maximum probability.
    table={}
    for m,labels in LABELS.items():
        table[m]={}
        cal,confirm=sets["cal"],sets["confirm"]
        for i,k in enumerate(labels):
            if not len(cal[0]) or not len(confirm[0]):
                raise ValueError("Empty direction block")
            def get(part):
                lg,y,q=part
                p=q[m]
                base=priors(reference[m],lg)
                lift=p/base
                return lift[:,i],lift.argmax(1)==i,y[m]==i,base[:,i]
            ratio,top,correct,expected=get(cal)
            options=[]
            for t in (1.025,1.075,1.15,1.25,1.4,1.6,2.):
                idx=top & (ratio>=t)
                if idx.sum()<40 or correct[idx].sum()<6:
                    continue
                gain=float((correct[idx]-expected[idx]).mean())
                if gain>=.01:
                    options.append((gain*float(idx.mean())**.5,-t))
            cut=-max(options)[1] if options else None
            r,t,y,e=get(confirm)
            ids=t & (r>=cut) if cut is not None else np.zeros(len(y),bool)
            n=int(ids.sum())
            gain=float((y[ids]-e[ids]).mean()) if n else None
            ok=bool(n>=20 and y[ids].sum()>=3 and gain>0)
            # A selection must also be the top probability and match or beat both fixed references.
            sel=ids & (confirm[2][m].argmax(1)==i)
            obs=confirm[1][m][sel]
            ref=reference[m]
            pooled=np.argmax(ref["global_rate"])
            local=priors(ref,confirm[0])[sel].argmax(1)
            net=int((obs==i).sum()-max((obs==pooled).sum(),(obs==local).sum()))
            approved=bool(ok and len(obs)>=20 and net>=0 and np.mean(y[sel]-e[sel])>0)
            table[m][k]=dict(cut=cut,enabled=ok,n=n,hits=int(y[ids].sum()),gain=gain,
                             approved=approved,selected=len(obs),net=net)
        # A market that merely repeats a constant should not emit actionable picks.
        lg,y,q=confirm
        base=priors(reference[m],lg)
        picks=assign(q[m],base,labels,table[m])[3]
        eligible=picks>=0
        hits=int((picks==y[m]).sum())
        fixed=int((y[m][eligible]==np.argmax(reference[m]["global_rate"])).sum())
        local=int((y[m][eligible]==base[eligible].argmax(1)).sum())
        edge=hits-max(fixed,local)
        for rule in table[m].values():
            rule["market_edge"]=edge
            rule["approved"]=rule["approved"] and edge>0
    return table


def assign(p,base,labels,rule):
    raw=p.argmax(1)
    ratios=p/base
    rel=ratios.argmax(1)
    cuts=np.array([rule[k]["cut"] if rule[k]["enabled"] else np.inf for k in labels])
    signal=np.where(ratios.max(1)>=cuts[rel],rel,-1)
    enabled=np.array([rule[k]["approved"] for k in labels])
    picked=np.where((signal==raw)&enabled[raw],raw,-1)
    return raw,rel,signal,picked


def choose(q,league,ref,rules):
    out={}
    for m,labels in LABELS.items():
        prior=priors(ref[m],[league])
        p=np.array([[q[m][k] for k in labels]])
        a,b,c,d=[int(x[0]) for x in assign(p,prior,labels,rules[m])]
        out[m]=dict(pick=labels[a],probability=float(p[0,a]),relative=labels[b],
                    relative_p=float(p[0,b]),base=float(prior[0,b]),
                    signal=labels[c] if c>=0 else "PAS",selection=labels[d] if d>=0 else "PAS",
                    constant=labels[int(np.argmax(ref[m]["global_rate"]))],
                    local=labels[int(prior[0].argmax())])
    return out


def evaluate(scope,m,leagues,y,p,ref,rules):
    if not len(y):
        return [],[]
    labels=LABELS[m]
    base=priors(ref[m],leagues)
    fixed=int(np.argmax(ref[m]["global_rate"]))
    raw,relative,signal,picked=assign(p,base,labels,rules[m])
    summary,detail=[],[]
    for name,pick in (("top",raw),("relative",relative),("signal",signal),("selection",picked)):
        valid=pick>=0
        n=int(valid.sum())
        counts=np.bincount(pick[valid],minlength=len(labels))
        share=counts/max(n,1)
        entropy=-sum(float(x)*log(float(x)) for x in share if x>0)/log(len(labels))
        hits=int((pick==y).sum())
        constant=int(((y==fixed)&valid).sum())
        local=int(((y==base.argmax(1))&valid).sum())
        recalls=[]
        for i,k in enumerate(labels):
            actual=y==i
            predicted=pick==i
            good=int((predicted&actual).sum())
            observed=int(actual.sum())
            recall=good/observed if observed else None
            if observed:
                recalls.append(recall)
            detail.append(dict(scope=scope,market=m,mode=name,label=k,observed=observed,
                expected=float(p[:,i].sum()),picks=int(counts[i]),hits=good,
                precision=good/int(counts[i]) if counts[i] else None,recall=recall,
                brier=float(np.mean((actual-p[:,i])**2)),mean_p=float(p[predicted,i].mean()) if counts[i] else None))
        summary.append(dict(scope=scope,market=m,mode=name,total=len(y),n=n,coverage=n/len(y),hits=hits,
            accuracy=hits/n if n else None,constant=labels[fixed],fixed_hits=constant,local_hits=local,
            net=hits-constant if n else None,net_local=hits-local if n else None,
            macro_recall=float(np.mean(recalls)),distinct=int((counts>0).sum()),
            dominant=labels[int(counts.argmax())] if n else None,share=float(share.max()) if n else None,
            entropy=entropy if n else None,warning=bool(n>=30 and share.max()>=.90),
            logloss=float(loss(p[valid],y[valid])) if n else None,
            base_loss=float(loss(base[valid],y[valid])) if n else None))
    return summary,detail


def analyze(scope,sets,ref,rules):
    leagues,outcomes,pred=sets
    summary,detail=[],[]
    for m in LABELS:
        a,b=evaluate(scope,m,leagues,outcomes[m],pred[m],ref,rules)
        summary.extend(a)
        detail.extend(b)
    return summary,detail
