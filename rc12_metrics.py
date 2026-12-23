"""RC12 selection policy, matched controls and prospective net-hit monitoring."""
from datetime import date,timedelta
import numpy as np
from rc4_daily import LABELS
from rc5_daily import stats
from rc10_metrics import bootstrap
from rc10_model import xrate
from rc11_metrics import ranked,delta
from rc12_model import BASE,NAMES


def lower(hits,n):
    if not n:
        return 0.
    z=1.96
    p=hits/n
    return (p+z*z/(2*n)-z*(p*(1-p)/n+z*z/(4*n*n))**.5)/(1+z*z/n)


def thresholds(p,y,learn,a,b,reference):
    # Score candidate thresholds in one block. No threshold search on b or on the test.
    raw=p.argmax(1)
    prob=p.max(1)
    fixed=int(np.argmax(reference["global_rate"]))
    labels=[]
    for k in range(p.shape[1]):
        take=a & (raw==k)
        n=int(take.sum())
        hits=int((y[take]==k).sum())
        labels.append(dict(n=n,hits=hits,lower=lower(hits,n),base=reference["global_rate"][k],
                           allowed=bool(n>=20 and hits/n>reference["global_rate"][k])))
    allow=np.array([r["allowed"] for r in labels])[raw]
    def metric(cut,mask):
        idx=mask & allow & (prob>=cut)
        n=int(idx.sum())
        hits=int((raw[idx]==y[idx]).sum())
        edge=hits-int((y[idx]==fixed).sum())
        return dict(n=n,hits=hits,net=edge,accuracy=hits/n if n else None,
                    coverage=n/int(mask.sum()),lower=lower(hits,n))
    options=[]
    for level in (0,.2,.35,.5,.6,.7,.8,.85,.9):
        cut=round(float(np.quantile(prob[learn],level)),6)
        z=metric(cut,a)
        if z["n"]>=40 and z["net"]>=2:
            options.append((z["lower"]+.055*z["coverage"]**.5,cut))
    cut=max(options)[1] if options else 2.
    fit=metric(cut,a)
    confirm=metric(cut,b)
    ok=bool(options and confirm["n"]>=30 and confirm["net"]>=2 and confirm["lower"]>0)
    return dict(cut=cut if options else None,enabled=ok,labels=labels,fit=fit,confirm=confirm)


def signal(p,y,learn,a,b,test):
    def assess(cut,mask):
        return xrate(p[mask]>=cut,y[mask].astype(int))
    options=[]
    for level in (.5,.6,.7,.75,.8,.85,.9):
        cut=round(float(np.quantile(p[learn],level)),6)
        r=assess(cut,a)
        if r["signals"]>=40 and r["recall"]>=.2 and r["precision"]>y[a].mean()+.01:
            options.append((r["precision"]+.05*r["recall"],cut))
    cut=max(options)[1] if options else 2.
    check=assess(cut,b)
    ok=bool(options and check["signals"]>=30 and check["recall"]>=.2 and check["precision"]>y[b].mean()+.01)
    return dict(cut=cut if options else None,enabled=ok,confirm=check,
        candidate=assess(cut,test),active=assess(cut if ok else 2.,test))


def selected(p,rule):
    k=p.argmax(1)
    if not rule["enabled"]:
        return np.full(len(k),-1)
    ok=np.array([r["allowed"] for r in rule["labels"]])[k]
    return np.where(ok & (p.max(1)>=rule["cut"]),k,-1)


def decision(q,rules,model,blocked):
    result={}
    for m,labels in LABELS.items():
        p=np.array([[q[m][k] for k in labels]])
        rule=rules[m]
        i=int(p.argmax())
        j=int(selected(p,rule)[0])
        strength=rule["labels"][i]
        edge=float(p.max()-strength["base"])
        if m in blocked:
            j=-1
            why="Referansa dönüş"
        elif not rule["enabled"]:
            why="Market doğrulanmadı"
        elif not strength["allowed"]:
            why="Yön için kanıt yetersiz"
        elif j<0:
            why="Olasılık eşik altında"
        else:
            why=f"{model[m]} · eşik %{100*rule['cut']:.1f} · ligler geneli fark {100*edge:+.1f} puan"
        rank=min(float(p.max()),rule["confirm"]["lower"],strength["lower"])
        level="Yüksek" if rank>=.60 else "Orta" if rank>=.40 else "Düşük"
        result[m]=dict(pick=labels[j] if j>=0 else "PAS",top=labels[i],prob=float(p.max()),
                       confidence=level if j>=0 else "PAS",rank=rank if j>=0 else 0.,reason=why)
    return result


def rollback(events,day):
    start=(date.fromisoformat(day)-timedelta(days=30)).isoformat()
    state={}
    for m in LABELS:
        rows=[r for r in events if r["market"]==m and start<=r["day"]<day]
        net=sum(int(r["trial"]==r["actual"])-int(r["base"]==r["actual"]) for r in rows)
        state[m]=dict(n=len(rows),net=net,blocked=len(rows)>=30 and net<0)
    return state


def metrics(y,p,mask):
    n=int(mask.sum())
    hits=int((p[mask].argmax(1)==y[mask]).sum())
    return dict(n=n,hits=hits,accuracy=hits/n if n else None)


def evaluate(refs,q,y,days,test,rules):
    data=dict(scores=[],delta=[],curve=[],audit=[],classes=[],equal=[],leaders=[])
    dates=days[test]
    for m,labels in LABELS.items():
        t=y[m][test]
        prob={name:refs[name][m][test] for name in NAMES[:-1]}
        prob["RC12"]=q[m][test]
        pick=selected(prob["RC12"],rules[m])
        ok=pick>=0
        total=len(t)
        ids=ranked(prob["RC12"].max(1),int(.2*total))
        for name,p in prob.items():
            v=stats(p,t)
            data["scores"].append(dict(market=m,model=name,**v,hits=int((p.argmax(1)==t).sum())))
            for frac in (.1,.2,.3,.5,.75,1.):
                n=int(total*frac)
                if not n:
                    continue
                k=ranked(p.max(1),n)
                hits=int((p[k].argmax(1)==t[k]).sum())
                data["curve"].append(dict(market=m,model=name,n=n,hits=hits,coverage=n/total,accuracy=hits/n))
            for mode,mask in (("RC12 seçimleri",ok),("RC12 ilk %20",np.isin(np.arange(total),ids))):
                data["equal"].append(dict(market=m,model=name,mode=mode,**metrics(t,p,mask)))
            if name!="RC12":
                data["delta"].append(dict(market=m,against=name,**delta(p.argmax(1),prob["RC12"].argmax(1),t)))
                if m in ("1X2","HTFT") and name==BASE:
                    data["audit"].append(dict(market=m,against=name,**bootstrap(dates,p,prob["RC12"],t)))
        for i,k in enumerate(labels):
            a=prob["RC12"].argmax(1)==i
            h=int(((t==i)&a).sum())
            data["classes"].append(dict(market=m,label=k,n=int(a.sum()),hits=h,selected=int((pick==i).sum()),
                actual=int((t==i).sum()),precision=h/int(a.sum()) if a.any() else None,lower=lower(h,int(a.sum()))))
        candidates=[x for x in data["scores"] if x["market"]==m]
        best=min(x["logloss"] for x in candidates)
        data["leaders"].append(dict(market=m,loss=best,models=" · ".join(x["model"] for x in candidates if abs(x["logloss"]-best)<1e-9)))
    return data


def recent(events,day):
    reports=[]
    for window in (7,14,30):
        start=(date.fromisoformat(day)-timedelta(days=window-1)).isoformat()
        for m in LABELS:
            rows=[r for r in events if r["market"]==m and start<=r["day"]<=day]
            if not rows:
                continue
            for name in NAMES:
                h=sum(r["models"][name]==r["actual"] for r in rows)
                reports.append(dict(days=window,market=m,model=name,n=len(rows),hits=h,accuracy=h/len(rows)))
    return reports
