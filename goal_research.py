"""Research-only coherent score distributions; no production writes."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import poisson, nbinom
from scipy.optimize import minimize
from sklearn.linear_model import PoissonRegressor
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from feature_engineering import load

KEY=['league','date','home','away']; MARKETS=['1X2','BTTS','OU1.5','OU2.5','OU3.5']; G=16
H,A=np.indices((G,G)); MASKS=[np.stack([H>A,H==A,H<A]),np.stack([(H==0)|(A==0),(H>0)&(A>0)])]+[np.stack([H+A<=t,H+A>t]) for t in [1,2,3]]
def normalize(q):
    q=np.maximum(q,1e-15); return q/q.sum(axis=(1,2),keepdims=True)
def probs(q): return [np.einsum('nij,kij->nk',q,m) for m in MASKS]
def grid(h,a,kind,param=0):
    x=np.arange(G); h=np.clip(h,.08,6); a=np.clip(a,.08,6)
    if kind=='NB':
        r=1/param; u=nbinom.pmf(x,r,r/(r+h[:,None])); v=nbinom.pmf(x,r,r/(r+a[:,None]))
    elif kind=='Bivariate':
        c=np.minimum(np.minimum(h,a)*.8,param); q=np.zeros((len(h),G,G)); u=poisson.pmf(x,(h-c)[:,None]); v=poisson.pmf(x,(a-c)[:,None]);
        for k in range(G): q[:,k:,k:]+=poisson.pmf(k,c)[:,None,None]*u[:,:G-k,None]*v[:,None,:G-k]
        return normalize(q)
    else: u=poisson.pmf(x,h[:,None]); v=poisson.pmf(x,a[:,None])
    q=u[:,:,None]*v[:,None,:]
    if kind=='Draw': q[:,H==A]*=np.exp(param)
    if kind=='BTTS': q[:,(H>0)&(A>0)]*=np.exp(param)
    return normalize(q)
def metric(y,p):
    ok=p.argmax(1)==y; c=p.max(1); bins=np.minimum((c*10).astype(int),9)
    return dict(n=len(y),accuracy=ok.mean(),log_loss=-np.log(np.maximum(p[np.arange(len(y)),y],1e-15)).mean(),brier=((p-np.eye(p.shape[1])[y])**2).sum(1).mean()/(2 if p.shape[1]==2 else 1),ece=sum(m.mean()*abs(ok[m].mean()-c[m].mean()) for i in range(10) if (m:=bins==i).any()))
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pilot',action='store_true'); args=ap.parse_args()
    d=pd.read_csv('research/features.csv',dtype={'season':str,'y_1X2':str}); raw,_=load(); r=pd.DataFrame([dict(league=l,date=day.isoformat(),home=h,away=a,hg=v[0],ag=v[1]) for l,day,h,a,s,v in raw]); d=d.merge(r,on=KEY,validate='one_to_one').sort_values('date').reset_index(drop=True); assert len(d)==len(r)
    tr=d.season.isin(['2324','2425']); va=d.season.eq('2526'); te=d.season.eq('2627'); assert d.loc[tr,'date'].max()<d.loc[va,'date'].min() and d.loc[va,'date'].max()<d.loc[te,'date'].min()
    if args.pilot: tr=tr & d.index.isin(d.index[tr][-1000:]); va=va & d.index.isin(d.index[va][:200]); te=te & d.index.isin(d.index[te][:200])
    f=[c for c in d if c.startswith('f_') and (c.endswith(('_gf','_ga','_shots','_shots_against','_sot','_sot_against','_conversion','_sot_conversion','_elo','_rest','_n')) or c in ['f_elo_diff','f_league_goals','f_league_draw'])]; basic=[c for c in f if not any(s in c for s in ['shots','sot','conversion'])]; idx=d.index[va|te]; z=d.loc[idx]; y=[z.y_1X2.map({'1':0,'X':1,'2':2}).to_numpy(int)]+[z['y_'+m].to_numpy(int) for m in MARKETS[1:]]; valid=z.season.eq('2526').to_numpy(); test=~valid
    def fit(cols):
        out=[]
        for target in ['hg','ag']:
            model=make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),PoissonRegressor(alpha=1,max_iter=300)); model.fit(d.loc[tr,cols],d.loc[tr,target]); out.append(model.predict(z[cols]))
        return out
    h,a=fit(basic); hs,ass=fit(f); candidates={'Poisson regression':grid(h,a,'Poisson'),'Shot Poisson':grid(hs,ass,'Poisson')}
    for kind,params in [('Bivariate',[.05,.15,.30]),('NB',[.05,.15,.30]),('Draw',[-.2,.2,.4]),('BTTS',[-.2,.2,.4])]:
        for p in params: candidates[f'{kind} {p}']=grid(hs,ass,kind,p)
    # One shared mixture preserves all threshold and score constraints.
    names=list(candidates); pp={n:probs(q) for n,q in candidates.items()}; scores={n:np.mean([metric(t[valid],p[valid])['log_loss'] for t,p in zip(y,ps)]) for n,ps in pp.items()}; winner=min(scores,key=scores.get)
    def objective(w):
        return np.mean([-np.log(np.maximum(sum(wi*pp[n][j][valid][np.arange(valid.sum()),t[valid]] for wi,n in zip(w,names)),1e-15)).mean() for j,t in enumerate(y)])+.002*np.sum(w*w)
    opt=minimize(objective,np.ones(len(names))/len(names),bounds=[(0,1)]*len(names),constraints={'type':'eq','fun':lambda w:w.sum()-1},method='SLSQP'); assert opt.success,opt.message
    w=np.maximum(opt.x,0); w/=w.sum(); candidates['Coherent mixture']=sum(v*candidates[n] for v,n in zip(w,names)); candidates['Locked score']=candidates[winner]
    rows=[]; frames=[]
    for name,q in candidates.items():
        assert np.isfinite(q).all() and np.allclose(q.sum((1,2)),1); ps=probs(q); assert np.all(ps[2][:,1]>=ps[3][:,1]-1e-12) and np.all(ps[3][:,1]>=ps[4][:,1]-1e-12) and np.all(ps[1][:,1]<=ps[2][:,1]+1e-12)
        for market,t,p in zip(MARKETS,y,ps):
            for season,mask in [('2526',valid),('2627',test)]:
                for league in ['ALL']+sorted(z.league.unique()):
                    m=mask if league=='ALL' else mask & z.league.eq(league).to_numpy();
                    if m.any(): rows.append(dict(model=name,market=market,season=season,league=league,**metric(t[m],p[m])))
            frame=z[KEY+['season']].copy(); frame['market']=market; frame['model']=name; frame['actual']=t; frame['probabilities']=[json.dumps(v.tolist()) for v in p]; frames.append(frame)
    pred=pd.concat(frames); out=Path('research/goals'); out.mkdir(parents=True,exist_ok=True); pd.DataFrame(rows).to_csv(out/'summary.csv',index=False); pred.to_csv(out/'predictions.csv',index=False)
    comparisons=[]
    for path,models in [('docs/dynamic-ensemble-matches.csv',['Reference','Dynamic','Selective calibration']),('research/ml/predictions.csv',['CatBoost'])]:
        if not Path(path).exists(): continue
        ref=pd.read_csv(path,dtype={'season':str}); ref=ref[(ref.season=='2627') & ref.model.isin(models)]
        for (market,name),g in pred[pred.season=='2627'].groupby(['market','model']):
            for rn in models:
                m=g.merge(ref[(ref.market==market)&(ref.model==rn)],on=KEY,validate='one_to_one',suffixes=('_new','_ref')); m=m[m.actual_new==m.actual_ref]
                if len(m):
                    t=m.actual_new.to_numpy(int); comparisons.append(dict(market=market,model=name,reference=rn,**{'new_'+k:v for k,v in metric(t,np.array(m.probabilities_new.map(json.loads).tolist())).items()},**{'ref_'+k:v for k,v in metric(t,np.array(m.probabilities_ref.map(json.loads).tolist())).items()}))
    pd.DataFrame(comparisons).to_csv(out/'paired.csv',index=False); (out/'selection.json').write_text(json.dumps(dict(pilot=args.pilot,winner=winner,validation_scores=scores,weights=dict(zip(names,w.tolist())),score_cap=G-1,test='exploratory',catboost_comparison=Path('research/ml/predictions.csv').exists()),indent=2)); print('Goal research:',len(z),'matches;',len(candidates),'models; winner',winner,flush=True)
if __name__=='__main__': main()
