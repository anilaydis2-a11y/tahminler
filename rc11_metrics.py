"""Matched comparisons. Common picks and equal-size lists answer different questions."""
import numpy as np
from rc4_daily import LABELS
from rc5_daily import stats
from rc9_directions import assign,priors
from rc10_metrics import bootstrap
from rc10_model import xrate

NAMES=("RC9","RC10","RC11")


def ranked(prob,k):
    if not 0<=k<=len(prob):
        raise ValueError("Invalid budget")
    return np.argsort(-prob,kind="stable")[:k]


def evidence(p,y,base,fixed,cut):
    pred=p.argmax(1)
    use=p.max(1)>=cut
    n=int(use.sum())
    hits=int((pred[use]==y[use]).sum())
    gain=hits-max(int((y[use]==fixed).sum()),int((y[use]==base[use].argmax(1)).sum()))
    counts=np.bincount(pred[use],minlength=p.shape[1])
    share=float(counts.max()/max(n,1))
    # Require positive incremental hits and avoid an almost constant decision.
    ok=bool(n>=30 and gain>=max(2,.01*n) and share<.95)
    return dict(n=n,hits=hits,net=gain,share=share,ok=ok)


def train_rules(sets,q,ref,aux):
    rules={}
    for m in LABELS:
        def check(name,cut):
            lg,y,_=sets[name]
            return evidence(q[name][m],y[m],priors(ref[m],lg),np.argmax(ref[m]["global_rate"]),cut)
        prob=q["cal"][m].max(1)
        options=[]
        for level in (0,.2,.35,.5,.65,.75,.85,.9):
            cut=round(float(np.quantile(prob,level)),6)
            candidate=check("cal",cut)
            if candidate["ok"]:
                options.append((candidate["net"]/candidate["n"]**.5,-cut))
        cut=-max(options)[1] if options else 2.
        r=check("confirm",cut)
        rules[m]=dict(cut=cut if options else None,enabled=r["ok"],confirm=r)
    def draw(name,t):
        y=sets[name][1]["1X2"]
        return xrate((aux[name]>=t)&(q[name]["1X2"][:,1]>=.25),y)
    options=[]
    for level in (.45,.55,.65,.75,.8,.85,.9):
        cut=round(float(np.quantile(aux["cal"],level)),6)
        r=draw("cal",cut)
        if r["signals"]>=60 and r["recall"]>=.20 and r["precision"]>r["observed"]/r["n"]+.015:
            options.append((r["precision"]+.05*r["recall"],cut))
    cut=max(options)[1] if options else 2.
    valid=draw("confirm",cut)
    enabled=bool(valid["signals"]>=30 and valid["precision"]>=valid["observed"]/valid["n"]+.02 and valid["recall"]>=.2)
    return rules,dict(cut=cut if options else None,enabled=enabled,confirm=valid)


def select(prob,rule):
    return np.where(prob.max(1)>=rule["cut"],prob.argmax(1),-1) if rule["enabled"] else np.full(len(prob),-1)


def summarize(pick,y):
    n=int((pick>=0).sum())
    hits=int((pick==y).sum())
    return dict(n=n,hits=hits,accuracy=hits/n if n else None,coverage=n/len(y))


def delta(a,b,y):
    ok1=a==y
    ok2=b==y
    return dict(n=len(y),changed=int((a!=b).sum()),won=int((ok2&~ok1).sum()),
                lost=int((~ok2&ok1).sum()),net=int(ok2.sum()-ok1.sum()))


def empty():
    return {k:[] for k in ("scores","shared","diff","curve","reliability","draw","audit")}


def compare(out,m,days,lg,y,probs,picks,ref):
    if not len(y):
        return
    top={name:p.argmax(1) for name,p in probs.items()}
    common=np.logical_and.reduce([v>=0 for v in picks.values()])
    budget=min(int((v>=0).sum()) for v in picks.values())
    local=priors(ref[m],lg).argmax(1)
    fixed=np.argmax(ref[m]["global_rate"])
    for name,p in probs.items():
        a=top[name]
        counts=np.bincount(a,minlength=p.shape[1])
        out["scores"].append(dict(market=m,model=name,mode="İlk",**summarize(a,y),
            dominant=LABELS[m][int(counts.argmax())],share=float(counts.max()/len(y)),
            net=int((a==y).sum()-max((fixed==y).sum(),(local==y).sum()))))
        b=picks[name]
        use=b>=0
        dist=np.bincount(b[use],minlength=p.shape[1])
        out["scores"].append(dict(market=m,model=name,mode="Seçim",**summarize(b,y),
            dominant=LABELS[m][int(dist.argmax())] if use.any() else None,
            share=float(dist.max()/use.sum()) if use.any() else None,
            net=int((b==y).sum()-max((fixed==y[use]).sum(),(local[use]==y[use]).sum())) if use.any() else None))
        for tag,mask in (("Ortak",common),("RC11 listesi",picks["RC11"]>=0)):
            out["shared"].append(dict(market=m,model=name,mode=tag,**summarize(np.where(mask,a,-1),y)))
        # Equal-budget rows use separate rankings within each model's approved choices.
        ids=np.flatnonzero(use)
        chosen=ids[ranked(p[ids].max(1),budget)]
        out["shared"].append(dict(market=m,model=name,mode="Eşit sayı",
            **summarize(np.where(np.isin(np.arange(len(y)),chosen),a,-1),y)))
        for fraction in (.1,.2,.3,.5,.75,1.):
            k=int(len(p)*fraction)
            if k:
                ii=ranked(p.max(1),k)
                hits=int((a[ii]==y[ii]).sum())
                out["curve"].append(dict(market=m,model=name,n=k,hits=hits,coverage=k/len(y),accuracy=hits/k))
        if name!="RC11":
            for desc,mask in (("Tümü",np.ones(len(y),bool)),("Ortak",common),("RC11 listesi",picks["RC11"]>=0)):
                out["diff"].append(dict(market=m,against=name,mode=desc,
                    **delta(a[mask],top["RC11"][mask],y[mask])))
            if m in ("1X2","HTFT"):
                out["audit"].append(dict(market=m,against=name,n=len(y),
                      **bootstrap(days,p,probs["RC11"],y)))
        if m=="1X2":
            for frac in (.2,.35,.5):
                k=int(len(y)*frac)
                if k:
                    flags=np.zeros(len(y),bool)
                    flags[ranked(p[:,1],k)]=True
                    out["draw"].append(dict(model=name,**xrate(flags,y)))
    p=probs["RC11"]
    for league in sorted(set(lg.tolist())):
        mask=lg==league
        v=p[mask]
        t=y[mask]
        n=len(t)
        # ECE with fixed bins, shrunk toward 0 reliability for sparse samples.
        good=v.argmax(1)==t
        conf=v.max(1)
        bins=np.minimum(9,(10*conf).astype(int))
        ece=sum(abs(float((good[bins==b]-conf[bins==b]).sum())) for b in range(10))/n
        out["reliability"].append(dict(league=league,market=m,n=n,accuracy=float(good.mean()),ece=ece,
            score=round(100*(1-ece)*n/(n+50),1),limited=n<50))


def historical(sets,q,base,days,ref,rules,oldrules):
    out=empty()
    lg,y,ten=sets["test"]
    for m,labels in LABELS.items():
        p={"RC9":base[m],"RC10":ten[m],"RC11":q["test"][m]}
        picks={k:assign(p[k],priors(ref[m],lg),labels,oldrules[k][m])[3] for k in ("RC9","RC10")}
        picks["RC11"]=select(p["RC11"],rules[m])
        compare(out,m,days,lg,y[m],p,picks,ref)
    return out


def live(events,ref):
    out=empty()
    for m,labels in LABELS.items():
        rows=[r for r in events if r["market"]==m]
        if not rows:
            continue
        y=np.array([labels.index(r["actual"]) for r in rows])
        p={name:np.array([[r["models"][name][k] for k in labels] for r in rows]) for name in NAMES}
        picks={name:np.array([labels.index(r["picks"][name]) if r["picks"][name]!="PAS" else -1 for r in rows]) for name in NAMES}
        compare(out,m,[r["day"] for r in rows],np.array([r["league"] for r in rows]),y,p,picks,ref)
    return out
