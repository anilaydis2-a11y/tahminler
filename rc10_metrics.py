"""Frozen selection rules, matched scoring and ISO-week block bootstrap."""
from collections import defaultdict
from datetime import date
from math import log,fsum
import numpy as np
from rc4_daily import LABELS
from rc9_directions import references, direction_rules, assign, priors, choose, evaluate
from rc10_model import xrate

NAMES=("Package3","RC8","RC9","RC10")


def policy(sets):
    reference=references(sets["train"])
    rules=direction_rules(sets,reference)
    l,y,p=sets["confirm"]
    for m,labels in LABELS.items():
        base=priors(reference[m],l)
        pick=assign(p[m],base,labels,rules[m])[3]
        selected=pick[pick>=0]
        counts=np.bincount(selected,minlength=len(labels))
        # A single constant decision has no incremental value over itself.
        for rule in rules[m].values():
            rule["single"]=bool(len(selected) and (counts>0).sum()==1)
            rule["approved"]=rule["approved"] and not rule["single"]
    return reference,rules


def choices(q,league,ref,rules):
    out=choose(q,league,ref,rules)
    for m,v in out.items():
        if v["selection"]=="PAS":
            v["confidence"]="PAS"
            continue
        delta=v["probability"]-v["base"]
        v["confidence"]="Yüksek" if delta>=.15 else "Orta" if delta>=.08 else "Sınırlı"
    return out


def matrix(y,p):
    return np.bincount(9*y+p.argmax(1),minlength=81).reshape(9,9).tolist()


def week(day):
    year,w,_=date.fromisoformat(str(day)).isocalendar()
    return f"{year}-W{w:02d}"


def bootstrap(days,baseline,model,y,seed=1041):
    # Difference in loss, positive favors RC10. Entire weeks move together.
    idx=np.arange(len(y))
    u=baseline[idx,y].clip(1e-12)
    v=model[idx,y].clip(1e-12)
    delta=np.log(v)-np.log(u)
    codes=[week(t) for t in days]
    unique,groups=np.unique(codes,return_inverse=True)
    sums=np.bincount(groups,weights=delta)
    sizes=np.bincount(groups)
    k=len(unique)
    out=dict(weeks=k,gain=float(delta.mean()),lo=None,hi=None,verified=False)
    if k<8:
        return out
    ids=np.random.default_rng(seed).integers(0,k,size=(2000,k))
    dist=sums[ids].sum(1)/sizes[ids].sum(1)
    # Independent scalar implementation, re-read the raw probabilities and rebuild groups.
    pairs=defaultdict(list)
    for day,t,a,b in zip(days,y,baseline,model,strict=True):
        pairs[date.fromisoformat(str(day)).isocalendar()[:2]].append(
            log(max(1e-12,float(b[t]))/max(1e-12,float(a[t]))))
    blocks=[(fsum(vals),len(vals)) for _,vals in sorted(pairs.items())]
    rng=np.random.default_rng(seed)
    replica=[]
    for _ in range(2000):
        sample=[blocks[i] for i in rng.integers(k,size=k)]
        replica.append(fsum(a for a,_ in sample)/sum(b for _,b in sample))
    if not np.allclose(dist,replica,atol=1e-10,rtol=0):
        raise ValueError("Bootstrap audit failed")
    lo,hi=np.quantile(dist,[.025,.975])
    out.update(lo=float(lo),hi=float(hi),verified=True)
    return out


def comparison(m,dates,y,models):
    table=[]
    for name,p in models.items():
        n=len(y)
        table.append(dict(market=m,model=name,n=n,hits=int((p.argmax(1)==y).sum()),
                 loss=float(-np.log(p[np.arange(n),y].clip(1e-12)).mean())))
    checks=[]
    if m in ("1X2","HTFT"):
        for key,v in models.items():
            if key!="RC10":
                checks.append(dict(market=m,against=key,n=len(y),**bootstrap(dates,v,models["RC10"],y)))
    return table,checks


def history(sets,extra,ref,rules):
    lg,y,p=sets["test"]
    _,baseline,dates=extra
    out=dict(matrix=matrix(y["HTFT"],p["HTFT"]),scores=[],classes=[],paired=[],audit=[])
    for m in LABELS:
        a,b=evaluate("season",m,lg,y[m],p[m],ref,rules)
        out["scores"]+=a
        out["classes"]+=b
        tab,audit=comparison(m,dates,y[m],{"RC9":baseline[m],"RC10":p[m]})
        out["paired"]+=tab
        out["audit"]+=audit
    return out


def eligibility(checks,coverage,gap,guards):
    items={m:[] for m in ("1X2","HTFT")}
    for m in items:
        if not guards[m]["accept"]:
            items[m].append("Model doğrulaması geçilmedi")
        if gap or coverage:
            items[m].append("Eksik kayıt veya olasılık uyumsuzluğu")
        for name in NAMES[:-1]:
            test=next((r for r in checks if r["market"]==m and r["against"]==name),None)
            if not test or test["n"]<500 or test["weeks"]<12:
                items[m].append("En az 500 ortak maç ve 12 hafta gerekli")
                break
            if not test["verified"] or test["lo"] is None or test["lo"]<=0:
                items[m].append(name+" karşısında üstünlük doğrulanmadı")
    return dict(blockers=items,review=not any(items.values()),automatic=False)


def live(events,ref,rules):
    result=dict(matrix=None,scores=[],classes=[],paired=[],audit=[],weekly=[],draw=None,candidate=None)
    for m,labels in LABELS.items():
        rows=[r for r in events if r["market"]==m]
        if not rows:
            continue
        y=np.array([labels.index(r["y"]) for r in rows])
        p={name:np.array([[r["models"][name][k] for k in labels] for r in rows]) for name in NAMES}
        dates=[r["day"] for r in rows]
        l=[r["league"] for r in rows]
        a,b=evaluate("live",m,l,y,p["RC10"],ref,rules)
        result["scores"]+=a
        result["classes"]+=b
        if m=="HTFT":
            result["matrix"]=matrix(y,p["RC10"])
        if m=="1X2":
            for tag,field in (("draw","x"),("candidate","watch")):
                result[tag]=xrate(np.array([r[field] for r in rows],bool),y)
        tab,checks=comparison(m,dates,y,p)
        result["paired"]+=tab
        result["audit"]+=checks
        codes=np.array([week(day) for day in dates])
        for w in sorted(set(codes.tolist()),reverse=True):
            use=codes==w
            for name,q in p.items():
                hits=int((q[use].argmax(1)==y[use]).sum())
                result["weekly"].append(dict(week=w,market=m,model=name,n=int(use.sum()),hits=hits,
                    loss=float(-np.log(q[use][np.arange(use.sum()),y[use]].clip(1e-12)).mean())))
    return result
