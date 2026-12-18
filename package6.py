"""Chronological exploratory market residual comparison; no production writes."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.special import softmax
from scipy.optimize import minimize
from package5 import sources, odds, KEY, loss
OUT=Path('research/package6')
def residual(q,p,y,fit,league,local=False):
    x=np.log(np.clip(p,1e-8,1))-np.log(np.clip(q,1e-8,1)); x-=x.mean(1,keepdims=True)
    def train(mask,prior):
        def objective(w):
            a=softmax(np.log(q[mask])+x[mask]*w[0]+w[1:],axis=1)
            return loss(a,y[mask]).mean()+.02*np.sum((w-prior)**2)
        r=minimize(objective,prior,method='L-BFGS-B',bounds=[(-2,2)]+[(-1,1)]*q.shape[1]); assert r.success,r.message
        return r.x
    w=train(fit,np.zeros(q.shape[1]+1)); result=softmax(np.log(q)+x*w[0]+w[1:],axis=1)
    if local:
        for l in sorted(set(league)):
            z=league==l
            if (z&fit).sum()<100:continue
            v=train(z&fit,w); n=(z&fit).sum();v=(n*v+200*w)/(n+200);result[z]=softmax(np.log(q[z])+x[z]*v[0]+v[1:],axis=1)
    return result

def main():
    OUT.mkdir(parents=True,exist_ok=True);k,p,ys=sources();k=k.merge(odds(),on=KEY,how='left',validate='one_to_one'); rows=[];pred=[];policy={}
    for m,cols in [('1X2',['o1','ox','o2']),('OU2.5',['ou0','ou1'])]:
        ok=k[cols].notna().all(1).to_numpy(); d=k.loc[ok].reset_index(drop=True);q=k.loc[ok,cols].to_numpy();a=p[m][ok];y=ys[m][ok];v=d.season.eq(2526).to_numpy();test=d.season.eq(2627).to_numpy();days=sorted(d.loc[v,'date'].unique());cut=days[len(days)//2];fit=v&(d.date<cut).to_numpy();tune=v&~fit;assert fit.sum()>=100 and tune.sum()>=100 and test.sum()>=100
        models={'Market':q,'RC4':a,'Equal':(q+a)/2,'Residual global':residual(q,a,y,fit,d.league.to_numpy()),'Residual league':residual(q,a,y,fit,d.league.to_numpy(),True)}
        scores={n:float(loss(b[tune],y[tune]).mean()) for n,b in models.items()};winner=min(scores,key=scores.get);models['Locked']=models[winner];policy[m]={'cut':cut,'winner':winner,'scores':scores}
        for n,b in models.items():
            assert np.isfinite(b).all() and (b>=0).all() and np.allclose(b.sum(1),1)
            for period,z in [('tune',tune),('test',test)]:
                t=y[z];c=b[z];hit=c.argmax(1)==t;conf=c.max(1);bins=np.minimum((conf*10).astype(int),9);ece=sum(j.sum()*abs(hit[j].mean()-conf[j].mean()) for i in range(10) if (j:=bins==i).any())/len(t);rows.append(dict(market=m,model=n,period=period,n=len(t),accuracy=hit.mean(),log_loss=loss(c,t).mean(),brier=((c-np.eye(c.shape[1])[t])**2).sum(1).mean()/(2 if c.shape[1]==2 else 1),ece=ece))
            g=d.loc[test,KEY].copy();g['market']=m;g['model']=n;g['actual']=y[test];g['probabilities']=[json.dumps(x.tolist()) for x in b[test]];pred.append(g)
    pd.DataFrame(rows).to_csv(OUT/'summary.csv',index=False);pd.concat(pred).to_csv(OUT/'predictions.csv',index=False);(OUT/'protocol.json').write_text(json.dumps({'policy':policy,'warning':'Exploratory reused seasons; odds capture time unknown; upstream selection reused validation; no live promotion'},indent=2))
if __name__=='__main__':main()
