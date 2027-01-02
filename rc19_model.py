"""Prematch strength, transition and draw estimates. No same-day state updates."""
from collections import defaultdict
from itertools import groupby
from datetime import date
import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc5_engine import norm,actual
from rc6_engine import shots
from rc15_model import windows
from rc17_model import align,MARKETS

# Goals, shots, score residuals, draw subtypes and second-half response.
PRIOR=np.array([1.35,1.35,4.3,4.3,0.,.26,.44,.09,.12,.72,.72,.0,.0])

class Team:
    def __init__(self):
        self.last=None
        self.rating=0.
        self.total=np.zeros(len(PRIOR))
        self.weight=0.
        self.bias=np.zeros(2)
    def before(self,day):
        gap=(day-self.last).days if self.last else 0
        decay=2.**(-gap/100.)
        n=decay*self.weight
        v=(decay*self.total+5*PRIOR)/(n+5)
        return self.rating*2.**(-gap/290.),self.bias*decay,v,n
    def update(self,day,delta,resid,features):
        rating,bias,_,w=self.before(day)
        gap=(day-self.last).days if self.last else 0
        self.total=.91*2.**(-gap/100.)*self.total+features
        self.weight=.91*w+1
        self.rating=rating+.18*delta
        self.bias=np.clip(.95*bias+.085*resid,-.82,.82)
        self.last=day

def dynamic(rows,box):
    teams=defaultdict(Team)
    league=defaultdict(lambda:np.array([1.52,1.21,.26,.43])*70)
    mass=defaultdict(lambda:70.)
    x=[]
    info={}
    for stamp,block in groupby(rows,key=lambda r:r[0]):
        day=date.fromisoformat(stamp)
        todo=[]
        for row in sorted(block,key=lambda r:r[:4]):
            _,l,h,a,season,y=row
            home,away=teams[l,h],teams[l,a]
            rh,bh,v,nh=home.before(day)
            ra,ba,w,na=away.before(day)
            base=league[l]/mass[l]
            gap=rh-ra+.26
            expect=expit(gap)
            mu=base[:2]*np.exp(np.clip([bh[0]+ba[1],ba[0]+bh[1]],-.9,.9))
            x.append(np.r_[rh,ra,gap,abs(gap),np.exp(-gap**2),bh,ba,base,mu,mu.sum(),
                           abs(mu[0]-mu[1]),v,w,v-w,abs(v-w),v[5]*w[5],v[6]*w[6],
                           (v[5]+w[5])*np.exp(-gap**2),v[4]-w[4],nh,na])
            if y is None:
                info[row[:4]]=dict(draw=[float(v[5]),float(w[5])],attack=[float(bh[0]),float(ba[0])],
                    conceded=[float(bh[1]),float(ba[1])],form=[float(v[4]),float(w[4])],
                    goals=mu.tolist(),history=[float(nh),float(na)])
                continue
            f,g,b,c=y[:4]
            if min(f-b,g-c,b,c)<0:
                raise ValueError('Invalid half score')
            st=box.get(row[:4],(0,0,4.3,4.3))[2:4]
            residual=np.clip((np.array([f,g])-mu)/np.sqrt(mu),-2.5,2.5)
            result=float(f>g)+.5*float(f==g)-expect
            pair=[]
            for i,team in enumerate((home,away)):
                p,q,u,t=y[i],y[1-i],y[2+i],y[3-i]
                diff=result*(1-2*i)
                z=np.array([p,q,st[i],st[1-i],diff,p==q,u==t,p==q==0,p==q==1,p-u,q-t,
                            (p-u)-(q-t) if u==t else 0,float(p>=q and u<t)])
                pair.append((team,diff,residual[::1-2*i],z))
            todo.append((l,pair,np.array([f,g,f==g,b==c],float)))
        for l,pair,stats in todo:
            for team,delta,resid,z in pair:
                team.update(day,delta,resid,z)
            mass[l]=.996*mass[l]+1.
            league[l]=.996*league[l]+stats
    return np.array(x),info

def distribution(joint):
    grid=joint.reshape(-1,3,3)
    return {'1X2':grid.sum(1),'HT':grid.sum(2),'HTFT':joint}

def predict(history,files,keys):
    rows=sorted(history+[(*k,'future',None) for k in keys],key=lambda r:r[:4])
    if len(set(r[:4] for r in rows))!=len(rows):
        raise ValueError('Duplicate fixture')
    train,cal,valid,test,future=windows(rows)
    if not np.all(train|cal|valid|test|future):
        raise ValueError('Unknown season')
    matrix,info=dynamic(rows,shots(files))
    league=np.array([r[1] for r in rows])
    x=np.column_stack([matrix,*[league==c for c in sorted(set(league[train]))]])
    z=StandardScaler().fit(x[train]).transform(x)
    y=actual(np.array([r[-1] or (-1,)*6 for r in rows]))
    ft=y['1X2']
    ht=y['HTFT']//3
    def fit(target,mask):
        reg=LogisticRegression(C=.002,max_iter=400,tol=1e-6)
        return reg.fit(z[mask],target[mask]).predict_proba(z[~train])
    draw=fit(ft==1,train)[:,1]
    win=fit(ft,train&(ft!=1))[:,0]
    direct=np.column_stack([(1-draw)*win,draw,(1-draw)*(1-win)])
    half=fit(ht,train)
    # The observed half is used only for training. Integrate every possible half at prediction.
    cond=np.stack([fit(ft,train&(ht==j)) for j in range(3)],axis=1)
    joint=half[:,:,None]*cond
    ftmix=.55*direct+.45*joint.sum(1)
    grid=align(joint.reshape(-1,9),half,ftmix)
    return [r[:4] for r,t in zip(rows,train) if not t],grid,info

def monthly(keys,grid,truth,future,strength=180.):
    """League residual calibration frozen before each month. Skip unplayed rows."""
    months=np.array([key[0][:7] for key in keys])
    codes=np.array([key[1] for key in keys])
    if (months[1:]<months[:-1]).any():
        raise ValueError('Unsorted periods')
    if np.any((truth[~future]<0)|(truth[~future]>8)):
        raise ValueError('Unknown result')
    result=grid.copy()
    support={}
    for month in sorted(set(months)):
        for code in sorted(set(codes[months==month])):
            use=(months==month)&(codes==code)
            history=(months<month)&(codes==code)&~future
            n=int(history.sum())
            support[code]=n
            if not n:
                continue
            expected=grid[history].sum(0)
            observed=np.bincount(truth[history],minlength=9)
            prior=strength*expected/n
            factor=np.clip((observed+prior)/np.maximum(expected+prior,1e-9),.75,1.25)
            result[use]=norm(grid[use]*factor)
    return result,support
