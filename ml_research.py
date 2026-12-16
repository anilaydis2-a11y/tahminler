import argparse,json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from xgboost import XGBClassifier

MARKETS=['1X2','BTTS','OU1.5','OU2.5','OU3.5','HTFT','CORNER8.5','CORNER9.5','CORNER10.5']
KEY=['league','date','home','away']
def metrics(y,p):
    n=len(y); pred=p.argmax(1); conf=p.max(1); ok=pred==y
    return dict(n=n,accuracy=ok.mean(),log_loss=-np.log(np.clip(p[np.arange(n),y],1e-15,1)).mean(),brier=((p-np.eye(p.shape[1])[y])**2).sum(1).mean()/(2 if p.shape[1]==2 else 1),ece=sum(abs(ok[m].mean()-conf[m].mean())*m.mean() for i in range(10) if (m:=(np.minimum((conf*10).astype(int),9)==i)).any()))
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pilot',action='store_true'); args=ap.parse_args()
    path=Path('research/features.csv'); d=pd.read_csv(path,dtype={'season':str,'y_1X2':str,'y_HTFT':str}); f=[c for c in d if c.startswith('f_')]; assert len(f)==776 and not d.duplicated(KEY).any()
    summary=json.loads(Path('docs/feature-summary.json').read_text()); assert hashlib.sha256(path.read_bytes()).hexdigest()==summary['dataset_sha256']
    d=d.sort_values('date').reset_index(drop=True); x=d[f].astype('float32').replace([np.inf,-np.inf],np.nan); out=Path('research/ml'); out.mkdir(parents=True,exist_ok=True)
    rows=[]; predictions=[]; classes=[]; importance=[]; selected={}; comparisons=[]
    refpath=Path('docs/dynamic-ensemble-matches.csv'); ref=pd.read_csv(refpath) if refpath.exists() else None
    for market in (['1X2','BTTS','HTFT'] if args.pilot else MARKETS):
        labels=['1','X','2'] if market=='1X2' else [a+'/'+b for a in ['1','X','2'] for b in ['1','X','2']] if market=='HTFT' else [0,1]
        y=d['y_'+market].map({v:i for i,v in enumerate(labels)}); tr=np.flatnonzero(d.season.isin(['2324','2425']) & y.notna()); va=np.flatnonzero((d.season=='2526') & y.notna()); te=np.flatnonzero((d.season=='2627') & y.notna()); assert d.date.iloc[tr].max()<d.date.iloc[va].min() and d.date.iloc[va].max()<d.date.iloc[te].min()
        if args.pilot: tr=tr[-1500:]; va=va[:300]; te=te[:300]
        k=len(labels); yt=y.iloc[tr].astype(int).to_numpy(); assert set(yt)==set(range(k)); it=5 if args.pilot else 250
        models={'Logistic':make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),LogisticRegression(C=.05,max_iter=500)), 'CatBoost':CatBoostClassifier(iterations=it,depth=5,learning_rate=.05,verbose=False,thread_count=2,random_seed=42,allow_writing_files=False), 'LightGBM':LGBMClassifier(n_estimators=it,num_leaves=15,learning_rate=.04,n_jobs=2,verbosity=-1,random_state=42), 'XGBoost':XGBClassifier(n_estimators=it,max_depth=4,learning_rate=.05,n_jobs=2,random_state=42,tree_method='hist')}
        probs={}; scores={}; freq=(np.bincount(yt,minlength=k)+1)/(len(yt)+k)
        for name,model in models.items():
            model.fit(x.iloc[tr],yt); assert list(model.classes_)==list(range(k)); probs[name]=[model.predict_proba(x.iloc[idx]) for idx in [va,te]]
            imp=getattr(model,'feature_importances_',None)
            if imp is None: imp=np.abs(model[-1].coef_).mean(0)
            importance.extend(dict(market=market,model=name,feature=c,importance=float(v)) for c,v in zip(f,imp))
            scores[name]=metrics(y.iloc[va].astype(int).to_numpy(),probs[name][0])['log_loss']
        winner=min(scores,key=scores.get); selected[market]=winner; probs['Locked ML']=probs[winner]; probs['Training frequency']=[np.tile(freq,(len(idx),1)) for idx in [va,te]]
        for name,pp in probs.items():
            for season,idx,p in zip(['2526','2627'],[va,te],pp):
                actual=y.iloc[idx].astype(int).to_numpy(); assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1,atol=1e-5); p=p.astype(float); p/=p.sum(1,keepdims=True)
                for league in ['ALL']+sorted(d.league.iloc[idx].unique()):
                    mask=np.ones(len(idx),bool) if league=='ALL' else d.league.iloc[idx].to_numpy()==league
                    rows.append(dict(market=market,model=name,season=season,league=league,**metrics(actual[mask],p[mask])))
                for j,label in enumerate(labels):
                    a=actual==j; b=p.argmax(1)==j; tp=int((a&b).sum()); classes.append(dict(market=market,model=name,season=season,label=label,n=len(a),actual=int(a.sum()),predicted=int(b.sum()),tp=tp,precision=tp/b.sum() if b.any() else None,recall=tp/a.sum() if a.any() else None))
                frame=d.iloc[idx][KEY].copy(); frame['actual']=actual; frame['probabilities']=[json.dumps(v.tolist()) for v in p]; frame['market']=market; frame['model']=name; frame['season']=season; predictions.append(frame)
                if ref is not None and season=='2627':
                    for rn in ['Reference','Dynamic','Selective calibration','Base: Dixon-Coles','Base: Locked','Base: Hybrid']:
                        r=ref[(ref.market==market)&(ref.model==rn)&(ref.season.astype(str)==season)][KEY+['actual','probabilities']]; m=frame.merge(r,on=KEY,suffixes=('_ml','_ref'),validate='one_to_one'); m=m[m.actual_ml==m.actual_ref];
                        if len(m):
                            a=m.actual_ml.to_numpy(int); q=np.array(m.probabilities_ref.map(json.loads).tolist()); z=np.array(m.probabilities_ml.map(json.loads).tolist()); comparisons.append(dict(market=market,model=name,reference=rn,**{'ml_'+k:v for k,v in metrics(a,z).items()},**{'ref_'+k:v for k,v in metrics(a,q).items()}))
        print(market,winner,scores,flush=True)
    for name,data in [('summary',rows),('classes',classes),('importance',importance),('paired',comparisons)]: pd.DataFrame(data).to_csv(out/(name+'.csv'),index=False)
    pd.concat(predictions).to_csv(out/'predictions.csv',index=False); (out/'selection.json').write_text(json.dumps({'pilot':args.pilot,'selected':selected,'dataset_sha256':summary['dataset_sha256'],'reference_available':ref is not None,'test':'exploratory'},indent=2)); print('Done',flush=True)
if __name__=='__main__': main()
