"""Chronological research only. No live model writes."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
KEY=['league','date','home','away','season']
FAMILIES={'FT':['1X2','BTTS','OU1.5','OU2.5','OU3.5'],'HT':['HTFT'],'CORNERS':['CORNER8.5','CORNER9.5','CORNER10.5']}
SOURCES={'ml': ['CatBoost','LightGBM','XGBoost','Logistic'],'goals':['Poisson regression','Shot Poisson','Bivariate 0.15','BTTS 0.2','Draw 0.2'],'htft':['Conditional transition','CatBoost'],'corners':['Corner Poisson','Shot Poisson','CatBoost count','Corner Poisson NB 0.05','Shot Poisson NB 0.05','CatBoost count NB 0.05','Training frequency']}
REF={'FT':('goals','Locked score'),'HT':('htft','Locked'),'CORNERS':('corners','Locked')}
def ll(y,p): return -np.log(np.clip(p[np.arange(len(y)),y],1e-15,1))
def metrics(y,p):
    return dict(n=len(y),accuracy=float((p.argmax(1)==y).mean()),log_loss=float(ll(y,p).mean()),brier=float(((p-np.eye(p.shape[1])[y])**2).sum(1).mean()/(2 if p.shape[1]==2 else 1)))
def weights(a,mask,prior=None):
    k=a.shape[1]; prior=np.ones(k)/k if prior is None else prior
    opt=minimize(lambda w:-np.log(np.clip(a[mask]@w,1e-15,1)).mean()+.01*((w-prior)**2).sum(),prior,bounds=[(0,1)]*k,constraints=[{'type':'eq','fun':lambda w:w.sum()-1}],method='SLSQP',options={'maxiter':200,'ftol':1e-10})
    if not opt.success: raise RuntimeError(opt.message)
    w=np.maximum(opt.x,0); return w/w.sum()
def main():
    sources={}
    for src in SOURCES:
        d=pd.read_csv(f'research/{src}/predictions.csv',dtype={'season':str}); assert not d.duplicated(KEY+['market','model']).any(); sources[src]=d
    output=Path('research/stacking'); output.mkdir(parents=True,exist_ok=True)
    summaries=[]; predictions=[]; selections={}; audits=[]; rare=[]; diversity=[]; paired=[]; final={}
    for family,markets in FAMILIES.items():
        # Shared family weights preserve threshold ordering for coherent components.
        # ML classifiers are projected onto ordered thresholds before fitting.
        srcs=['ml',{'FT':'goals','HT':'htft','CORNERS':'corners'}[family]]
        blocks={}; refs={}; keys=None; ys={}
        for m in markets:
            for src in srcs:
                for name in SOURCES[src]:
                    g=sources[src]; g=g[(g.market==m)&(g.model==name)].set_index(KEY).sort_index()
                    if g.empty: continue
                    blocks[(m,src+':'+name)]=g
            src,name=REF[family]; g=sources[src]; g=g[(g.market==m)&(g.model==name)].set_index(KEY).sort_index(); assert not g.empty,(family,name); refs[m]=g
        names=sorted(set.intersection(*[{n for mm,n in blocks if mm==m} for m in markets])); assert len(names)>=2
        # Candidate identities fixed by source lists; missing rows excluded and reported.
        for m in markets:
            for g in [refs[m]]+[blocks[m,n] for n in names]: keys=g.index if keys is None else keys.intersection(g.index)
        keys=keys.sort_values(); meta=keys.to_frame(index=False); dates=meta.date.to_numpy(); seasons=meta.season.to_numpy(); leagues=meta.league.to_numpy(); va=seasons=='2526'; te=seasons=='2627'; assert va.any() and te.any() and dates[va].max()<dates[te].min()
        days=np.unique(dates[va]); cut=days[len(days)//2]; fit=va&(dates<cut); tune=va&~fit; assert fit.any() and tune.any()
        P={}; R={}
        for m in markets:
            y=refs[m].loc[keys,'actual'].to_numpy(int); ys[m]=y
            def arr(g):
                g=g.loc[keys]; assert np.array_equal(g.actual.to_numpy(int),y); p=np.array(g.probabilities.map(json.loads).tolist()); assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1,atol=1e-6) and y.min()>=0 and y.max()<p.shape[1]; return p/p.sum(1,keepdims=True)
            P[m]=np.stack([arr(blocks[m,n]) for n in names],axis=1); R[m]=arr(refs[m]); audits.append(dict(family=family,market=m,reference_rows=len(refs[m]),common_rows=len(keys),fit=int(fit.sum()),tune=int(tune.sum()),test=int(te.sum())))
        def project(p):
            thresholds=markets[-3:] if family in ('FT','CORNERS') else []
            if thresholds:
                q=np.stack([p[m][...,1] for m in thresholds],axis=-1); q=np.minimum.accumulate(q,axis=-1)
                for j,m in enumerate(thresholds): p[m]=np.stack([1-q[...,j],q[...,j]],axis=-1)
            if family=='FT':
                q=np.minimum(p['BTTS'][...,1],p['OU1.5'][...,1]); p['BTTS']=np.stack([1-q,q],axis=-1)
            return p
        P=project(P)
        A=np.concatenate([P[m][np.arange(len(keys)),:,ys[m]] for m in markets]); mask=lambda x:np.tile(x,len(markets))
        w=weights(A,mask(fit)); eq=np.ones(len(names))/len(names); lw=np.tile(w,(len(keys),1)); league_weights={}
        for l in sorted(set(leagues[fit])):
            ix=fit&(leagues==l)
            if ix.sum()>=100:
                v=weights(A,mask(ix),w); v=(ix.sum()*v+200*w)/(ix.sum()+200); lw[leagues==l]=v; league_weights[l]=v.tolist()
        methods={'Equal':{m:np.einsum('nki,k->ni',P[m],eq) for m in markets},'Optimized':{m:np.einsum('nki,k->ni',P[m],w) for m in markets},'League weighted':{m:np.einsum('nki,nk->ni',P[m],lw) for m in markets},'Stacking':{}}
        for m in markets:
            x=np.log(np.clip(P[m],1e-6,1)).reshape(len(keys),-1); model=LogisticRegression(C=.1,max_iter=1000); model.fit(x[fit],ys[m][fit]); assert list(model.classes_)==list(range(P[m].shape[2])); methods['Stacking'][m]=model.predict_proba(x)
        methods['Stacking']=project(methods['Stacking']); scores={n:float(np.mean([ll(ys[m][tune],p[m][tune]).mean() for m in markets])) for n,p in methods.items()}; winner=min(scores,key=scores.get); methods['Selected']=methods[winner]; methods['Previous locked']=R
        for j,n in enumerate(names): methods['Base '+n]={m:P[m][:,j,:] for m in markets}
        selections[family]=dict(candidates=names,cut=str(cut),winner=winner,tune_scores=scores,weights=dict(zip(names,w.tolist())),league_weights=league_weights)
        final[family]=(meta,ys,methods)
        for m in markets:
            losses=np.stack([ll(ys[m],P[m][:,j,:]) for j in range(len(names))]); corr=np.corrcoef(losses[:,te]);
            for i in range(len(names)):
                for j in range(i): diversity.append(dict(market=m,model_a=names[i],model_b=names[j],loss_correlation=corr[i,j]))
    # Align selected HTFT with selected FT on common matches, retain unaligned comparison.
    fm,fy,fp=final['FT']; hm,hy,hp=final['HT']; idx=pd.MultiIndex.from_frame(fm[KEY]); hi=pd.MultiIndex.from_frame(hm[KEY]); loc=idx.get_indexer(hi); ok=loc>=0; q=hp['Selected']['HTFT'].copy(); q3=q[ok].reshape(-1,3,3); target=fp['Selected']['1X2'][loc[ok]]; q[ok]=(q3/np.maximum(q3.sum(1,keepdims=True),1e-15)*target[:,None,:]).reshape(-1,9); hp['Selected M1']={'HTFT':q}; audits.append(dict(family='HT',market='M1',common_rows=int(ok.sum()),reference_rows=len(ok)))
    for family,(meta,ys,methods) in final.items():
        te=meta.season.eq('2627').to_numpy(); leagues=meta.league.to_numpy()
        for n,ps in methods.items():
            for m,p in ps.items():
                y=ys[m]; assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1,atol=1e-6)
                for league in ['ALL']+sorted(set(leagues[te])):
                    ix=te if league=='ALL' else te&(leagues==league); summaries.append(dict(family=family,market=m,model=n,league=league,**metrics(y[ix],p[ix])))
                if n in ['Selected','Selected M1','Previous locked']:
                    f=meta.loc[te].copy(); f['market']=m; f['model']=n; f['actual']=y[te]; f['probabilities']=[json.dumps(v.tolist()) for v in p[te]]; predictions.append(f)
                if n in ['Selected','Selected M1']:
                    r=methods['Previous locked'][m]; delta=ll(y[te],r[te])-ll(y[te],p[te]); paired.append(dict(market=m,model=n,n=len(delta),mean_ll_gain=delta.mean(),reference_ll=ll(y[te],r[te]).mean(),candidate_ll=ll(y[te],p[te]).mean()))
                if m=='HTFT' and n in ['Selected','Selected M1','Previous locked']:
                    for j in [1,2,6,7]:
                        a=y[te]==j; s=p[te,j]; top=s>=np.quantile(s,.9); rare.append(dict(model=n,outcome=['1/1','1/X','1/2','X/1','X/X','X/2','2/1','2/X','2/2'][j],n=len(a),positives=a.sum(),average_precision=average_precision_score(a,s),roc_auc=roc_auc_score(a,s),top_n=top.sum(),top_hits=a[top].sum(),lift=a[top].mean()/a.mean()))
    for name,rows in [('summary',summaries),('coverage',audits),('diversity',diversity),('paired',paired),('rare',rare)]: pd.DataFrame(rows).to_csv(output/f'{name}.csv',index=False)
    pd.concat(predictions).to_csv(output/'predictions.csv',index=False); (output/'selection.json').write_text(json.dumps(dict(test='exploratory',families=selections),indent=2)); print('Stacking complete',len(summaries),'summary rows',len(paired),'paired comparisons')
if __name__=='__main__': main()
