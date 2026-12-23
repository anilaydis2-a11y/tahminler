"""Three RC9 experiments. All training, selection and evaluation blocks are chronological."""
from collections import defaultdict,deque
from itertools import groupby
import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc4_daily import LABELS
from rc5_data import features
from rc5_engine import Engine,actual,ft,tilt,OUT,markets,reconcile,binary,loss,validate
from rc5_daily import stats,encode
from rc6_daily import split
from rc6_engine import extra,shots
from rc7_model import draw_stats

# 1st half draw, 0-0 at HT, FT draw, 0-0 and 1-1 FT, one-goal game,
# HT lead, HT deficit, lost lead, equalized, FT goal difference, total goals.
PRIOR=np.array([.42,.30,.26,.08,.12,.38,.29,.29,.09,.09,0.,2.7])


def trajectory(rows):
    teams=defaultdict(lambda:deque(maxlen=24))
    venues=defaultdict(lambda:deque(maxlen=16))
    out=[]
    def avg(history):
        return (sum(history,8*PRIOR)+0.)/(len(history)+8)
    for _,block in groupby(rows,key=lambda r:r[0]):
        batch=list(block)
        for _,league,h,a,_,_ in batch:
            u,v=avg(teams[league,h]),avg(teams[league,a])
            x,z=avg(venues[league,h,0]),avg(venues[league,a,1])
            out.append(np.r_[u,v,x,z,abs(u-v),abs(x-z),u[:6]*v[:6],x[:6]*z[:6],
                             abs(u[10]-v[10]+.3),abs(x[10]-z[10]),x[8]*z[9],z[8]*x[9]])
        for _,league,h,a,_,y in batch:
            if y is None:
                continue
            for i,t in enumerate((h,a)):
                f,g,b,c=y[i],y[1-i],y[2+i],y[3-i]
                v=np.array([b==c,b+c==0,f==g,f+g==0,f==g==1,abs(f-g)==1,
                            b>c,b<c,b>c and f<=g,b<c and f>=g,f-g,f+g],float)
                teams[league,t].append(v)
                venues[league,t,i].append(v)
    return np.array(out)


def blend(arrays,weights):
    return sum(a*w for a,w in zip(arrays,weights,strict=True))


def learn_weights(arrays,y):
    n=len(arrays)
    start=np.full(n,1/n)
    def cost(w):
        return loss(blend(arrays,w),y)+.0005*np.sum((w-start)**2)
    result=minimize(cost,start,method="SLSQP",bounds=[(0.,1.)]*n,
                    constraints={"type":"eq","fun":lambda w:w.sum()-1},
                    options={"ftol":1e-10,"maxiter":100})
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError("Mixture optimization failed")
    w=np.clip(result.x,0,1)
    return w/w.sum()


def guard(base,candidate,target):
    a,b=stats(base,target),stats(candidate,target)
    return dict(reference=a["logloss"],candidate=b["logloss"],
                accept=bool(b["logloss"]<a["logloss"] and b["brier"]<=a["brier"]))


def draw_threshold(p,y):
    # F0.5 rewards precision, subject to recall and minimum signal support.
    options=[]
    for q in (.50,.57,.64,.71,.78,.85,.90,.94):
        cut=float(np.quantile(p,q))
        r=draw_stats(p,y,cut)
        if (r["signals"]>=60 and r["recall"]>=.2 and r["precision"]>=y.mean()+.02):
            score=1.25*r["precision"]*r["recall"]/(.25*r["precision"]+r["recall"])
            options.append((score,cut))
    return max(options)[1] if options else None


def probabilities(history,hashes,keys):
    rows,x,disp=features(history,[(*k,"rc9",None) for k in keys])
    days=np.array([r[0] for r in rows])
    season=np.array([r[4] for r in rows])
    leagues=np.array([r[1] for r in rows])
    y=np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,choose,test=split(season,days)
    valid=choose & (days<"2025-04-15")
    confirm=choose & ~valid
    if any(not np.any(m) for m in (train,tune,cal,valid,confirm,test)):
        raise ValueError("Missing RC9 season")
    target=actual(y)
    draw=target["1X2"]==1
    ht=target["HTFT"]//3
    box=extra(rows,shots(hashes))
    base_features=np.column_stack([x,box])
    base=Engine().fit(base_features[train],y[train])
    base.tune(base.raw(base_features[tune],disp[tune]),y[tune])
    traj=trajectory(rows)
    spec=np.column_stack([traj,box,x[:,:10],x[:,58:]])
    z=StandardScaler().fit(spec[train]).transform(spec)
    linear=LogisticRegression(C=.001,max_iter=400).fit(z[train],draw[train])
    tree=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=6,learning_rate=.04,
            l2_regularization=8,min_samples_leaf=100,early_stopping=False,random_state=91).fit(z[train],draw[train])
    # P(HT|FT) is integrated over all three possible final outcomes at inference.
    inverse=[]
    for i in range(3):
        g=train & (target["1X2"]==i)
        model=LogisticRegression(C=.002,max_iter=400).fit(z[g],ht[g])
        if list(model.classes_)!=[0,1,2]:
            raise ValueError("Missing HT class")
        inverse.append(model)
    direct=LogisticRegression(C=.0015,max_iter=400).fit(z[train],target["HTFT"][train])
    if list(direct.classes_)!=list(range(9)):
        raise ValueError("Missing HTFT class")
    def parts(mask):
        r=base.raw(base_features[mask],disp[mask])
        p=base.goal_grid(r,base.params["low"],base.params["draw"])
        b=ft(p)
        v=z[mask]
        draws=[binary(b[:,1]),linear.predict_proba(v),tree.predict_proba(v)]
        inv=np.stack([m.predict_proba(v) for m in inverse],axis=2)
        half=[base.htft(r,b,base.params["nine"],base.params["temperature"]),
              reconcile(r["conditional"],b),reconcile(inv,b),
              reconcile(direct.predict_proba(v).reshape(-1,3,3),b)]
        w=base.params["variance"]
        return p,draws,half,r["corner0"]*(1-w)+r["corner"]*w
    _,d,h,_=parts(cal)
    wd=learn_weights(d,draw[cal].astype(int))
    wh=learn_weights(h,target["HTFT"][cal])
    _,d,h,_=parts(valid)
    gd=guard(d[0],blend(d,wd),draw[valid].astype(int))
    gh=guard(h[0],blend(h,wh),target["HTFT"][valid])
    def predict(mask):
        p,d,h,c=parts(mask)
        if gd["accept"]:
            p=tilt(p,OUT==1,blend(d,wd)[:,1],1.)
        v=blend(h,wh) if gh["accept"] else h[0]
        q=markets(p,reconcile(v.reshape(-1,3,3),ft(p)),c)
        validate(q)
        return q,d,h
    qc,_,_=predict(cal)
    qv,_,_=predict(valid)
    qf,_,_=predict(confirm)
    qt,dt,hts=predict(test)
    cut=draw_threshold(qc["1X2"][:,1],draw[cal])
    evidence=draw_stats(qf["1X2"][:,1],draw[confirm],cut if cut is not None else 2.)
    enabled=bool(cut is not None and evidence["signals"]>=30 and evidence["precision"]>draw[confirm].mean())
    check=draw_stats(qt["1X2"][:,1],draw[test],cut if cut is not None else 2.)
    diagnostics=dict(blocks=[int(m.sum()) for m in (train,tune,cal,valid,confirm,test)],
        draw_weights=wd.tolist(),half_weights=wh.tolist(),draw_guard=gd,half_guard=gh,
        cut=cut,enabled=enabled,confirmation=evidence,draw_test=check,
        draw_models={k:stats(p,draw[test].astype(int)) for k,p in zip(
            ("Skor","Lojistik","Ağaç","RC9"),[*dt,binary(qt["1X2"][:,1])],strict=True)},
        half_models={k:stats(p,target["HTFT"][test]) for k,p in zip(
            ("Temel","Koşullu devre","MS sonucuna göre İY","Dokuz sınıf","RC9"),[*hts,qt["HTFT"]],strict=True)})
    future={}
    if keys:
        mask=season=="rc9"
        q,_,_=predict(mask)
        for i,j in enumerate(np.flatnonzero(mask)):
            future[rows[j][:4]]=encode(q,i)
    sets={}
    for name,mask,q in (("train",train,None),("cal",cal,qc),("valid",valid,qv),("confirm",confirm,qf),("test",test,qt)):
        sets[name]=(leagues[mask],{k:v[mask] for k,v in target.items()},q)
    return sets,future,diagnostics
