"""Research only. Fit blend weights on early 2526, select on late 2526, report 2627."""
import json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.metrics import average_precision_score, roc_auc_score
KEY=['league','date','home','away','season']; M=['1X2','BTTS','OU1.5','OU2.5','OU3.5','HTFT','CORNER8.5','CORNER9.5','CORNER10.5']; OUT=Path('research/rc4')
def loss(p,y):return -np.log(np.clip(p[np.arange(len(y)),y],1e-15,1))
def read(path,models):
 d=pd.read_csv(path);d=d[d.model.isin(models)].copy();assert not d.duplicated(KEY+['market','model']).any();return d

def coherent(p):
 p={m:v.copy() for m,v in p.items()}
 for ms in [M[2:5],M[6:]]:
  q=np.minimum.accumulate(np.column_stack([p[m][:,1] for m in ms]),axis=1)
  for j,m in enumerate(ms):p[m]=np.column_stack([1-q[:,j],q[:,j]])
 q=np.minimum(p['BTTS'][:,1],p['OU1.5'][:,1]);p['BTTS']=np.column_stack([1-q,q]);h=p['HTFT'].reshape(-1,3,3);den=h.sum(1,keepdims=True);h=np.divide(h,den,out=np.full_like(h,1/3),where=den>0);p['HTFT']=(h*p['1X2'][:,None,:]).reshape(-1,9)
 assert np.allclose(p['HTFT'].reshape(-1,3,3).sum(1),p['1X2']);return p

def main():
 OUT.mkdir(parents=True,exist_ok=True); paths=[Path('research/package2/predictions.csv'),Path('research/rc4_source/predictions.csv')];a=read(paths[0],['Integrated','Refit base']);b=read(paths[1],['Blend','Selected','Reconciled']);a=a[a.model=='Integrated'];b=b[((b.market=='HTFT')&(b.model=='Reconciled'))|((b.market=='1X2')&(b.model=='Selected'))|(~b.market.isin(['HTFT','1X2'])&(b.model=='Blend'))];
 d=a.merge(b,on=KEY+['market'],suffixes=('_a','_b'),validate='one_to_one');assert (d.actual_a==d.actual_b).all(); common=d.groupby(KEY).market.nunique();common=common[common==9].index;d=d.set_index(KEY).loc[common].reset_index();z=d[KEY].drop_duplicates().sort_values(KEY).reset_index(drop=True);idx=pd.MultiIndex.from_frame(z); A={};B={};Y={}
 for m in M:
  t=d[d.market==m].set_index(KEY).loc[idx];A[m]=np.array(t.probabilities_a.map(json.loads).tolist());B[m]=np.array(t.probabilities_b.map(json.loads).tolist());Y[m]=t.actual_a.to_numpy(int)
  for p in (A[m],B[m]):assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1)
 v=z.season.eq(2526).to_numpy();test=z.season.eq(2627).to_numpy();days=sorted(z.loc[v,'date'].unique());cut=days[len(days)//2];fit=v&(z.date<cut).to_numpy();tune=v&~fit;assert fit.any() and tune.any() and test.any();league=z.league.to_numpy();weights={};local={}
 for m in M:
  def opt(mask):return float(minimize_scalar(lambda w:loss((w*B[m]+(1-w)*A[m])[mask],Y[m][mask]).mean(),bounds=(0,1),method='bounded').x)
  weights[m]=opt(fit);local[m]={}
  for l in sorted(set(league)):
   mask=fit&(league==l);n=mask.sum();local[m][l]=(n*opt(mask)+200*weights[m])/(n+200) if n>=100 else weights[m]
 def mix(w):return coherent({m:A[m]*(1-w[m])+B[m]*w[m] for m in M})
 models={'Package2':A,'RC3':B,'RC3 coherent':coherent(B),'Equal':mix({m:.5 for m in M}),'Global':mix(weights),'League':mix({m:np.array([local[m][l] for l in league])[:,None] for m in M})};eligible=['Package2','RC3 coherent','Equal','Global','League'];scores={k:float(np.mean([loss(models[k][m][tune],Y[m][tune]).mean() for m in M])) for k in eligible};winner=min(scores,key=scores.get);models['Locked']=models[winner];rows=[];rare=[];paired=[];frames=[];rng=np.random.default_rng(42);weeks=pd.to_datetime(z.date).dt.to_period('W').astype(str).to_numpy()
 for name,ps in models.items():
  for m,p in ps.items():
   y=Y[m];ll=loss(p,y);correct=p.argmax(1)==y;conf=p.max(1);br=((p-np.eye(p.shape[1])[y])**2).sum(1)/(2 if p.shape[1]==2 else 1)
   for period,mask in [('fit',fit),('tune',tune),('test',test)]:
    for l in ['ALL']+sorted(set(league)):
     q=mask if l=='ALL' else mask&(league==l)
     if q.any():rows.append(dict(model=name,market=m,period=period,league=l,n=int(q.sum()),accuracy=correct[q].mean(),log_loss=ll[q].mean(),brier=br[q].mean()))
   f=z.loc[test].copy();f['model']=name;f['market']=m;f['actual']=y[test];f['probabilities']=[json.dumps(x.tolist()) for x in p[test]];frames.append(f)
   for threshold in [.7,.8,.85,.9]:
    q=test&(conf>=threshold);n=int(q.sum());hits=int(correct[q].sum());lo=hi=None
    if n:
     # Descriptive week-block interval, not independent Bernoulli interval.
     u=np.unique(weeks[test]);ns=np.array([(q&(weeks==w)).sum() for w in u]);hs=np.array([(q&correct&(weeks==w)).sum() for w in u]);draw=rng.integers(len(u),size=(10000,len(u)));den=ns[draw].sum(1);valid=den>0;lo,hi=np.quantile(hs[draw].sum(1)[valid]/den[valid],[.025,.975])
    rare.append(dict(model=name,market=m,outcome='top',threshold=threshold,n=n,hits=hits,lo=lo,hi=hi))
   for c in ([1] if m=='1X2' else [1,2,6,7] if m=='HTFT' else []):
    pp=p[test,c];yy=y[test]==c;top=np.argsort(-pp,kind='stable')[:len(pp)//10];rare.append(dict(model=name,market=m,outcome=c,threshold='top10%',n=len(top),hits=int(yy[top].sum()),prevalence=yy.mean(),auc=roc_auc_score(yy,pp),ap=average_precision_score(yy,pp)))
   if name=='Locked':
    for ref in ['Package2','RC3']:
     delta=(loss(models[ref][m],y)-ll)[test];u=np.unique(weeks[test]);w=weeks[test];s=np.array([delta[w==k].sum() for k in u]);n=np.array([(w==k).sum() for k in u]);mean=delta.mean();lo=hi=pv=None
     if len(u)>=8 and len(delta)>=100:
      draw=rng.integers(len(u),size=(10000,len(u)));boot=s[draw].sum(1)/n[draw].sum(1);lo,hi=np.quantile(boot,[.025,.975]);pv=1. if np.max(np.abs(delta))<1e-12 else (1+np.sum(np.abs(boot-mean)>=abs(mean)))/10001
     paired.append(dict(market=m,reference=ref,n=len(delta),weeks=len(u),gain=mean,lo=lo,hi=hi,p=pv))
 c=pd.DataFrame(paired);ix=c.p.dropna().sort_values().index;c.loc[ix,'holm']=np.minimum(1,np.maximum.accumulate(c.loc[ix,'p'].to_numpy()*np.arange(len(ix),0,-1)))
 for name,table in [('summary',pd.DataFrame(rows)),('rare',pd.DataFrame(rare)),('paired',c),('predictions',pd.concat(frames))]:table.to_csv(OUT/(name+'.csv'),index=False)
 (OUT/'protocol.json').write_text(json.dumps(dict(winner=winner,weights=weights,league_weights=local,tune_scores=scores,cut=cut,fit=int(fit.sum()),tune=int(tune.sum()),test=int(test.sum()),input_rows=[len(a),len(b)],common_rows=len(d),hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},warning='2526 upstream selection uses full season; tune not independent; 2627 previously inspected; no promotion'),indent=2));print('RC4 complete',winner,scores,flush=True)
if __name__=='__main__':main()
