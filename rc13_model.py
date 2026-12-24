"""Pre-match transition models. All rolling records are updated in day blocks."""
from collections import defaultdict, deque
from itertools import groupby
import numpy as np
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc5_engine import actual, norm
from rc11_model import aligned
from rc12_model import reference,fit_predictions,route
from rc6_engine import shots

def profiles(rows):
    venue=defaultdict(lambda:deque(maxlen=18))
    allgames=defaultdict(lambda:deque(maxlen=24))
    ratings=defaultdict(float)
    out=[]
    def view(hist):
        a,b,c,d,lead,held,behind,recover,even,won,residual=(
            sum(hist,np.zeros(11)))
        n=len(hist)
        return np.array([(a+3)/(n+5),(b+3)/(n+5),(c+4)/(n+5),(d+4)/(n+5),
                         (held+3)/(lead+4),(recover+1)/(behind+4),
                         (won+1)/(even+3),residual/(n+5)])
    for day,group in groupby(rows,key=lambda r:r[0]):
        batch=list(group)
        pending=[]
        for _,league,h,a,_,score in batch:
            home,away=(league,h),(league,a)
            gap=ratings[home]-ratings[away]+.28
            expectation=expit(gap)
            v,w=view(venue[home,0]),view(venue[away,1])
            x,z=view(allgames[home]),view(allgames[away])
            out.append(np.r_[gap,abs(gap),v,w,x,z,abs(v-w),x[4]*z[5],z[4]*x[5]])
            if score is None:
                continue
            for i,key in enumerate((home,away)):
                f,g=score[i],score[1-i]
                u,t=score[i+2],score[3-i]
                residual=(1 if f>g else .5 if f==g else 0)-(expectation if i==0 else 1-expectation)
                pending.append((key,i,np.array([u,t,f-u,g-t,u>t,u>t and f>g,u<t,
                    u<t and f>=g,u==t,u==t and f>g,residual],float)))
        for key,i,v in pending:
            venue[key,i].append(v)
            allgames[key].append(v)
            ratings[key]+=.115*v[-1]
    return np.array(out)

def league_calibration(p,y,leagues,learn):
    # Partial pooling of league offsets. No fitted offsets for unseen leagues.
    logits=logit(np.clip(p,.001,.999))[:,None]
    fit=LogisticRegression(C=.8).fit(logits[learn],y[learn])
    base=fit.predict_proba(logits)[:,1]
    rates=base.copy()
    shifts={}
    for code in sorted(set(leagues[learn])):
        k=learn & (leagues==code)
        offset=float((y[k]-base[k]).sum()/(k.sum()+200))
        rates[leagues==code]+=offset
        shifts[str(code)]=offset
    return np.clip(rates,.01,.99),shifts

def transition(rows,old,x,lg,learn,y):
    train=np.array([r[4] in ('2223','2324','2425') for r in rows])
    v=profiles(rows)
    z=StandardScaler().fit(v[train]).transform(v)
    labels=actual(np.array([r[5] if r[5] is not None else [-1]*6 for r in rows]))
    first=labels['HTFT']//3
    final=labels['1X2']
    def fit(target,mask=train):
        m=LogisticRegression(C=.006,max_iter=400).fit(z[mask],target[mask])
        return m.predict_proba(z[~train])
    full=fit(final)
    draw=fit(final==1)[:,1]
    xd,shifts=league_calibration(.5*draw+.25*x+.25*old['1X2'][:,1],y['1X2']==1,lg,learn)
    ft=.7*old['1X2']+.3*full
    ft[:,[0,2]]=norm(ft[:,[0,2]])*(1-xd[:,None])
    ft[:,1]=xd
    # Integrate three hypothetical half-time states, never read the actual half at inference.
    half=fit(first)
    conditional=np.stack([fit(final,train & (first==h)) for h in range(3)],axis=1)
    joint=(conditional*half[:,:,None]).reshape(-1,9)
    direct=fit(labels['HTFT'])
    expert=aligned(.5*joint+.5*direct,ft)
    return {'1X2':ft,'HTFT':expert},xd,shifts

def prepare(history,hashes,keys):
    rows,refs=reference(history,hashes,keys)
    ev,days,lg,y,windows,xd,_,_,_=fit_predictions(rows,refs,shots(hashes))
    learn,a,b,t,f=windows
    old,_,_=route(refs,y,(a,b))
    models={name:refs[name] for name in ('RC10','RC11')}
    models['RC12']=old
    models['Geçiş'],draw,shifts=transition(rows,old,xd,lg,learn,y)
    return ev,days,lg,y,windows,models,draw,shifts,xd
