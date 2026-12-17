"""Research only. Select on 2526, refit on completed seasons, evaluate 2627."""
import json,time,hashlib,argparse
from pathlib import Path
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier,CatBoostRegressor
from scipy.stats import poisson,nbinom
from scipy.optimize import minimize_scalar
from sklearn.metrics import average_precision_score
import feature_engineering as fe
from batch14 import extra
from goal_research import grid,probs,metric
OUT=Path('research/package2'); KEY=['league','date','home','away']; GOALS=['1X2','BTTS','OU1.5','OU2.5','OU3.5']; CORNERS=['CORNER8.5','CORNER9.5','CORNER10.5']
def loss(y,p): return -np.log(np.clip(p[np.arange(len(y)),y],1e-15,1))
def reconcile(p,ft):
    q=p.reshape(-1,3,3); return (q/q.sum(1,keepdims=True)*ft[:,None,:]).reshape(-1,9)
def mixweight(y,p,q):
    return float(minimize_scalar(lambda w:loss(y,w*p+(1-w)*q).mean(),bounds=(0,1),method='bounded').x)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pilot',action='store_true'); args=ap.parse_args(); OUT.mkdir(parents=True,exist_ok=True)
    codes={x['code'] for x in json.loads(Path('config.scope14.json').read_text())['leagues']}; assert len(codes)==14
    records,rejected=fe.load(); d=pd.DataFrame(fe.build(records)).merge(pd.DataFrame(extra(records)),on=KEY,validate='one_to_one'); raw=pd.DataFrame([dict(league=l,date=t.isoformat(),home=h,away=a,hg=v[0],ag=v[1],total=v[8]+v[9] if v[8] is not None and v[9] is not None else None) for l,t,h,a,s,v in records]); d=d.merge(raw,on=KEY,validate='one_to_one').sort_values('date').reset_index(drop=True)
    base=[c for c in d if c.startswith('f_') and not c.startswith('f_new_')]; new=[c for c in d if c.startswith('f_new_')]; assert len(base)==776
    groups={'base':base,'season':base+[c for c in new if '_season_' in c and '_venue_' not in c and '_league_' not in c],'short_decay':base+[c for c in new if 'decay15_' in c or 'decay30_' in c],'long_decay':base+[c for c in new if 'decay60_' in c or 'decay90_' in c],'league':base+[c for c in new if '_league_' in c],'venue':base+[c for c in new if '_season_venue_' in c]}; assert all(len(v)>776 for k,v in groups.items() if k!='base')
    active=d.league.isin(codes); train=d.season.isin(['2324','2425']); full=train|d.season.eq('2526'); val=active&d.season.eq('2526'); test=active&d.season.eq('2627'); assert d.loc[train,'date'].max()<d.loc[val,'date'].min() and d.loc[full,'date'].max()<d.loc[test,'date'].min()
    if args.pilot: train=train & d.index.isin(d.index[train][-2000:]); full=full & d.index.isin(d.index[full][-3000:]); val=val & d.index.isin(d.index[val][:300]); test=test & d.index.isin(d.index[test][:300])
    params=dict(iterations=5 if args.pilot else 250,depth=5,learning_rate=.05,thread_count=2,random_seed=42,verbose=False,allow_writing_files=False)
    ab=[]; selection={}; predictions={}; timings=[]; labels={}; idxs={}; ys={}
    def fit(market,cols,mask,idx):
        y=labels[market]; mask=mask&y.notna(); t=time.perf_counter(); model=CatBoostClassifier(**params); model.fit(d.loc[mask,cols].astype('float32'),y[mask].astype(int)); p=model.predict_proba(d.loc[idx,cols].astype('float32')); assert list(model.classes_)==list(range(9 if market=='HTFT' else 3 if market=='1X2' else 2)); timings.append(dict(market=market,n=int(mask.sum()),features=len(cols),seconds=time.perf_counter()-t)); return p
    for m in GOALS+['HTFT']+CORNERS:
        classes=['1','X','2'] if m=='1X2' else [a+'/'+b for a in ['1','X','2'] for b in ['1','X','2']] if m=='HTFT' else [0,1]; labels[m]=d['y_'+m].map({v:i for i,v in enumerate(classes)}); y=labels[m]; vi=d.index[val&y.notna()]; ti=d.index[test&y.notna()]; idxs[m]=(vi,ti); ys[m]=(y.loc[vi].to_numpy(int),y.loc[ti].to_numpy(int)); candidates={}
        for g,cols in groups.items():
            p=fit(m,cols,train,vi); candidates[g]=p; ab.append(dict(market=m,group=g,scope=22,features=len(cols),**metric(ys[m][0],p)))
        p=fit(m,base,train&active,vi); candidates['base14']=p; ab.append(dict(market=m,group='base14',scope=14,features=len(base),**metric(ys[m][0],p)))
        winner=min(candidates,key=lambda k:loss(ys[m][0],candidates[k]).mean()); cols=groups.get(winner,base); scope=active if winner=='base14' else pd.Series(True,index=d.index); selection[m]=winner
        predictions[m]={'Reference':(candidates['base'],fit(m,base,train,ti)),'Refit base':(candidates['base'],fit(m,base,full,ti)),'Selected classifier':(candidates[winner],fit(m,cols,full&scope,ti))}; print(m,winner,flush=True)
    # Shared count distributions: fit old and refit windows, choose family on validation only.
    for family,markets,targets in [('goals',GOALS,['hg','ag']),('corners',CORNERS,['total'])]:
        vi,ti=idxs[markets[0]]; assert all(idxs[m][0].equals(vi) and idxs[m][1].equals(ti) for m in markets)
        counts=[]
        for mask,idx in [(train,vi),(full,ti)]:
            means=[]
            for target in targets:
                ok=mask&d[target].notna(); model=CatBoostRegressor(loss_function='Poisson',**params); model.fit(d.loc[ok,base].astype('float32'),d.loc[ok,target]); mu=model.predict(d.loc[idx,base].astype('float32'),prediction_type='Exponent'); assert np.isfinite(mu).all() and (mu>0).all(); means.append(mu)
            counts.append(means)
        variants={}
        if family=='goals':
            for kind,par in [('Poisson',0),('Draw',-.2),('Draw',.2),('Draw',.4),('BTTS',.2),('Bivariate',.15),('NB',.05)]: variants[f'{kind} {par}']=[probs(grid(*mu,kind,par)) for mu in counts]
        else:
            for alpha in [0,.025,.05,.1,.2]:
                variants[str(alpha)]=[]
                for mu, in counts:
                    mu=np.clip(mu,.1,40); p=poisson.sf([8,9,10],mu[:,None]) if not alpha else nbinom.sf([8,9,10],1/alpha,1/(1+alpha*mu[:,None])); variants[str(alpha)].append([np.column_stack([1-v,v]) for v in p.T])
        scores={k:np.mean([loss(ys[m][0],p).mean() for m,p in zip(markets,v[0])]) for k,v in variants.items()}; best=min(scores,key=scores.get); selection[family]=dict(winner=best,scores=scores)
        # Shared convex mixture with equal weights, selected versus single distribution on validation.
        avg=[[np.mean([v[i][j] for v in variants.values()],axis=0) for j in range(len(markets))] for i in range(2)]; bestp=variants[best]; useavg=np.mean([loss(ys[m][0],p).mean() for m,p in zip(markets,avg[0])])<scores[best]; selection[family]['equal_mixture']=bool(useavg)
        for j,m in enumerate(markets): predictions[m]['Integrated']=( (avg if useavg else bestp)[0][j],(avg if useavg else bestp)[1][j])
    # HTFT reconcile to integrated FT on exact keys, with validation-selected mixture.
    m='HTFT'; ht=predictions[m]['Selected classifier']; ref=predictions[m]['Reference']; pairs=[]
    for i in range(2):
        ft=pd.DataFrame(predictions['1X2']['Integrated'][i],index=idxs['1X2'][i]).loc[idxs[m][i]].to_numpy(); pairs.append((reconcile(ht[i],ft),reconcile(ref[i],ft)))
    w=mixweight(ys[m][0],*pairs[0]); selection['htft_weight']=w; predictions[m]['Integrated']=tuple(w*a+(1-w)*b for a,b in pairs)
    rows=[]; frames=[]; comparisons=[]; rare=[]; rng=np.random.default_rng(42)
    for m,models in predictions.items():
        for i,season in enumerate(['2526','2627']):
            idx=idxs[m][i]; y=ys[m][i]; z=d.loc[idx,KEY].copy(); ref=models['Reference'][i]; weeks=pd.to_datetime(z.date).dt.to_period('W').astype(str).to_numpy()
            for name,pp in models.items():
                p=pp[i]; assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1)
                for league in ['ALL']+sorted(codes):
                    mask=np.ones(len(y),bool) if league=='ALL' else z.league.to_numpy()==league
                    if mask.any(): rows.append(dict(market=m,season=season,model=name,league=league,**metric(y[mask],p[mask])))
                f=z.copy(); f['season']=season; f['market']=m; f['model']=name; f['actual']=y; f['probabilities']=[json.dumps(v.tolist()) for v in p]; frames.append(f)
                if i==1 and name!='Reference':
                    delta=loss(y,ref)-loss(y,p); u=np.unique(weeks); sums=np.array([delta[weeks==k].sum() for k in u]); ns=np.array([(weeks==k).sum() for k in u]); ci=[None,None]; pv=None
                    if len(u)>=8 and len(y)>=100:
                        b=rng.integers(len(u),size=(10000,len(u))); boot=sums[b].sum(1)/ns[b].sum(1); ci=np.quantile(boot,[.025,.975]).tolist(); pv=float((1+np.sum(np.abs(boot-delta.mean())>=abs(delta.mean())))/10001) if np.max(np.abs(delta))>1e-12 else 1.
                    comparisons.append(dict(market=m,model=name,n=len(y),weeks=len(u),gain=delta.mean(),ci_low=ci[0],ci_high=ci[1],p=pv))
                if m in ['1X2','HTFT']:
                    for j in range(p.shape[1]):
                        hit=y==j; top=np.argsort(-p[:,j],kind='stable')[:max(1,len(y)//10)]; rare.append(dict(market=m,season=season,model=name,label=j,positives=int(hit.sum()),predicted=int((p.argmax(1)==j).sum()),correct=int((hit&(p.argmax(1)==j)).sum()),average_precision=average_precision_score(hit,p[:,j]) if hit.any() else None,top_n=len(top),top_hits=int(hit[top].sum())))
    for i in range(2):
        for markets in [GOALS[2:],CORNERS]: assert (np.diff(np.stack([predictions[m]['Integrated'][i][:,1] for m in markets],axis=1),axis=1)<=1e-12).all()
        assert (predictions['BTTS']['Integrated'][i][:,1]<=predictions['OU1.5']['Integrated'][i][:,1]+1e-12).all()
        ft=pd.DataFrame(predictions['1X2']['Integrated'][i],index=idxs['1X2'][i]).loc[idxs['HTFT'][i]].to_numpy(); assert np.allclose(predictions['HTFT']['Integrated'][i].reshape(-1,3,3).sum(1),ft)
    c=pd.DataFrame(comparisons); ix=c.p.dropna().sort_values().index; c.loc[ix,'holm']=np.minimum(1,np.maximum.accumulate(c.loc[ix,'p'].to_numpy()*np.arange(len(ix),0,-1))) if len(ix) else []
    for name,table in [('ablation',ab),('summary',rows),('timing',timings),('rare',rare)]: pd.DataFrame(table).to_csv(OUT/f'{name}.csv',index=False)
    c.to_csv(OUT/'paired.csv',index=False); p=pd.concat(frames); assert not p.duplicated(KEY+['market','model']).any(); p.to_csv(OUT/'predictions.csv',index=False)
    (OUT/'protocol.json').write_text(json.dumps(dict(pilot=args.pilot,selection=selection,scope=sorted(codes),rejected=dict(rejected),test='2627 exploratory, previously inspected',validation='2526 selection; refit through 2526',consistency='Integrated passed',hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path('batch14.py'),Path('feature_engineering.py'),Path('goal_research.py'),Path('config.scope14.json'),*sorted(Path('data').glob('*.csv'))]}),indent=2)); print('Package2 complete',flush=True)
if __name__=='__main__': main()
