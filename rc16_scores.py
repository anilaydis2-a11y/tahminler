"""Pre-match score distributions. Never supply today's halftime result to predict()."""
from collections import defaultdict,deque
from itertools import groupby
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import PoissonRegressor
from rc5_engine import dc,independent,learn_rho,OUT,I,J,binary,norm
from rc11_model import aligned
from rc12_model import form
from rc13_model import profiles
from rc14_model import workload

def history_features(rows,box):
    # Recent shots for and against, independent of row order within a day.
    by=defaultdict(lambda:deque(maxlen=18))
    prior=np.array([12,12,4,4,1.35,1.35,.34,.34])
    out=[]
    for day,block in groupby(rows,key=lambda r:r[0]):
        todo=[]
        for r in block:
            _,l,h,a,_,y=r
            value=[]
            for i,t in enumerate([h,a]):
                q=by[l,t]
                value.extend((sum(q,4*prior))/(4+len(q)))
                if y is not None:
                    s=box.get(r[:4],prior[:4])
                    todo.append((q,np.array([s[i],s[1-i],s[2+i],s[3-i],y[i],y[1-i],
                                              y[i]==0,y[1-i]==0])))
            out.append(value)
        for q,data in todo:
            q.append(data)
    return np.asarray(out)

def state(diff):
    d=np.clip(diff,-2,2)
    return np.column_stack([d,d==0,d>0,d<0,abs(d)==2]).astype(float)

def result(p):
    return np.column_stack([p[:,OUT==i].sum(1) for i in range(3)])

def transitions(first,rates):
    # Condition on the actual margin for the final outcome, grouping only the
    # second-half goal rates at +/-2. Keep even the tails of the 15x15 grid.
    joint=np.zeros((len(first),3,3))
    for key in range(-2,3):
        h,a=rates[key]
        after=independent(h,a)
        for diff in range(-14,15):
            if min(2,max(-2,diff))!=key:
                continue
            mass=first[:,I-J==diff].sum(1)
            half=0 if diff>0 else 2 if diff<0 else 1
            delta=I-J+diff
            for j,mask in enumerate((delta>0,delta==0,delta<0)):
                joint[:,half,j]+=mass*after[:,mask].sum(1)
    return joint.reshape(-1,9)

def predict(full,box,train,cal):
    lg=np.array([r[1] for r in full])
    matrix=np.column_stack([form(full,box),profiles(full),workload(full),
        history_features(full,box),*[lg==s for s in sorted(set(lg[train]))]])
    z=StandardScaler().fit(matrix[train]).transform(matrix)
    scores=np.array([r[-1] if r[-1] is not None else [0]*6 for r in full])
    h,a,b,c=scores[:,:4].T
    use=~train
    features=z[use]
    def fit(target,extra=None):
        design=z[train] if extra is None else np.column_stack([z[train],extra])
        return PoissonRegressor(alpha=.38,max_iter=400,tol=1e-6).fit(design,target[train])
    def pair(x,y):
        u,v=[np.clip(fit(t).predict(features),.08,3.7) for t in (x,y)]
        mask=cal[use]
        rho=learn_rho(u[mask],v[mask],x[cal],y[cal])
        return dc(independent(u,v),u,v,rho),float(rho),u,v
    fulltime,rf,home,away=pair(h,a)
    first,rh,fh,fa=pair(b,c)
    # Only training matches supply observed first-half margins.
    cond=[fit(t,state((b-c)[train])) for t in (h-b,a-c)]
    second={}
    for diff in range(-2,3):
        design=np.column_stack([features,state(np.full(len(features),diff))])
        second[diff]=[np.clip(reg.predict(design),.05,3.7) for reg in cond]
    joint=transitions(first,second)
    ft=.5*result(fulltime)+.5*joint.reshape(-1,3,3).sum(1)
    q={'1X2':ft,'HTFT':aligned(joint,ft),
       'BTTS':binary(fulltime[:,(I>0)&(J>0)].sum(1))}
    for line in (1.5,2.5,3.5):
        q['OU '+str(line)]=binary(fulltime[:,I+J>line].sum(1))
    info={}
    for i in np.flatnonzero(use):
        if full[i][4]!='future':
            continue
        j=i-int(train.sum())
        info[full[i][:4]]=dict(goals=[float(home[j]),float(away[j])],
            first=[float(fh[j]),float(fa[j])],half=result(first[j:j+1])[0].tolist(),
            second={str(d):[float(x[j]) for x in pair] for d,pair in second.items()})
    return q,info,dict(full=rf,half=rh)
