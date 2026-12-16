"""Pre-match HTFT research; never writes production predictions."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from scipy.optimize import minimize_scalar
KEY=['league','date','home','away']; LABELS=[a+'/'+b for a in '1X2' for b in '1X2']
def normalize(p):
    p=np.maximum(p,1e-12); return p/p.sum(1,keepdims=True)
def reconcile(p,ft):
    q=p.reshape(-1,3,3); return (q/q.sum(1,keepdims=True)*ft[:,None,:]).reshape(-1,9)
def metric(y,p):
    ok=p.argmax(1)==y; conf=p.max(1); bins=np.minimum((conf*10).astype(int),9)
    return dict(n=len(y),accuracy=ok.mean(),log_loss=-np.log(p[np.arange(len(y)),y]).mean(),brier=((p-np.eye(9)[y])**2).sum(1).mean(),ece=sum(m.mean()*abs(ok[m].mean()-conf[m].mean()) for i in range(10) if (m:=bins==i).any()))
def main():
    d=pd.read_csv('research/features.csv',dtype={'season':str}); d=d[d.y_HTFT.isin(LABELS)].sort_values('date').reset_index(drop=True); assert not d.duplicated(KEY).any()
    tr=d.season.isin(['2324','2425']); va=d.season.eq('2526'); te=d.season.eq('2627'); assert d.loc[tr,'date'].max()<d.loc[va,'date'].min() and d.loc[va,'date'].max()<d.loc[te,'date'].min()
    f=[c for c in d if c.startswith('f_') and (any(c.endswith('_'+s) for s in ['hf','ha','second_gf','second_ga','comeback','hold','gf','ga','n','elo','rest']) or c in ['f_elo_diff','f_league_goals','f_league_draw'])]; y=d.y_HTFT.map(dict(zip(LABELS,range(9)))).to_numpy(); z=d.loc[va|te,KEY+['season']].copy(); yy=y[va|te]; valid=z.season.eq('2526').to_numpy()
    def fit(mask,target):
        m=make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),LogisticRegression(C=.01,max_iter=500)); m.fit(d.loc[mask,f],target); assert list(m.classes_)==[0,1,2]; return m.predict_proba(d.loc[va|te,f])
    half=fit(tr,y[tr]//3); cond=[]
    for i in range(3):
        m=tr & (y//3==i); cond.append(fit(m,y[m]%3))
    p=normalize((half[:,:,None]*np.stack(cond,axis=1)).reshape(-1,9)); z['actual']=yy
    def attach(path,market,model,k):
        r=pd.read_csv(path,dtype={'season':str}); r=r[(r.market==market)&(r.model==model)]; m=z.merge(r[KEY+['actual','probabilities']],on=KEY,how='left',validate='one_to_one',suffixes=('','_ref')); assert m.probabilities.notna().all(); assert np.array_equal(m.actual_ref.to_numpy(),yy if k==9 else yy%3); a=np.array(m.probabilities.map(json.loads).tolist()); assert a.shape==(len(z),k) and np.isfinite(a).all() and (a>=0).all() and np.allclose(a.sum(1),1); return normalize(a)
    cat=attach('research/ml/predictions.csv','HTFT','CatBoost',9); ft=attach('research/goals/predictions.csv','1X2','Locked score',3)
    prior=np.bincount(y[tr],minlength=9)+1; prior=prior/prior.sum(); candidates={'Frequency':np.tile(prior,(len(z),1)),'Conditional transition':p,'CatBoost':cat,'Conditional M1':reconcile(p,ft),'CatBoost M1':reconcile(cat,ft)}
    def mix(w): return reconcile(w*p+(1-w)*cat,ft)
    opt=minimize_scalar(lambda w:metric(yy[valid],mix(w)[valid])['log_loss'],bounds=(0,1),method='bounded'); assert opt.success; candidates['Mixture M1']=mix(opt.x)
    scores={n:metric(yy[valid],q[valid])['log_loss'] for n,q in candidates.items()}; winner=min(scores,key=scores.get); candidates['Locked']=candidates[winner]
    rows=[]; rare=[]; frames=[]
    for n,q in candidates.items():
        assert np.isfinite(q).all() and np.allclose(q.sum(1),1) and (q>=0).all()
        for season in ['2526','2627']:
            for league in ['ALL']+sorted(z.league.unique()):
                m=z.season.eq(season).to_numpy() & (True if league=='ALL' else z.league.eq(league).to_numpy());
                if not m.any(): continue
                t=yy[m]; a=q[m]; rows.append(dict(model=n,season=season,league=league,**metric(t,a),ft_gap=np.abs(a.reshape(-1,3,3).sum(1)-ft[m]).max()))
                for j,label in enumerate(LABELS):
                    hit=t==j; chosen=a.argmax(1)==j; score=a[:,j]; cutoff=np.quantile(score,.9); top=score>=cutoff; rate=hit.mean(); rare.append(dict(model=n,season=season,league=league,label=label,n=len(t),positives=hit.sum(),predicted=chosen.sum(),correct=(hit&chosen).sum(),average_precision=average_precision_score(hit,score) if hit.any() else None,roc_auc=roc_auc_score(hit,score) if 0<hit.sum()<len(t) else None,top_n=top.sum(),top_hits=(top&hit).sum(),lift=hit[top].mean()/rate if rate else None,mean_probability=score.mean()))
        frame=z.copy(); frame['model']=n; frame['market']='HTFT'; frame['probabilities']=[json.dumps(a.tolist()) for a in q]; frames.append(frame)
    out=Path('research/htft'); out.mkdir(parents=True,exist_ok=True); pd.DataFrame(rows).to_csv(out/'summary.csv',index=False); pd.DataFrame(rare).to_csv(out/'outcomes.csv',index=False); pd.concat(frames).to_csv(out/'predictions.csv',index=False); (out/'selection.json').write_text(json.dumps(dict(winner=winner,validation_scores=scores,conditional_weight=opt.x,features=f,test='exploratory',labels=LABELS),indent=2)); print('HTFT research:',len(z),'matches; winner:',winner)
if __name__=='__main__': main()
