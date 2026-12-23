"""RC11 shadow challengers. All state updates happen after the entire Istanbul day."""
from collections import defaultdict, deque
from datetime import date
from itertools import groupby
import numpy as np
from scipy.stats import nbinom
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc4_daily import LABELS
from rc5_data import features
from rc5_engine import (actual, binary, ft, glm, independent, markets, norm, rates,
                        reconcile, validate, pmf, loss)
from rc5_daily import stats
from rc6_daily import split
from rc6_engine import shots, extra
from rc9_model import guard
from rc10_model import run as reference_run

# Goals, corners, attempts, on-target rates, HT draw, lead retained, deficit erased, HT for/against.
PRIOR=np.array([1.34,1.34,5,5,12,12,4,4,.42,.25,.10,.60,.60])


def profiles(rows,box):
    state=defaultdict(lambda:[np.zeros_like(PRIOR),0.,None])
    played=defaultdict(lambda:deque(maxlen=24))
    values=[]
    for day,batch in groupby(rows,key=lambda r:r[0]):
        now=date.fromisoformat(day).toordinal()
        batch=list(batch)
        def fetch(key):
            vec,n,last=state[key]
            if last is not None and now<last:
                raise ValueError("Rows out of order")
            decay=2**(-(now-last)/90) if last is not None else 1.
            return vec*decay,n*decay
        def view(key,prior,strength):
            vec,n=fetch(key)
            return (vec+prior*strength)/(n+strength)
        def team(l,t,side):
            key=(l,t)
            dates=played[key]
            u=view(key,PRIOR,5.)
            v=view((l,t,side),u,6.)
            rest=min(30,now-dates[-1]) if dates else 10
            return np.r_[u,v,rest,sum(now-d<=14 for d in dates),len(dates)>0,
                         u[6]/u[4],u[7]/u[5],u[0]/u[4],u[1]/u[5]]
        for _,l,h,a,_,_ in batch:
            u,v=team(l,h,0),team(l,a,1)
            values.append(np.r_[u,v,abs(u[:13]-v[:13]),u[0]*v[1],v[0]*u[1],
                               abs(u[0]*v[1]-v[0]*u[1]),u[8]*v[8]])
        for r in batch:
            _,l,h,a,_,y=r
            if y is None:
                continue
            b=box.get(r[:4],(12,12,4,4))
            for i,t in enumerate((h,a)):
                f,g,j,k=y[i],y[1-i],y[2+i],y[3-i]
                value=np.array([f,g,y[4+i],y[5-i],b[i],b[1-i],b[2+i],b[3-i],
                                j==k,j>k and f>g,j<k and f>=g,j,k],float)
                played[l,t].append(now)
                for key in ((l,t),(l,t,i)):
                    vec,n=fetch(key)
                    state[key]=[vec+value,n+1,now]
    return np.array(values)


def biv(h,a,shared):
    # Home=U+W, away=V+W. Integrate the independent shared Poisson W.
    if np.any(shared<0) or np.any(shared>=np.minimum(h,a)):
        raise ValueError("Invalid common intensity")
    base=independent(h-shared,a-shared)
    mix=pmf(shared)
    p=np.zeros_like(base)
    for k in range(p.shape[1]):
        p[:,k:,k:]+=base[:,:15-k,:15-k]*mix[:,k,None,None]
    return norm(p,(1,2))


def corners(h,a,alpha):
    # Independent team counts, each with its own NB2 dispersion.
    if np.any(h<=0) or np.any(a<=0):
        raise ValueError("Invalid rate")
    k=np.arange(11)
    u,v=[nbinom.pmf(k,1/b,1/(1+b*mu[:,None])) for mu,b in zip((h,a),alpha,strict=True)]
    mass=u[:,:,None]*v[:,None,:]
    return np.clip(np.stack([1-mass[:,k[:,None]+k<=n].sum(1) for n in (8,9,10)],axis=1),0,1)


def lr(z,y,c=.002):
    model=LogisticRegression(C=c,max_iter=450).fit(z,y)
    if list(model.classes_)!=list(range(len(model.classes_))):
        raise ValueError("Missing class")
    return model


class Challenger:
    def __init__(self,x,y,l,train,tune):
        self.z=StandardScaler().fit(x[train]).transform(x)
        self.l=l
        z=self.z[train]
        r=actual(y)
        ft_y=r["1X2"][train]
        ht=r["HTFT"][train]//3
        self.pool=lr(z,ft_y)
        self.locals={}
        for league in sorted(set(l[train].tolist())):
            idx=l[train]==league
            if idx.sum()>=100 and len(np.unique(ft_y[idx]))==3:
                self.locals[league]=(lr(z[idx],ft_y[idx],.001),idx.sum()/(idx.sum()+1600))
        self.first=lr(z,ht)
        self.transition=[lr(z[ht==i],ft_y[ht==i]) for i in range(3)]
        self.experts=[lr(z[ht==1],(ft_y[ht==1]==i).astype(int),.003) for i in range(3)]
        self.goal=[glm(z,t) for t in y[train,:2].T]
        self.corner=[glm(z,t) for t in y[train,4:6].T]
        self.draw=lr(z,(ft_y==1).astype(int))
        v=self.z[tune]
        h,a=[rates(m,v) for m in self.goal]
        truth=y[tune]
        self.rho=float(np.clip(np.mean((truth[:,0]-h)*(truth[:,1]-a))/np.mean(np.minimum(h,a)),0,.22))
        self.alpha=[]
        for model,t in zip(self.corner,truth[:,4:6].T,strict=True):
            mu=np.clip(model.predict(v),.25,16)
            self.alpha.append(float(np.clip(np.sum((t-mu)**2-mu)/np.sum(mu**2),.01,.5)))
        p,base,local=self.lines(tune)
        self.second=lr(self.draw_features(v,p,local),(r["1X2"][tune]==1).astype(int),.25)

    def lines(self,mask):
        z=self.z[mask]
        h,a=[rates(m,z) for m in self.goal]
        p=biv(h,a,self.rho*np.minimum(h,a))
        base=self.pool.predict_proba(z)
        local=base.copy()
        for key,(model,w) in self.locals.items():
            use=self.l[mask]==key
            if use.any():
                local[use]=base[use]*(1-w)+w*model.predict_proba(z[use])
        return p,base,local

    def draw_features(self,z,p,local):
        return np.column_stack([self.draw.predict_proba(z)[:,1],ft(p)[:,1],local[:,1],
            abs(local[:,0]-local[:,2]),p[:,0,0],p[:,1,1],p[:,2,2]])*10

    def predict(self,mask):
        z=self.z[mask]
        p,base,local=self.lines(mask)
        first=self.first.predict_proba(z)
        markov=np.stack([m.predict_proba(z) for m in self.transition],axis=1)
        plain=markov*first[:,:,None]
        specialist=norm(np.column_stack([m.predict_proba(z)[:,1] for m in self.experts]))
        markov[:,1,:]=.5*markov[:,1,:]+.5*specialist
        joint=first[:,:,None]*markov
        draw=self.second.predict_proba(self.draw_features(z,p,local))[:,1]
        init=.4*ft(p)+.4*local+.2*joint.sum(axis=1)
        final=init.copy()
        final[:,1]=.65*init[:,1]+.35*draw
        final[:,[0,2]]*=((1-final[:,1])/(1-init[:,1]))[:,None]
        co=corners(*[np.clip(m.predict(z),.25,16) for m in self.corner],self.alpha)
        q=markets(p,reconcile(joint,ft(p)),co)
        q["HTFT"]=reconcile(joint,final)
        q["1X2"]=final
        validate(q)
        alt={"Genel":("1X2",base),"Lig":("1X2",local),"Çift Poisson":("1X2",ft(p)),
             "X filtresi öncesi":("1X2",init),"Markov":("HTFT",reconcile(plain,final)),
             "Markov + X uzmanları":("HTFT",q["HTFT"])}
        return q,alt,draw,first


def aligned(p,f):
    return reconcile(p.reshape(-1,3,3),f)


def coherent(q):
    # Preserve nested lines even when adjacent markets choose different engines.
    for k in ("OU ","CORNER "):
        ms=[m for m in LABELS if m.startswith(k)]
        for a,b in zip(ms,ms[1:]):
            q[b]=binary(np.minimum(q[a][:,1],q[b][:,1]))
    q["BTTS"]=binary(np.minimum(q["BTTS"][:,1],q["OU 1.5"][:,1]))
    validate(q)
    return q


def combine(base,cand,weights):
    out={}
    for m in LABELS:
        a,b=base[m],cand[m]
        if m=="HTFT":
            a,b=aligned(a,out["1X2"]),aligned(b,out["1X2"])
        w=weights.get(m,0.)
        out[m]=(1-w)*a+w*b
    return coherent(out)


def gates(sets,candidates):
    weights,details={},{}
    _,y,b=sets["cal"]
    _,target,old=sets["valid"]
    for m in LABELS:
        a,c=b[m],candidates["cal"][0][m]
        u,v=old[m],candidates["valid"][0][m]
        if m=="HTFT":
            for block,probs in (("cal",b),("valid",old)):
                f=combine(probs,candidates[block][0],weights)["1X2"]
                if block=="cal":
                    a,c=aligned(a,f),aligned(c,f)
                else:
                    u,v=aligned(u,f),aligned(v,f)
        w=min((0.,.25,.5,.75,1.),key=lambda k:loss((1-k)*a+k*c,y[m]))
        info=guard(u,(1-w)*u+w*v,target[m])
        weights[m]=w if info["accept"] else 0.
        details[m]=dict(info,weight=weights[m],trial=w)
    # Recheck coupled constraints after blending, dropping harmful adjustments.
    for _ in range(len(weights)+1):
        q=combine(old,candidates["valid"][0],weights)
        bad=[m for m in weights if m not in ("HTFT","1X2") and weights[m] and not guard(old[m],q[m],target[m])["accept"]]
        if not bad:
            break
        for m in bad:
            weights[m]=0.
            details[m].update(weight=0.,accept=False)
    return weights,details


def rolling(x,y,l,seasons,days):
    folds=[]
    for end,prior in (("2324",["2223"]),("2425",["2223","2324"]),("2526",["2324","2425"])):
        prev=np.isin(seasons,prior)
        cut=sorted(days[prev])[int(prev.sum()*.82)]
        fit=prev&(days<cut)
        tune=prev&~fit
        mask=seasons==end
        if not (max(days[fit])<min(days[tune]) and max(days[tune])<min(days[mask])):
            raise ValueError("Invalid time fold")
        model=Challenger(x,y,l,fit,tune)
        q,_,_,_=model.predict(mask)
        for m,t in actual(y[mask]).items():
            folds.append(dict(season=end,market=m,train=int(fit.sum()),tune=int(tune.sum()),
                              until=str(max(days[tune])),start=str(min(days[mask])),**stats(q[m],t)))
    return folds


def run(history,hashes,keys):
    sets,_,_,extra10,_=reference_run(history,hashes,keys)
    rows,x,_=features(history,[(*k,"rc11",None) for k in keys])
    days,l,seasons=[np.array([r[i] for r in rows]) for i in (0,1,4)]
    y=np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,check,test=split(seasons,days)
    box=shots(hashes)
    design=np.column_stack([x,extra(rows,box),profiles(rows,box)])
    model=Challenger(design,y,l,train,tune)
    masks=dict(cal=cal,valid=check&(days<"2025-04-15"),confirm=check&(days>="2025-04-15"),test=test)
    if keys:
        masks["future"]=seasons=="rc11"
    candidate={}
    for name,mask in masks.items():
        if not np.array_equal(sets[name][0],l[mask]):
            raise ValueError("Alignment error")
        candidate[name]=model.predict(mask)
        if name!="future" and any(not np.array_equal(sets[name][1][k],v) for k,v in actual(y[mask]).items()):
            raise ValueError("Target mismatch")
    w,g=gates(sets,candidate)
    q={k:combine(sets[k][2],v[0],w) for k,v in candidate.items()}
    contributions=[]
    t=sets["test"][1]
    for name,(m,a) in candidate["test"][1].items():
        contributions.append(dict(name=name,market=m,**stats(a,t[m])))
    for m in LABELS:
        for name,arr in (("RC10",sets["test"][2]),("Aday",candidate["test"][0]),("RC11",q["test"])):
            contributions.append(dict(name=name,market=m,**stats(arr[m],t[m])))
    contributions.append(dict(name="İlk yarı",market="HT",**stats(candidate["test"][3],t["HTFT"]//3)))
    info=dict(rho=model.rho,alpha=model.alpha,guards=g,components=contributions,folds=rolling(design,y,l,seasons,days))
    future=[r[:4] for r in rows if r[4]=="rc11"]
    return sets,q,extra10[1],days[test],info,future,{k:v[2] for k,v in candidate.items()}
