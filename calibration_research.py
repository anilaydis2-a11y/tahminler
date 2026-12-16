"""Research only: calibrate fixed base predictions, never fit on 2627."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
KEY=['league','date','home','away','season']
GROUPS={'goals':['1X2','BTTS','OU1.5','OU2.5','OU3.5'],'htft':['HTFT'],'corners':['CORNER8.5','CORNER9.5','CORNER10.5']}
BASE={'goals':'BTTS 0.2','htft':'CatBoost','corners':'CatBoost'}
REF={'goals':'Locked score','htft':'Locked','corners':'Locked'}
def loss(y,p): return -np.log(np.clip(p[np.arange(len(y)),y],1e-15,1))
def metrics(y,p):
 c=p.max(1); hit=p.argmax(1)==y; bins=np.minimum((c*10).astype(int),9)
 return dict(n=len(y),accuracy=hit.mean(),log_loss=loss(y,p).mean(),brier=((p-np.eye(p.shape[1])[y])**2).sum(1).mean()/(2 if p.shape[1]==2 else 1),ece=sum((bins==i).mean()*abs(hit[bins==i].mean()-c[bins==i].mean()) for i in range(10) if (bins==i).any()))
def calibrate(p,y,fit,method):
 z=np.log(np.clip(p,1e-8,1)); k=p.shape[1]
 if method=='Raw': return p.copy()
 if method=='Temperature':
  t=minimize_scalar(lambda t:loss(y[fit],softmax(z[fit]/t,axis=1)).mean(),bounds=(.3,3),method='bounded').x
  return softmax(z/t,axis=1)
 if method=='Isotonic':
  q=np.column_stack([IsotonicRegression(out_of_bounds='clip').fit(p[fit,j],(y[fit]==j).astype(int)).predict(p[:,j]) for j in range(k)])
  q=np.maximum(q,1e-8); return q/q.sum(1,keepdims=True)
 if method=='Platt': x=(z[:,1]-z[:,0])[:,None]
 elif method=='Beta': x=z
 else: x=z
 model=LogisticRegression(C=.1,max_iter=1000).fit(x[fit],y[fit]); assert list(model.classes_)==list(range(k)); return model.predict_proba(x)
def main():
 out=Path('research/calibration');out.mkdir(parents=True,exist_ok=True)
 data={s:pd.read_csv(f'research/{s}/predictions.csv',dtype={'season':str}) for s in ['goals','htft','corners','ml']}
 summary=[]; preds=[]; selection={}; reliability=[]; paired=[]; final={}
 for group,markets in GROUPS.items():
  blocks={}; refs={}; keys=None
  for m in markets:
   d=data['ml' if group=='corners' else group]; g=d[(d.market==m)&(d.model==BASE[group])].set_index(KEY).sort_index(); r=data[group]; r=r[(r.market==m)&(r.model==REF[group])].set_index(KEY).sort_index()
   assert len(g) and len(r) and g.index.is_unique and r.index.is_unique
   blocks[m]=g;refs[m]=r; keys=g.index.intersection(r.index) if keys is None else keys.intersection(g.index).intersection(r.index)
  meta=keys.to_frame(index=False); dates=meta.date.to_numpy(); va=meta.season.eq('2526').to_numpy();te=meta.season.eq('2627').to_numpy();days=np.unique(dates[va]);cut=days[len(days)//2];fit=va&(dates<cut);tune=va&~fit;assert fit.any() and tune.any() and te.any() and dates[va].max()<dates[te].min()
  ys={}; raw={}; ref={}; methods={}
  for m in markets:
   g=blocks[m].loc[keys];r=refs[m].loc[keys];y=g.actual.to_numpy(int);assert np.array_equal(y,r.actual.to_numpy(int));ys[m]=y
   for target,frame in [(raw,g),(ref,r)]:
    p=np.array(frame.probabilities.map(json.loads).tolist());assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1,atol=1e-6);target[m]=p/p.sum(1,keepdims=True)
   for name in ['Raw','Temperature','Isotonic','Logistic','League temperature']:
    if name=='League temperature':
     q=calibrate(raw[m],y,fit,'Temperature');
     for l in meta.league.unique():
      ix=meta.league.eq(l).to_numpy();f=fit&ix
      if f.sum()>=100:
       local=calibrate(raw[m],y,f,'Temperature');w=f.sum()/(f.sum()+200);q[ix]=w*local[ix]+(1-w)*q[ix]
    else:q=calibrate(raw[m],y,fit,name)
    methods.setdefault(name,{})[m]=q
   if raw[m].shape[1]==2:
    for name in ['Platt','Beta']:methods.setdefault(name,{})[m]=calibrate(raw[m],y,fit,name)
  # Mixed families use logistic for multiclass and Platt/Beta for binary.
  for name in ['Platt','Beta']:
   if name in methods:
    for m in markets:methods[name].setdefault(m,methods['Logistic'][m].copy())
  def project(ps):
   if group!='htft':
    ts=markets[-3:];q=np.minimum.accumulate(np.column_stack([ps[m][:,1] for m in ts]),axis=1)
    for j,m in enumerate(ts):ps[m]=np.column_stack([1-q[:,j],q[:,j]])
    if group=='goals':
     b=np.minimum(ps['BTTS'][:,1],ps['OU1.5'][:,1]);ps['BTTS']=np.column_stack([1-b,b])
   return ps
  methods={n:project(p) for n,p in methods.items()};scores={n:float(np.mean([loss(ys[m][tune],p[m][tune]).mean() for m in markets])) for n,p in methods.items()};winner=min(scores,key=scores.get);methods['Selected']={m:p.copy() for m,p in methods[winner].items()};methods['Previous locked']=ref;selection[group]=dict(base=BASE[group],cut=cut,fit=int(fit.sum()),tune=int(tune.sum()),test=int(te.sum()),winner=winner,scores=scores);final[group]=(meta,ys,methods,te)
 fm,_,fp,_=final['goals'];hm,_,hp,_=final['htft'];loc=pd.MultiIndex.from_frame(fm[KEY]).get_indexer(pd.MultiIndex.from_frame(hm[KEY]));ok=loc>=0;q=hp['Selected']['HTFT'].copy();a=np.maximum(q[ok].reshape(-1,3,3),1e-12);q[ok]=(a/a.sum(1,keepdims=True)*fp['Selected']['1X2'][loc[ok],None,:]).reshape(-1,9);hp['Selected M1']={'HTFT':q}
 for group,(meta,ys,methods,te) in final.items():
  for name,ps in methods.items():
   for m,p in ps.items():
    assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1);y=ys[m]
    for league in ['ALL']+sorted(meta.league.unique()):
     ix=te if league=='ALL' else te&meta.league.eq(league).to_numpy()
     if ix.any():summary.append(dict(market=m,model=name,league=league,**metrics(y[ix],p[ix])))
    f=meta.loc[te].copy();f['market']=m;f['model']=name;f['actual']=y[te];f['probabilities']=[json.dumps(v.tolist()) for v in p[te]];preds.append(f)
    c=p[te].max(1);h=p[te].argmax(1)==y[te];b=np.minimum((c*10).astype(int),9)
    for i in range(10):
     ix=b==i
     if ix.any():reliability.append(dict(market=m,model=name,bin=i,n=ix.sum(),confidence=c[ix].mean(),observed=h[ix].mean()))
    if name in ['Selected','Selected M1']:
     r=methods['Previous locked'][m];paired.append(dict(market=m,model=name,n=te.sum(),reference_ll=loss(y[te],r[te]).mean(),candidate_ll=loss(y[te],p[te]).mean()))
 for name,rows in [('summary',summary),('paired',paired),('reliability',reliability)]:pd.DataFrame(rows).to_csv(out/f'{name}.csv',index=False)
 pd.concat(preds).to_csv(out/'predictions.csv',index=False);(out/'selection.json').write_text(json.dumps(dict(test='exploratory',groups=selection),indent=2));print('Calibration complete',len(summary),'summary rows',selection)
if __name__=='__main__':main()
