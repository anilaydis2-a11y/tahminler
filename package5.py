"""Historical market research. No production changes or live odds claims."""
import json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.metrics import roc_auc_score, average_precision_score
from catboost import CatBoostClassifier
import feature_engineering as fe
from rc4 import M, KEY, coherent, loss
OUT=Path('research/package5'); CODES=set('T1 D1 D2 I1 I2 E0 E1 E2 SP1 SP2 F1 F2 P1 N1'.split())
LABELS={'1X2':['1','X','2'],'HTFT':[a+'/'+b for a in '1X2' for b in '1X2']}
def odds():
 rows=[]
 for p in sorted(Path('data').glob('*.csv')):
  l,s=p.stem.split('_') if p.stem.count('_')==1 else ('','')
  if l not in CODES or s not in ['2324','2425','2526','2627']:continue
  d=pd.read_csv(p,encoding='utf-8-sig',encoding_errors='replace',low_memory=False);d['league']=l;d['season']=int(s);d['date']=pd.to_datetime(d.Date,format='%d/%m/%Y',errors='coerce').dt.strftime('%Y-%m-%d');d['home']=d.HomeTeam.str.strip();d['away']=d.AwayTeam.str.strip()
  for cols,names in [(['AvgH','AvgD','AvgA'],['o1','ox','o2']),(['Avg<2.5','Avg>2.5'],['ou0','ou1'])]:
   x=d.reindex(columns=cols).apply(pd.to_numeric,errors='coerce').to_numpy(float);ok=np.isfinite(x).all(1)&(x>1).all(1);q=np.full_like(x,np.nan);q[ok]=1/x[ok];q[ok]/=q[ok].sum(1,keepdims=True);d[names]=q
  rows.append(d[KEY+['o1','ox','o2','ou0','ou1']])
 d=pd.concat(rows).dropna(subset=KEY).drop_duplicates();return d[~d.duplicated(KEY,keep=False)]
def sources():
 a=pd.read_csv('research/package2/predictions.csv');a=a[a.model=='Integrated'];b=pd.read_csv('research/rc4_source/predictions.csv');b=b[((b.market=='HTFT')&(b.model=='Reconciled'))|((b.market=='1X2')&(b.model=='Selected'))|(~b.market.isin(['HTFT','1X2'])&(b.model=='Blend'))];d=a.merge(b,on=KEY+['market'],suffixes=('_a','_b'),validate='one_to_one');assert (d.actual_a==d.actual_b).all();z=d.groupby(KEY).market.nunique();z=z[z==9].index;d=d.set_index(KEY).loc[z].reset_index();k=d[KEY].drop_duplicates().sort_values(KEY);ix=pd.MultiIndex.from_frame(k);p={};ys={}
 for m in M:
  t=d[d.market==m].set_index(KEY).loc[ix];p[m]=.5*(np.array(t.probabilities_a.map(json.loads).tolist())+np.array(t.probabilities_b.map(json.loads).tolist()));ys[m]=t.actual_a.to_numpy(int)
 p=coherent(p);return k.reset_index(drop=True),p,ys

def main():
 OUT.mkdir(parents=True,exist_ok=True);o=odds();oc=['o1','ox','o2','ou0','ou1'];o.groupby(['league','season'])[oc].count().to_csv(OUT/'coverage.csv');k,p,ys=sources();k=k.merge(o,on=KEY,how='left',validate='one_to_one');records,_=fe.load();f=pd.DataFrame(fe.build(records));f.season=f.season.astype(int);f=f.merge(o,on=KEY,how='inner',validate='one_to_one');cols=[c for c in f if c.startswith('f_')];train=f.season.isin([2324,2425]);v=k.season.eq(2526).to_numpy();test=k.season.eq(2627).to_numpy();days=sorted(k.loc[v,'date'].unique());cut=days[len(days)//2];fit=v&(k.date<cut).to_numpy();tune=v&~fit;rows=[];pred=[];rare=[];paired=[];policy={};rng=np.random.default_rng(42);weeks=pd.to_datetime(k.date).dt.to_period('W').astype(str).to_numpy();league=k.league.to_numpy()
 for m in M[:6]:
  y=ys[m]; direct={'1X2':oc[:3],'OU2.5':oc[3:]}.get(m);needed=direct or oc;ok=k[needed].notna().all(axis=1).to_numpy();models={'RC4':p[m]};
  if direct:
   q=k[direct].to_numpy();models['Market']=q;models['Equal']=(p[m]+q)/2
   def opt(mask):return float(minimize_scalar(lambda w:loss((1-w)*p[m][mask]+w*q[mask],y[mask]).mean(),bounds=(0,1),method='bounded').x)
   w=opt(fit&ok);local={l:(lambda n,mask:(n*opt(mask)+200*w)/(n+200) if n>=100 else w)(int((fit&ok&(league==l)).sum()),fit&ok&(league==l)) for l in sorted(set(league))};ww=np.array([local[l] for l in league])[:,None];models['Global']=(1-w)*p[m]+w*q;models['League']=(1-ww)*p[m]+ww*q;policy[m]={'weight':w,'league':local}
  target=f['y_'+m]; labels=LABELS.get(m,[0,1]); yy=target.map({x:i for i,x in enumerate(labels)}); tr=train&yy.notna()&f[needed].notna().all(axis=1);xx=k[KEY].merge(f[KEY+cols+oc],on=KEY,how='left',validate='one_to_one');assert xx[cols].notna().any(axis=1).all()
  for name,features in [('Feature CatBoost',cols),('Market CatBoost',cols+needed)]:
   model=CatBoostClassifier(iterations=250,depth=5,learning_rate=.05,random_seed=42,thread_count=2,verbose=False,allow_writing_files=False);model.fit(f.loc[tr,features].astype('float32'),yy[tr].astype(int));assert list(model.classes_)==list(range(len(labels)));models[name]=model.predict_proba(xx[features].astype('float32'))
  scores={n:float(loss(a[tune&ok],y[tune&ok]).mean()) for n,a in models.items()};winner=min(scores,key=scores.get);policy.setdefault(m,{}).update(winner=winner,tune_scores=scores);models['Locked']=models[winner]
  for n,a in models.items():
   for period,mask in [('tune',tune&ok),('test',test&ok)]:
    for l in ['ALL']+sorted(set(league)):
     z=mask if l=='ALL' else mask&(league==l)
     if not z.any():continue
     b=a[z];t=y[z];c=b.max(1);hit=b.argmax(1)==t;ece=sum(np.sum(j)*abs(hit[j].mean()-c[j].mean()) for i in range(10) if (j:=(np.minimum((c*10).astype(int),9)==i)).any())/len(t);rows.append(dict(market=m,model=n,period=period,league=l,n=len(t),accuracy=hit.mean(),log_loss=loss(b,t).mean(),brier=((b-np.eye(b.shape[1])[t])**2).sum(1).mean()/(2 if b.shape[1]==2 else 1),ece=ece))
   z=test&ok;b=a[z];t=y[z];c=b.max(1);hit=b.argmax(1)==t;g=k.loc[z,KEY].copy();g['market']=m;g['model']=n;g['actual']=t;g['probabilities']=[json.dumps(x.tolist()) for x in b];pred.append(g)
   for th in [.7,.8,.85,.9]:
    j=c>=th;rare.append(dict(market=m,model=n,outcome='top',threshold=th,n=int(j.sum()),hits=int(hit[j].sum()),mean_probability=float(c[j].mean()) if j.any() else None))
   for cl in ([1] if m=='1X2' else [1,2,6,7] if m=='HTFT' else []):
    t0=t==cl;top=np.argsort(-b[:,cl])[:max(1,len(t)//10)];rare.append(dict(market=m,model=n,outcome=cl,threshold='top10%',n=len(top),hits=int(t0[top].sum()),auc=roc_auc_score(t0,b[:,cl]) if len(set(t0))==2 else None,ap=average_precision_score(t0,b[:,cl])))
   if n=='Locked':
    for ref in ['RC4','Market','Feature CatBoost']:
     if ref not in models:continue
     delta=loss(models[ref][z],t)-loss(b,t);u=np.unique(weeks[z]);s=np.array([delta[weeks[z]==w].sum() for w in u]);nn=np.array([(weeks[z]==w).sum() for w in u]);mean=delta.mean();lo=hi=pv=None
     if len(u)>=8 and len(t)>=100:
      draw=rng.integers(len(u),size=(10000,len(u)));boot=s[draw].sum(1)/nn[draw].sum(1);lo,hi=np.quantile(boot,[.025,.975]);pv=1. if np.max(np.abs(delta))<1e-12 else (1+np.sum(abs(boot-mean)>=abs(mean)))/10001
     paired.append(dict(market=m,reference=ref,n=len(t),weeks=len(u),gain=mean,lo=lo,hi=hi,p=pv))
 for m in M[6:]:
  z=test;b=p[m][z];t=ys[m][z];g=k.loc[z,KEY].copy();g['market']=m;g['model']='RC4 unchanged';g['actual']=t;g['probabilities']=[json.dumps(x.tolist()) for x in b];pred.append(g)
 d=pd.DataFrame(paired);ix=d.p.dropna().sort_values().index;d.loc[ix,'holm']=np.minimum(1,np.maximum.accumulate(d.loc[ix,'p'].to_numpy()*np.arange(len(ix),0,-1)))
 for name,table in [('summary',pd.DataFrame(rows)),('predictions',pd.concat(pred)),('rare',pd.DataFrame(rare)),('paired',d)]:table.to_csv(OUT/(name+'.csv'),index=False)
 (OUT/'protocol.json').write_text(json.dumps(dict(policy=policy,cut=cut,odds='Avg non-closing columns; exact capture time unknown',warning='Historical exploratory only; upstream selection reused 2526; no live odds, no promotion, no cross-market coherence for independent candidates',hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path('data').glob('*.csv'))}),indent=2));print('Package5 complete',flush=True)
if __name__=='__main__':main()
