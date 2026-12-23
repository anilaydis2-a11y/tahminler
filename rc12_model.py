"""Day-blocked predictors and independent market validation for the RC12 experiment."""
from collections import defaultdict,deque
from itertools import groupby
import numpy as np
from scipy.special import expit,logit
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from rc4_daily import LABELS
from rc5_engine import actual,binary,norm,reconcile,validate
from rc5_daily import stats
from rc6_engine import shots
from rc9_model import probabilities
from rc11_model import run as run11, aligned
from rc10_model import xrate

NAMES=("RC9","RC10","RC11","RC12")
BASE="RC10"


def form(rows,box):
    # Opponent-adjusted performance is the residual from pre-match Elo expectations.
    elo=defaultdict(lambda:1500.)
    teams=defaultdict(lambda:deque(maxlen=20))
    leagues=defaultdict(lambda:deque(maxlen=380))
    out=[]
    for day,block in groupby(rows,key=lambda r:r[0]):
        batch=list(block)
        pending=[]
        for key in batch:
            d,l,h,a,s,y=key
            gap=elo[l,h]-elo[l,a]+55
            e=1/(1+10**(-gap/400))
            def view(team):
                data=list(teams[l,team])
                v=sum(data,np.zeros(8))
                # Goal conversion uses only games with usable shot counts.
                eff=(v[0]+5)/(v[1]+45)
                ont=(v[0]+5)/(v[2]+16)
                short=sum((r[3] for r in data[-4:]))/(len(data[-4:])+2)
                long=sum((r[3] for r in data[:-4]))/(len(data[:-4])+4)
                return np.array([eff,ont,(v[2]+16)/(v[1]+45),v[3]/(len(data)+4),short-long,
                     (v[4]+6.5)/(len(data)+5),(v[5]+6.5)/(len(data)+5),
                     (v[6]+2)/(len(data)+5),(v[7]+1.3)/(len(data)+5)])
            x,z=view(h),view(a)
            lg=leagues[l]
            prior=(sum(lg,np.array([2.65,.26,.42])*50))/(len(lg)+50)
            out.append(np.r_[e,abs(e-.5),prior,x,z,abs(x-z),x[7]*z[7],x[8]*z[8]])
            if y is not None:
                pending.append((key,e))
        for key,e in pending:
            _,l,h,a,_,y=key
            leagues[l].append(np.array([y[0]+y[1],y[0]==y[1],y[2]==y[3]],float))
            for i,t in enumerate((h,a)):
                f,g=y[i],y[1-i]
                error=(1 if f>g else .5 if f==g else 0)-(e if i==0 else 1-e)
                elo[l,t]+=20*error
                b=box.get(key[:4])
                obs=[f,b[i],b[2+i]] if b is not None else [0,0,0]
                teams[l,t].append(np.array([*obs,error,f,g,y[2]==y[3],f==g],float))
    return np.array(out)


def reference(history,hashes,keys):
    # Predictions for the replay rows use a blank twin on the same day. RC9–11 update
    # team state only after all rows for a day, and skip updates for blank twins.
    rows=sorted(history+[(*key,"future",None) for key in keys],key=lambda r:r[:4])
    mask=[r[:4] for r in rows if r[4] in ("2627","future")]
    if not mask or len(set(mask))!=len(mask):
        raise ValueError("No replay data or duplicate fixture")
    sets,q,b,days,info,order,_=run11(history,hashes,mask)
    if order!=mask or list(days)!=[r[0] for r in rows if r[4]=="2526"]:
        raise ValueError("Version alignment failed")
    _,nine,_=probabilities(history,hashes,mask)
    refs={"RC9":{},"RC10":{},"RC11":{}}
    for m,labels in LABELS.items():
        refs["RC9"][m]=np.vstack([b[m],[[nine[k][m][t] for t in labels] for k in mask]])
        for name,source in (("RC10",{k:v[2] for k,v in sets.items()}),("RC11",q)):
            refs[name][m]=np.vstack([source["test"][m],source["future"][m]])
    for group in refs.values():
        validate(group)
    return rows,refs


def fit_predictions(rows,refs,box):
    season=np.array([r[4] for r in rows])
    train=np.isin(season,["2223","2324","2425"])
    if not np.all(train[:train.sum()]):
        raise ValueError("Training and replay overlap")
    x=form(rows,box)
    z=StandardScaler().fit(x[train]).transform(x)
    target=actual(np.array([r[5] if r[5] is not None else [-1]*6 for r in rows]))
    ht=target["HTFT"]//3
    result=target["1X2"]
    def predict(use,y):
        return LogisticRegression(C=.008,max_iter=400).fit(z[use],y[use]).predict_proba(z[~train])
    h=predict(train,ht)
    full=predict(train,result)
    expert=predict(train & (ht==1),result)
    draws=predict(train,(result==1).astype(int))[:,1]
    evalrows=[r for r in rows if r[4] in ("2526","2627","future")]
    days=np.array([r[0] for r in evalrows])
    lg=np.array([r[1] for r in evalrows])
    y={m:v[~train] for m,v in target.items()}
    learn=days<"2025-11-01"
    a=(days>="2025-11-01")&(days<"2026-02-01")
    b=(days>="2026-02-01")&np.array([r[4]=="2526" for r in evalrows])
    test=np.array([r[4]=="2627" for r in evalrows])
    future=np.array([r[4]=="future" for r in evalrows])
    if not (learn.any() and a.any() and b.any() and test.any() and
            max(days[learn])<min(days[a])<=max(days[a])<min(days[b])<=max(days[b])<min(days[test])):
        raise ValueError("Invalid RC12 validation windows")
    anchor=refs[BASE]
    p=anchor["1X2"]
    def calibrate(prob,labels):
        v=logit(np.clip(prob,1e-6,1-1e-6)).reshape(-1,1)
        model=LogisticRegression(C=.5,max_iter=400).fit(v[learn],labels[learn])
        return model.predict_proba(v)[:,1]
    xd=calibrate(.50*p[:,1]+.25*full[:,1]+.25*draws,y["1X2"]==1)
    v=norm(.75*p+.25*full)
    v[:,[0,2]]*=((1-xd)/(1-v[:,1]))[:,None]
    v[:,1]=xd
    joint=anchor["HTFT"].reshape(-1,3,3)
    prob=joint.sum(2)
    xh=calibrate(.6*prob[:,1]+.4*h[:,1],y["HTFT"]//3==1)
    marginal=prob.copy()
    marginal[:,[0,2]]*=((1-xh)/(1-prob[:,1]))[:,None]
    marginal[:,1]=xh
    cond=norm(joint)
    ids=learn & (y["HTFT"]//3==1)
    def score(w):
        pred=(1-w)*cond[ids,1]+w*expert[ids]
        return stats(pred,y["1X2"][ids])["logloss"]
    w=min([0.,.25,.5,.75,1.],key=score)
    cond[:,1]=(1-w)*cond[:,1]+w*expert
    refs["Uzman"]={"1X2":v,"HTFT":(cond*marginal[:,:,None]).reshape(-1,9)}
    return evalrows,days,lg,y,(learn,a,b,test,future),xd,xh,w,x[~train]


def grade(base,candidate,y,blocks):
    records=[]
    for use in blocks:
        if not use.any():
            raise ValueError("Empty validation block")
        u=stats(base[use],y[use])
        v=stats(candidate[use],y[use])
        net=int((candidate[use].argmax(1)==y[use]).sum()-(base[use].argmax(1)==y[use]).sum())
        records.append(dict(n=int(use.sum()),net=net,loss=u["logloss"]-v["logloss"],
                            brier=u["brier"]-v["brier"]))
    return dict(blocks=records,ok=all(r["net"]>=0 and r["loss"]>1e-7 and r["brier"]>=0 for r in records),
                gain=sum(r["loss"] for r in records))


def route(refs,y,blocks,rollback=()):
    selected,decisions={},{}
    for m in LABELS:
        def get(name):
            p=refs[name][m]
            return aligned(p,selected["1X2"]) if m=="HTFT" else p
        base=get(BASE)
        scores={name:grade(base,get(name),y[m],blocks) for name in refs if name!=BASE and m in refs[name]}
        options=[name for name,v in scores.items() if v["ok"]]
        candidate=max(options,key=lambda k:scores[k]["gain"]) if options else BASE
        name=BASE if m in rollback else candidate
        decisions[m]=dict(model=name,validated=candidate,checks=scores,rollback=m in rollback,constraint=False)
        selected[m]=get(name)
    masks=validate_fix(selected,refs[BASE])
    return selected,decisions,masks


def validate_fix(q,ref):
    masks={}
    for group in (["BTTS","OU 1.5","OU 2.5","OU 3.5"],["CORNER 8.5","CORNER 9.5","CORNER 10.5"]):
        ordered=group[1:] if group[0]=="BTTS" else group
        bad=np.logical_or.reduce([q[b][:,1]>q[a][:,1]+1e-12 for a,b in zip(ordered,ordered[1:])])
        if group[0]=="BTTS":
            bad|=q["BTTS"][:,1]>q["OU 1.5"][:,1]+1e-12
        for m in group:
            masks[m]=bad
            q[m]=np.where(bad[:,None],ref[m],q[m])
    validate(q)
    return masks
