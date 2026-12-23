"""RC10. Day-blocked training and disjoint tuning, guard, confirmation and test windows."""
from collections import defaultdict, deque
from itertools import groupby
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc5_data import features
from rc5_engine import Engine, actual, ft, OUT, reconcile, markets, norm, rates, extend, validate, binary
from rc5_daily import encode, stats
from rc6_daily import split
from rc6_engine import extra, shots
from rc9_model import probabilities, guard, learn_weights, blend
from rc7_model import draw_stats


def dynamic(rows):
    buf=defaultdict(lambda:deque(maxlen=20))
    values=[]
    prior=np.array([1.35,1.35,.6,.6,.75,.75,.26,1.35])
    def form(key):
        seq=list(buf[key])
        # A short history gives more weight to the pooled longer-term estimate.
        windows=[(sum(seq[-k:],prior*5)/(5+min(k,len(seq)))) for k in (5,10,20)]
        w=min(len(seq)/20,1)
        return blend(windows,[.15+.25*w,.3,.55-.25*w])
    for _,it in groupby(rows,key=lambda r:r[0]):
        day=list(it)
        for _,l,h,a,_,_ in day:
            u,v=form((l,h)),form((l,a))
            values.append(np.r_[u,v,abs(u-v),u[2]*v[3],u[4]*v[5],v[4]*u[5]])
        for _,l,h,a,_,score in day:
            if score is None:
                continue
            for i,t in enumerate((h,a)):
                f,g,b,c=[score[j] for j in (i,1-i,2+i,3-i)]
                buf[l,t].append(np.array([f,g,b,c,f-b,g-c,f==g,3 if f>g else int(f==g)]))
    return np.array(values)


def offsets(rows,p,y):
    # Empirical residuals are shrunk toward zero for small leagues and promoted teams.
    counts=defaultdict(int)
    errors=defaultdict(lambda:np.zeros(3))
    for (_,l,h,a,*_),prob,cls in zip(rows,p,y,strict=True):
        diff=np.eye(3)[cls]-prob
        for k,e in [((l,),diff),((l,h),diff),((l,a),diff[::-1])]:
            counts[k]+=1
            errors[k]+=e
    return {k:v/(counts[k]+(220 if len(k)==1 else 100)) for k,v in errors.items()}


def calibrate(rows,p,bias):
    zero=np.zeros(3)
    delta=np.array([bias.get((l,),zero)+.5*(bias.get((l,h),zero)+bias.get((l,a),zero)[::-1])
                    for _,l,h,a,*_ in rows])
    return norm(np.maximum(.001,p+delta))


def xrate(signal,y):
    r=draw_stats(signal.astype(float),y==1,.5)
    r["false"]=r["signals"]-r["hits"]
    return r


def cuts(lg,p,y,aux):
    # Both the distribution and the independent classifier must support a draw.
    floor=float(np.quantile(aux,.30))
    options=[]
    for quant in (.57,.63,.69,.75,.81,.87,.91):
        t=float(np.quantile(p,quant))
        by={}
        for k in sorted(set(lg.tolist())):
            sample=p[lg==k]
            by[k]=float((len(sample)*np.quantile(sample,quant)+150*t)/(len(sample)+150))
        flags=(p>=np.array([by[k] for k in lg]))&(aux>=floor)
        a=xrate(flags,y)
        if a["signals"]>=60 and a["precision"]>(y==1).mean() and a["recall"]>=.2:
            options.append((a["precision"]+.08*min(.45,a["recall"]),t,by,a))
    if not options:
        return dict(base=None,league={},floor=floor,cal=None)
    _,t,by,a=max(options,key=lambda row:row[0])
    return dict(base=t,league=by,floor=floor,cal=a)


def alert(lg,p,aux,rule):
    if rule["base"] is None:
        return np.zeros(len(p),bool)
    limits=np.array([rule["league"].get(k,rule["base"]) for k in lg])
    return (p>=limits)&(aux>=rule["floor"])


def run(history,hashes,keys):
    baseline,old_future,old=probabilities(history,hashes,keys)
    rows,x,disp=features(history,[(*k,"rc10",None) for k in keys])
    days,leagues,season=[np.array([r[i] for r in rows]) for i in (0,1,4)]
    y=np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,check,test=split(season,days)
    valid=check&(days<"2025-04-15")
    confirm=check&~valid
    target=actual(y)
    state=target["HTFT"]//3
    result=target["1X2"]
    x=np.column_stack([x,extra(rows,shots(hashes)),dynamic(rows)])
    engine=Engine().fit(x[train],y[train])
    z=StandardScaler().fit(x[train]).transform(x)
    def fit(mask,t):
        obj=LogisticRegression(C=.0015,max_iter=500).fit(z[mask],t[mask])
        if list(obj.classes_)!=[0,1,2]:
            raise ValueError("Incomplete transition data")
        return obj
    full=fit(train,result)
    first=fit(train,state)
    transitions=[fit(train&(state==i),result) for i in range(3)]
    def subset(mask):
        return [rows[i] for i in np.flatnonzero(mask)]
    raw=engine.raw(x[tune],disp[tune])
    engine.tune(raw,y[tune])
    bias=offsets(subset(tune),full.predict_proba(z[tune]),result[tune])
    def parts(mask):
        r=engine.raw(x[mask],disp[mask])
        grid=r["dc"]
        line=full.predict_proba(z[mask])
        probs=[ft(grid),line,calibrate(subset(mask),line,bias)]
        ht=first.predict_proba(z[mask])
        matrix=np.stack([m.predict_proba(z[mask]) for m in transitions],axis=1)
        # The middle row comes from the dedicated HT draw expert.
        expert=r["conditional"].copy()
        expert[:,1,:]=matrix[:,1,:]*expert[:,1,:].sum(axis=1,keepdims=True)
        joints=[r["conditional"],matrix*ht[:,:,None],expert]
        w=engine.params["variance"]
        return grid,probs,joints,r["corner0"]*(1-w)+r["corner"]*w
    _,f,j,_=parts(cal)
    fw=learn_weights(f,result[cal])
    jw=learn_weights([reconcile(m,blend(f,fw)) for m in j],target["HTFT"][cal])
    def candidate(mask):
        grid,f,j,c=parts(mask)
        b=blend(f,fw)
        fixed=grid*(b/ft(grid))[:,OUT]
        half=blend([reconcile(m,b) for m in j],jw)
        return markets(fixed,half,c),f[1][:,1]
    v,_=candidate(valid)
    base=baseline["valid"][2]
    g={k:guard(base[k],v[k],target[k][valid]) for k in ("1X2","HTFT")}
    # Check the two halves against exactly the same FT marginals.
    vf=v["1X2"] if g["1X2"]["accept"] else base["1X2"]
    def align(p,final):
        return reconcile(p.reshape(-1,3,3),final)
    g["HTFT"]=guard(align(base["HTFT"],vf),align(v["HTFT"],vf),target["HTFT"][valid])
    sets={"train":baseline["train"]}
    extras={}
    for name,mask in (("cal",cal),("valid",valid),("confirm",confirm),("test",test),("future",season=="rc10")):
        if not mask.any():
            continue
        cand,aux=candidate(mask)
        if name=="future":
            # Recover RC9's aligned per-fixture distributions.
            from rc4_daily import LABELS
            ref={m:np.array([[old_future[r[:4]][m][k] for k in labels] for r in subset(mask)])
                 for m,labels in LABELS.items()}
        else:
            ref=baseline[name][2]
            if not np.array_equal(baseline[name][0],leagues[mask]):
                raise ValueError("RC9 alignment failed")
        q=ref.copy()
        if g["1X2"]["accept"]:
            for k in q:
                if k!="HTFT" and not k.startswith("CORNER"):
                    q[k]=cand[k]
        src=cand if g["HTFT"]["accept"] else ref
        q["HTFT"]=align(src["HTFT"],q["1X2"])
        validate(q)
        sets[name]=(leagues[mask],{k:v[mask] for k,v in target.items()},q)
        extras[name]=(aux,ref,days[mask],cand)
    def inputs(name):
        l,t,q=sets[name]
        return l,q["1X2"][:,1],t["1X2"],extras[name][0]
    rule=cuts(*inputs("cal"))
    def assess(name):
        l,p,t,aux=inputs(name)
        mask=alert(l,p,aux,rule)
        ref=extras[name][1]["1X2"][:,1]
        oldmask=ref>=old["cut"] if old["enabled"] else np.zeros(len(p),bool)
        return mask,xrate(mask,t),xrate(oldmask,t)
    _,a,b=assess("confirm")
    rule.update(confirm=a,previous=b,enabled=bool(a["signals"]>=30 and
        a["precision"]>max((result[confirm]==1).mean(),b["precision"] or 0)
        and (not b["signals"] or a["false"]<b["false"])))
    flags,diagnostic,previous=assess("test")
    used=flags & rule["enabled"]
    data=dict(blocks=old["blocks"],rho=float(engine.rho),full_weights=fw.tolist(),joint_weights=jw.tolist(),
              guards=g,thresholds=rule,draw=xrate(used,result[test]),candidate_draw=diagnostic,
              previous=previous,draw_quality=stats(binary(sets["test"][2]["1X2"][:,1]),(result[test]==1).astype(int)),
              candidate={m:stats(extras["test"][3][m],target[m][test]) for m in ("1X2","HTFT")})
    future={}
    if keys:
        l,p,_,aux=inputs("future")
        live=alert(l,p,aux,rule)&rule["enabled"]
        v=z[season=="rc10"]
        ht=first.predict_proba(v)
        x1=np.stack([rates(m,v) for m in engine.first],axis=1)
        x2=sum(ht[:,i,None]*np.stack([rates(m,extend(v,np.full(len(v),i))) for m in engine.second],axis=1)
               for i in range(3))
        for i,r in enumerate(subset(season=="rc10")):
            future[r[:4]]=dict(q=encode(sets["future"][2],i),x=bool(live[i]),aux=float(aux[i]),
                                goals=[x1[i].tolist(),x2[i].tolist()])
    return sets,future,data,extras["test"][:3],used
