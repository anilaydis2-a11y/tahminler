"""RC17. No current odds, lineups or final scores enter pre-match features."""
from collections import defaultdict, deque
from itertools import groupby
import numpy as np
from scipy.special import expit,logit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc4_daily import LABELS
from rc5_engine import actual,norm
from rc6_engine import shots
from rc12_model import form
from rc13_model import profiles
from rc15_model import windows
from rc16_scores import history_features,predict

MARKETS={'1X2':LABELS['1X2'],'HT':list('1X2'),'HTFT':LABELS['HTFT']}

def rolling(rows):
    # Day-blocked residual goal ratings; no updates on an unplayed fixture.
    teams=defaultdict(lambda:deque(maxlen=15))
    rating=defaultdict(float)
    league=defaultdict(lambda:deque(maxlen=240))
    output=[]
    for _,batch in groupby(rows,lambda r:r[0]):
        pending=[]
        for day,l,h,a,season,y in batch:
            keys=(l,h),(l,a)
            home,away=keys
            delta=rating[home]-rating[away]+.28
            expectation=expit(delta)
            effects=[]
            for key in keys:
                recent=list(teams[key])
                effects.append(sum(recent,np.zeros(9))/(len(recent)+5))
            v,w=effects
            base=(sum(league[l],np.array([.26,.43,.10,2.65])*60))/(len(league[l])+60)
            output.append(np.r_[delta,abs(delta),np.exp(-delta**2),base,v,w,abs(v-w),
                                (v[0]+w[0])*(1-abs(expectation-.5)*2)])
            if y is None:
                continue
            f,g,b,c=y[:4]
            diff=(float(f>g)+.5*(f==g)-expectation)
            for i,key in enumerate(keys):
                u,t=y[i+2],y[3-i]
                p,q=y[i],y[1-i]
                pending.append((key,(1-2*i)*diff,np.array([p==q,u==t,u==0 and t==0,
                    p==1 and q==1,u==t and p>q,u==t and p<q,p-u,q-t,p+q<=2],float),
                    np.array([f==g,b==c,f==g==1,f+g],float) if i==0 else None))
        for key,x,row,stats in pending:
            teams[key].append(row)
            rating[key]+=.14*x
            if stats is not None:
                league[key[0]].append(stats)
    return np.asarray(output)

def align(joint,half,final):
    # Iterative proportional fitting preserves both marginal distributions.
    v=np.maximum(joint.reshape(-1,3,3),1e-10)
    for _ in range(100):
        v=v/v.sum(2,keepdims=True)*half[:,:,None]
        v=v/v.sum(1,keepdims=True)*final[:,None,:]
        if np.max(np.abs(v.sum(2)-half))<1e-9:
            return v.reshape(-1,9)
    raise ValueError('Joint distribution failed to converge')

def features(full,box,train):
    codes=np.array([x[1] for x in full])
    data=np.column_stack([form(full,box),profiles(full),history_features(full,box),rolling(full),
                          *[codes==k for k in sorted(set(codes[train]))]])
    return StandardScaler().fit(data[train]).transform(data)

def estimate(z,train,cal,target,balanced):
    # Standalone one-vs-rest binary fit. Restore scale on a disjoint time interval.
    model=LogisticRegression(C=.0015,max_iter=400,class_weight='balanced' if balanced else None)
    model.fit(z[train],target[train])
    raw=model.decision_function(z[~train])[:,None]
    post=LogisticRegression(C=.8,max_iter=300).fit(raw[cal[~train]],target[cal])
    return np.clip(post.predict_proba(raw)[:,1],1e-6,1-1e-6)

def experts(z,y,tr,cal,balanced):
    def one(label,target):
        return estimate(z,tr,cal,y[target]==label,balanced)
    draw=one(1,'1X2')
    win=LogisticRegression(C=.0015,max_iter=400)
    mask=tr&(y['1X2']!=1)
    win.fit(z[mask],y['1X2'][mask])
    p=win.predict_proba(z[~tr])[:,0]
    ft=np.column_stack([(1-draw)*p,draw,(1-draw)*(1-p)])
    half=norm(np.column_stack([one(j,'HT') for j in range(3)]))
    combos=norm(np.column_stack([one(j,'HTFT') for j in range(9)]))
    return {'1X2':ft,'HT':half,'HTFT':align(combos,half,ft)}

def infer(history,files,keys):
    full=sorted(history+[(*k,'future',None) for k in keys],key=lambda r:r[:4])
    tr,cal,valid,test,future=windows(full)
    days=np.array([r[0] for r in full])
    if max(days[tr])>=min(days[cal]) or max(days[cal])>=min(days[valid]) or max(days[valid])>=min(days[test]):
        raise ValueError('Season order')
    if len(set(r[:4] for r in full))!=len(full):
        raise ValueError('Duplicate fixture')
    box=shots(files)
    y=actual(np.array([r[-1] or (-1,)*6 for r in full]))
    y['HT']=y['HTFT']//3
    z=features(full,box,tr)
    normal=experts(z,y,tr,cal,False)
    balanced=experts(z,y,tr,cal,True)
    score,_,_=predict(full,box,tr,cal)
    ref={'1X2':score['1X2'],'HTFT':score['HTFT'],'HT':score['HTFT'].reshape(-1,3,3).sum(2)}
    models={'Skor':ref,'Tekil':normal,'Dengeli':balanced}
    for name,other in [('Skor + Tekil',normal),('Skor + Dengeli',balanced)]:
        models[name]={m:.5*(ref[m]+other[m]) for m in MARKETS}
    fit=valid&(days<'2026-04-01')
    check=valid&~fit
    ix=np.flatnonzero(~tr)
    return ([full[i][:4] for i in ix],models,{k:y[k][ix] for k in MARKETS},
            tuple(mask[ix] for mask in (fit,check,test,future)))
