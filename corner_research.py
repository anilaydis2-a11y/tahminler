"""Research only: coherent total corner probabilities, chronological splits."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import poisson,nbinom
from scipy.optimize import minimize
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import PoissonRegressor
from catboost import CatBoostRegressor
from feature_engineering import load
KEY=['league','date','home','away']; MARKETS=['CORNER8.5','CORNER9.5','CORNER10.5']; T=np.array([8,9,10])
def metric(y,p):
    p=np.clip(p,1e-15,1-1e-15); ok=(p>.5)==y; c=np.maximum(p,1-p); b=np.minimum((c*10).astype(int),9)
    return dict(n=len(y),accuracy=ok.mean(),log_loss=-np.mean(y*np.log(p)+(1-y)*np.log1p(-p)),brier=np.mean((p-y)**2),ece=sum(m.mean()*abs(ok[m].mean()-c[m].mean()) for i in range(10) if (m:=b==i).any()))
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pilot',action='store_true'); args=ap.parse_args()
    path=Path('research/features.csv'); meta=json.loads(Path('docs/feature-summary.json').read_text()); assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['dataset_sha256']
    d=pd.read_csv(path,dtype={'season':str}); raw,_=load(); r=pd.DataFrame([dict(league=l,date=day.isoformat(),home=h,away=a,hc=v[8],ac=v[9]) for l,day,h,a,s,v in raw]); d=d.merge(r,on=KEY,validate='one_to_one'); assert len(d)==len(r); d=d.dropna(subset=['hc','ac']).sort_values('date').reset_index(drop=True); d['total']=d.hc+d.ac
    for j,m in enumerate(MARKETS): assert (d['y_'+m]==(d.total>T[j])).all()
    tr=d[d.season.isin(['2324','2425'])]; va=d[d.season.eq('2526')]; te=d[d.season.eq('2627')]; assert tr.date.max()<va.date.min() and va.date.max()<te.date.min()
    if args.pilot: tr=tr.tail(1000); va=va.head(200); te=te.head(200)
    z=pd.concat([va,te],ignore_index=True); valid=z.season.eq('2526').to_numpy(); y=z.total.to_numpy()[:,None]>T
    basic=[c for c in d if c.startswith('f_') and ('corner' in c or c in ['f_league_n','f_elo_diff','f_h_rest','f_a_rest'])]; shots=basic+[c for c in d if c.startswith('f_') and ('shots' in c or 'sot' in c)]; allf=[c for c in d if c.startswith('f_')]; candidates={}; means={}; diagnostics=[]
    for name,cols in [('Corner Poisson',basic),('Shot Poisson',shots),('CatBoost count',allf)]:
        model=CatBoostRegressor(loss_function='Poisson',iterations=10 if args.pilot else 250,depth=5,learning_rate=.05,thread_count=2,verbose=False,random_seed=42,allow_writing_files=False) if name=='CatBoost count' else make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),PoissonRegressor(alpha=2,max_iter=300))
        model.fit(tr[cols],tr.total)
        if name=='CatBoost count':
            mu=model.predict(z[cols],prediction_type='Exponent')
            raw=model.predict(z[cols],prediction_type='RawFormulaVal')
            assert np.allclose(mu,np.exp(raw),rtol=1e-10), 'Poisson link mismatch'
        else: mu=model.predict(z[cols])
        assert np.isfinite(mu).all() and (mu>0).all(), 'Invalid expected count'
        for season,mask in [('2526',valid),('2627',~valid)]:
            v=mu[mask]; diagnostics.append(dict(model=name,season=season,n=len(v),actual_mean=z.total.to_numpy()[mask].mean(),raw_mean=v.mean(),raw_min=v.min(),raw_max=v.max(),clipped_low=int((v<.1).sum()),clipped_high=int((v>40).sum()),clipped_mean=np.clip(v,.1,40).mean()))
        mu=np.clip(mu,.1,40); means[name]=mu; candidates[name]=poisson.sf(T,mu[:,None]);
        for alpha in [.025,.05,.10,.20]: candidates[f'{name} NB {alpha}']=nbinom.sf(T,1/alpha,1/(1+alpha*mu[:,None]))
    freq=np.array([(tr.total>t).mean() for t in T]); candidates['Training frequency']=np.tile(freq,(len(z),1))
    names=list(candidates); a=np.stack([candidates[n] for n in names]); actual=np.where(y[None,:,:],a,1-a); loss=lambda w: -np.log(np.maximum(np.einsum('k,kij->ij',w,actual[:,valid]),1e-15)).mean()+.002*np.sum(w*w)
    opt=minimize(loss,np.ones(len(names))/len(names),bounds=[(0,1)]*len(names),constraints={'type':'eq','fun':lambda w:w.sum()-1},method='SLSQP'); assert opt.success,opt.message; w=np.maximum(opt.x,0); w/=w.sum(); candidates['Coherent mixture']=np.einsum('k,kij->ij',w,a)
    scores={n:np.mean([metric(y[valid,j],p[valid,j])['log_loss'] for j in range(3)]) for n,p in candidates.items()}; winner=min(scores,key=scores.get); candidates['Locked']=candidates[winner]
    rows=[]; frames=[]; pairs=[]; checks=[]
    for name,p in candidates.items():
        assert np.isfinite(p).all() and ((p>=0)&(p<=1)).all() and (np.diff(p,axis=1)<=1e-12).all(); checks.append(dict(model=name,n=len(p),violations=0))
        for j,m in enumerate(MARKETS):
            f=z[KEY+['season']].copy(); f['market']=m; f['model']=name; f['actual']=y[:,j].astype(int); f['probabilities']=[json.dumps([1-v,v]) for v in p[:,j]]; frames.append(f)
            for season,mask in [('2526',valid),('2627',~valid)]:
                for league in ['ALL']+sorted(z.league.unique()):
                    k=mask if league=='ALL' else mask&z.league.eq(league).to_numpy()
                    if k.any(): rows.append(dict(model=name,market=m,season=season,league=league,**metric(y[k,j],p[k,j])))
    pred=pd.concat(frames,ignore_index=True); assert not pred.duplicated(KEY+['market','model']).any()
    for file,models in [('research/ml/predictions.csv',['CatBoost']),('docs/dynamic-ensemble-matches.csv',['Reference','Dynamic','Base: Hybrid'])]:
        if not Path(file).exists(): continue
        ref=pd.read_csv(file,dtype={'season':str}); ref=ref[ref.market.isin(MARKETS)&ref.model.isin(models)&ref.season.eq('2627')]
        for (m,rn),g in ref.groupby(['market','model']):
            for name in candidates:
                f=pred[(pred.market==m)&(pred.model==name)&pred.season.eq('2627')]; q=f.merge(g[KEY+['actual','probabilities']],on=KEY,suffixes=('_new','_ref'),validate='one_to_one'); q=q[q.actual_new==q.actual_ref]
                if len(q):
                    yy=q.actual_new.to_numpy(int); p1=np.array(q.probabilities_new.map(json.loads).tolist())[:,1]; p2=np.array(q.probabilities_ref.map(json.loads).tolist())[:,1]; pairs.append(dict(market=m,model=name,reference=rn,**{'new_'+k:v for k,v in metric(yy,p1).items()},**{'ref_'+k:v for k,v in metric(yy,p2).items()}))
    out=Path('research/corners'); out.mkdir(parents=True,exist_ok=True)
    for name,data in [('summary',rows),('paired',pairs),('consistency',checks),('count-diagnostics',diagnostics)]: pd.DataFrame(data).to_csv(out/(name+'.csv'),index=False)
    pred.to_csv(out/'predictions.csv',index=False); (out/'selection.json').write_text(json.dumps(dict(pilot=args.pilot,train=len(tr),validation=len(va),test=len(te),selected=winner,validation_scores=scores,weights=dict(zip(names,w.tolist())),dataset_sha256=meta['dataset_sha256'],version='3.9.4-A',test_type='exploratory'),indent=2)); print('Corner research:',len(z),'matches;',len(candidates),'models; selected',winner,flush=True)
if __name__=='__main__': main()
