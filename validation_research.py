import argparse,json,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
K=['league','date','home','away','market']
S={'ml':'v391','goals':'v392','htft':'v393','corners':'v394a','stacking':'v395','calibration':'v396','selective':'v397'}
M={'ml':['CatBoost','LightGBM','XGBoost','Training frequency'],'goals':['Poisson regression','BTTS 0.2','Locked score'],'htft':['Mixture M1','CatBoost','Conditional Transition'],'corners':['Coherent mixture','CatBoost count','Corner Poisson'],'stacking':['Selected','Selected M1'],'calibration':['Selected','Selected M1'],'legacy':['Reference','Dynamic','Base: Hybrid','Base: Dixon-Coles']}
def read(s,a):
 if a:
  with zipfile.ZipFile(Path(a)/(S[s]+'-research.zip')) as z:return pd.read_csv(z.open('predictions.csv'))
 return pd.read_csv(Path('research')/s/'predictions.csv')
def metric(p,y):
 h=p.argmax(1)==y;c=p.max(1);l=-np.log(np.maximum(p[np.arange(len(y)),y],1e-15));b=((p-np.eye(p.shape[1])[y])**2).sum(1)/(2 if p.shape[1]==2 else 1);i=np.minimum((c*10).astype(int),9);e=sum(abs((h[i==j]-c[i==j]).sum()) for j in range(10))/len(y);return h,l,b,e
def boot(d,dates):
 g=pd.DataFrame({'w':pd.to_datetime(dates).dt.to_period('W-SUN').astype(str).to_numpy(),'d':d}).groupby('w').d.agg(['sum','count']).to_numpy();n=len(g)
 if len(d)<100 or n<8:return n,np.nan,np.nan,np.nan
 v=g[np.random.default_rng(398).integers(n,size=(10000,n))].sum(1);b=v[:,0]/v[:,1];return n,*np.quantile(b,[.025,.975]),(1+sum(abs(b-d.mean())>=abs(d.mean())))/10001
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--archives');ap.add_argument('--legacy',default='docs/dynamic-ensemble-matches.csv');ap.add_argument('--out',default='research/validation');a=ap.parse_args();o=Path(a.out);o.mkdir(parents=True,exist_ok=True);fs=[]
 for s,names in M.items():
  if s=='legacy' and not Path(a.legacy).exists():continue
  f=pd.read_csv(a.legacy) if s=='legacy' else read(s,a.archives);f=f[(f.season.astype(str)=='2627')&f.model.isin(names)].copy();f.model=s+': '+f.model
  if f.duplicated(K+['model']).any():raise ValueError('duplicate '+s)
  fs.append(f[K+['model','actual','probabilities']])
 f=pd.concat(fs);pairs=[];common=[];risk=[];coverage=[]
 for m,g in f.groupby('market'):
  models={n:x.drop(columns='model') for n,x in g.groupby('model')};r=models['ml: CatBoost'];keys=set(map(tuple,r[K].to_numpy()))
  for x in models.values():keys &= set(map(tuple,x[K].to_numpy()))
  ck=pd.DataFrame(sorted(keys),columns=K)
  for name,x in models.items():
   coverage.append([m,name,len(x),len(ck)]);z=x.merge(r,on=K,suffixes=('','_ref'),validate='one_to_one');y=z.actual.to_numpy(int);p=np.array(z.probabilities.map(json.loads).tolist());q=np.array(z.probabilities_ref.map(json.loads).tolist());k=9 if m=='HTFT' else 3 if m=='1X2' else 2
   if not np.array_equal(y,z.actual_ref) or p.shape!=(len(y),k) or not np.isfinite(p).all() or (p<0).any() or not np.allclose(p.sum(1),1,atol=1e-7) or (y<0).any() or (y>=k).any():raise ValueError('invalid '+name)
   h,l,b,e=metric(p,y);hr,lr,br,er=metric(q,y)
   for league,ix in [('ALL',np.arange(len(z)))]+list(z.groupby('league').indices.items()):
    d=lr[ix]-l[ix];w,lo,hi,pv=boot(d,z.date.iloc[ix]) if name!='ml: CatBoost' else (0,np.nan,np.nan,np.nan);pairs.append([m,name,league,len(ix),w,h[ix].mean(),hr[ix].mean(),l[ix].mean(),lr[ix].mean(),b[ix].mean(),br[ix].mean(),d.mean(),lo,hi,pv])
   for t in [.5,.6,.7,.8,.85,.9,.95]:
    mask=p.max(1)>=t;risk.append([m,name,t,mask.sum(),mask.mean(),h[mask].mean() if mask.any() else np.nan])
   z=ck.merge(x,on=K);p=np.array(z.probabilities.map(json.loads).tolist());y=z.actual.to_numpy(int)
   if len(z):
    h,l,b,e=metric(p,y);common.append([m,name,len(z),h.mean(),l.mean(),b.mean(),e])
 p=pd.DataFrame(pairs,columns='market model league n weeks accuracy reference_accuracy log_loss reference_log_loss brier reference_brier gain ci_low ci_high p'.split());p['holm']=np.nan
 for mask in [p.league.eq('ALL'),p.league.ne('ALL')]:
  s=p.loc[mask&p.p.notna(),'p'].sort_values();p.loc[s.index,'holm']=np.minimum(1,np.maximum.accumulate(s.to_numpy()*np.arange(len(s),0,-1)))
 p.to_csv(o/'paired.csv',index=False);c=pd.DataFrame(common,columns='market model n accuracy log_loss brier ece'.split());c.to_csv(o/'common.csv',index=False);pd.DataFrame(coverage,columns=['market','model','n','common_n']).to_csv(o/'coverage.csv',index=False);pd.DataFrame(risk,columns=['market','model','threshold','n','coverage','accuracy']).to_csv(o/'risk-coverage.csv',index=False);c.sort_values('log_loss').groupby('market').head(1).assign(status='exploratory only').to_csv(o/'candidates.csv',index=False)
 s=read('selective',a.archives);s['hit']=s.locked&(s.actual==s.predicted);s.groupby('market').agg(n=('locked','size'),selected=('locked','sum'),hits=('hit','sum')).to_csv(o/'selective.csv');(o/'protocol.json').write_text(json.dumps({'test':'reused 2627 exploratory only','reference':'ML CatBoost','bootstrap':'10000 weekly blocks; centered two-sided; min 100 matches and 8 weeks','holm':'overall and league families separately','promotion':False,'legacy_available':Path(a.legacy).exists()},indent=2));print(c.sort_values('log_loss').groupby('market').head(1).to_string(index=False))
if __name__=='__main__':main()
