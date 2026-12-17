"""Read-only chronological research; no live promotion."""
import json, hashlib, argparse
from pathlib import Path
from collections import defaultdict
from itertools import groupby
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from scipy.stats import nbinom, poisson
from scipy.optimize import minimize_scalar
from sklearn.metrics import average_precision_score, roc_auc_score
import feature_engineering as fe
from batch14 import extra
OUT=Path('research/rc4_source'); KEY=['league','date','home','away']; CODES=set('T1 D1 D2 I1 I2 E0 E1 E2 SP1 SP2 F1 F2 P1 N1'.split()); LABELS=['1','X','2']; HT=[a+'/'+b for a in LABELS for b in LABELS]
def opponent(records):
    out=[]
    for l,g in groupby(records,key=lambda r:r[0]):
        elo=defaultdict(lambda:1500.); hist=defaultdict(list); prev=None
        for day,block in groupby(g,key=lambda r:r[1]):
            block=list(block); season=block[0][4]
            if prev is not None and season!=prev:
                for t in elo: elo[t]=1500+.75*(elo[t]-1500)
            prev=season; updates=[]
            for _,_,h,a,s,v in block:
                r=dict(league=l,date=day.isoformat(),home=h,away=a); eh,ea=elo[h],elo[a]; r['f_rc3_elo_diff']=eh-ea
                for side,t in [('h',h),('a',a)]:
                    r['f_rc3_'+side+'_elo']=elo[t]
                    for half in (15,30,60,90):
                        z=hist[t]; w=np.array([2**(-(day-x[0]).days/half) for x in z]); r[f'f_rc3_{side}_{half}_n']=float(w.sum())
                        for j,k in enumerate(['residual','gf','ga','opp','draw','htdraw','comeback','lostlead']):
                            ok=np.array([x[j+1] is not None for x in z],bool); r[f'f_rc3_{side}_{half}_{k}']=float(np.average([x[j+1] for x in z if x[j+1] is not None],weights=w[ok])) if ok.any() else None
                out.append(r); e=1/(1+10**((ea-eh-65)/400)); y=1 if v[0]>v[1] else .5 if v[0]==v[1] else 0; updates.append((h,a,v,eh,ea,e,y))
            for h,a,v,eh,ea,e,y in updates:
                elo[h]+=20*(y-e); elo[a]-=20*(y-e)
                for t,gf,ga,hf,ha,opp,res in [(h,v[0],v[1],v[2],v[3],ea,y-e),(a,v[1],v[0],v[3],v[2],eh,e-y)]:
                    hist[t].append((day,res,gf,ga,opp,int(gf==ga),None if hf is None else int(hf==ha),None if hf is None or hf>=ha else int(gf>ga),None if hf is None or hf<=ha else int(gf<ga)))
    return out
def ll(y,p):return -np.log(np.clip(p[np.arange(len(y)),y],1e-15,1))
def reconcile(p,ft):
    q=p.reshape(-1,3,3); return (q/np.maximum(q.sum(1,keepdims=True),1e-15)*ft[:,None,:]).reshape(-1,9)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');args=ap.parse_args();OUT.mkdir(parents=True,exist_ok=True)
    records,rejected=fe.load(); z=opponent(records); cut='2025-08-01'; assert opponent([r for r in records if r[1].isoformat()<cut])==[r for r in z if r['date']<cut]
    d=pd.DataFrame(fe.build(records)).merge(pd.DataFrame(extra(records)),on=KEY,validate='one_to_one').merge(pd.DataFrame(z),on=KEY,validate='one_to_one').sort_values('date').reset_index(drop=True)
    base=[c for c in d if c.startswith('f_') and not c.startswith(('f_new_','f_rc3_'))]; aug=base+[c for c in d if c.startswith('f_rc3_') or (c.startswith('f_new_') and ('decay60_' in c or 'decay90_' in c or '_season_' in c))]; active=d.league.isin(CODES); train=d.season.isin(['2324','2425']); full=train|d.season.eq('2526'); val=active&d.season.eq('2526'); test=active&d.season.eq('2627'); assert d.loc[train,'date'].max()<d.loc[val,'date'].min() and d.loc[full,'date'].max()<d.loc[test,'date'].min()
    if args.pilot: train=train&d.index.isin(d.index[train][-3000:]);full=full&d.index.isin(d.index[full][-4000:]);val=val&d.index.isin(d.index[val][:400]);test=test&d.index.isin(d.index[test][:400])
    params=dict(iterations=5 if args.pilot else 250,depth=5,learning_rate=.05,thread_count=2,random_seed=42,verbose=False,allow_writing_files=False)
    raw=pd.DataFrame([dict(league=l,date=t.isoformat(),home=h,away=a,total=None if v[8] is None else v[8]+v[9]) for l,t,h,a,s,v in records]);d=d.merge(raw,on=KEY,validate='one_to_one',sort=False)
    pred={}; ys={}; ids={}; selection={}; rows=[]; rare=[]; frames=[]; paired=[]
    def fit(y,mask,idx,cols,reg=False):
        ok=mask&y.notna(); model=CatBoostRegressor(loss_function='Poisson',**params) if reg else CatBoostClassifier(**params); model.fit(d.loc[ok,cols].astype('float32'),y[ok] if reg else y[ok].astype(int)); x=d.loc[idx,cols].astype('float32'); return model.predict(x,prediction_type='Exponent') if reg else model.predict_proba(x)
    for m in fe.TARGETS:
        labels=LABELS if m=='1X2' else HT if m=='HTFT' else [0,1]; y=d['y_'+m].map({v:i for i,v in enumerate(labels)}); idx=[d.index[k&y.notna()] for k in (val,test)]; ids[m]=idx; ys[m]=[y.loc[i].to_numpy(int) for i in idx]; p={}
        for name,cols in [('Base',base),('Form',aug)]:p[name]=[fit(y,k,i,cols) for k,i in zip((train,full),idx)]
        if m=='1X2':
            q=[]
            for k,i,b in zip((train,full),idx,p['Form']):
                draw=fit(y.eq(1).astype(float).where(y.notna()),k,i,aug)[:,1]; v=b.copy(); v[:,[0,2]]=b[:,[0,2]]/b[:,[0,2]].sum(1,keepdims=True)*(1-draw[:,None]);v[:,1]=draw;q.append(v)
            p['Draw specialist']=q
        if m=='HTFT':
            q=[]; r=[]
            for k,i,b in zip((train,full),idx,p['Form']):
                h=fit(np.floor(y/3),k,i,aug); parts=[fit(y%3,k&(np.floor(y/3)==j),i,aug) for j in range(3)];q.append(np.concatenate([h[:,j,None]*parts[j] for j in range(3)],axis=1));v=b.copy()
                for j in (1,3,5,7,2,6):v[:,j]=fit(y.eq(j).astype(float).where(y.notna()),k,i,aug)[:,1]
                r.append(v/v.sum(1,keepdims=True))
            p['Conditional half']=q;p['Rare specialists']=r
        pred[m]=p
    # Shared count distributions, identical sample for three corner thresholds.
    cm=fe.TARGETS[-3:]; idx=ids[cm[0]]; assert all(ids[m][j].equals(idx[j]) for m in cm for j in (0,1)); mu=[np.clip(fit(d.total,k,i,aug,True),.1,40) for k,i in zip((train,full),idx)]
    for alpha in (0,.025,.05,.1,.2):
        for j,m in enumerate(cm):
            pp=[poisson.sf(8+j,u) if alpha==0 else nbinom.sf(8+j,1/alpha,1/(1+alpha*u)) for u in mu];pred[m][f'Count {alpha}']=[np.column_stack([1-v,v]) for v in pp]
    # Select corner family jointly to preserve monotonicity for count candidates.
    corner_names=[n for n in pred[cm[0]] if n.startswith('Count')]; corner_best=min(corner_names,key=lambda n:np.mean([ll(ys[m][0],pred[m][n][0]).mean() for m in cm]))
    for m,p in pred.items():
        y=ys[m][0]; candidates=list(p); best=min(candidates,key=lambda n:ll(y,p[n][0]).mean()); selection[m]=best
        if m in cm: best=corner_best;selection[m]=best
        a,b=p['Base'],p[best]; w=float(minimize_scalar(lambda w:ll(y,w*b[0]+(1-w)*a[0]).mean(),bounds=(0,1),method='bounded').x);p['Selected']=b;p['Blend']=[w*v+(1-w)*u for u,v in zip(a,b)];selection[m]={'candidate':best,'blend_weight':w}
    for j in (0,1):
        ft=pd.DataFrame(pred['1X2']['Selected'][j],index=ids['1X2'][j]).loc[ids['HTFT'][j]].to_numpy();pred['HTFT'].setdefault('Reconciled',[]).append(reconcile(pred['HTFT']['Selected'][j],ft))
    rng=np.random.default_rng(42)
    for m,p in pred.items():
        for name,ps in p.items():
            for j,prob in enumerate(ps):
                y=ys[m][j]; ix=ids[m][j]; assert np.isfinite(prob).all() and (prob>=0).all() and np.allclose(prob.sum(1),1); loss=ll(y,prob); conf=prob.max(1); correct=prob.argmax(1)==y
                for league in ['ALL']+sorted(CODES):
                    mask=np.ones(len(y),bool) if league=='ALL' else d.loc[ix,'league'].to_numpy()==league
                    if mask.any():rows.append(dict(market=m,model=name,season=['2526','2627'][j],league=league,n=int(mask.sum()),accuracy=correct[mask].mean(),log_loss=loss[mask].mean(),brier=((prob[mask]-np.eye(prob.shape[1])[y[mask]])**2).sum(1).mean()/(2 if prob.shape[1]==2 else 1)))
                f=d.loc[ix,KEY].copy();f['season']=[2526,2627][j];f['market']=m;f['model']=name;f['actual']=y;f['probabilities']=[json.dumps(v.tolist()) for v in prob];frames.append(f)
                if j==1:
                    for threshold in (.7,.8,.85,.9):
                        ok=conf>=threshold;rare.append(dict(market=m,model=name,outcome='top',threshold=threshold,n=int(ok.sum()),hits=int(correct[ok].sum())))
                    for c in ([1] if m=='1X2' else [1,2,6,7] if m=='HTFT' else []):
                        top=np.argsort(-prob[:,c],kind='stable')[:max(1,len(y)//10)]; target=y==c;rare.append(dict(market=m,model=name,outcome=str(c),threshold='top10%',n=len(top),hits=int(target[top].sum()),prevalence=target.mean(),ap=average_precision_score(target,prob[:,c]),auc=roc_auc_score(target,prob[:,c]) if len(set(target))==2 else None))
                    if name in ('Selected','Blend','Reconciled'):
                        diff=ll(y,p['Base'][1])-loss; weeks=pd.to_datetime(d.loc[ix,'date']).dt.to_period('W').astype(str).to_numpy(); groups=[diff[weeks==w] for w in sorted(set(weeks))]; n=len(groups); sums=np.array([g.sum() for g in groups]); sizes=np.array([len(g) for g in groups]); mean=diff.mean(); lo=hi=pval=None
                        if n>=8 and len(y)>=100:
                            draw=rng.integers(0,n,(10000,n)); boot=sums[draw].sum(1)/sizes[draw].sum(1);lo,hi=np.quantile(boot,[.025,.975]);pval=1. if np.max(np.abs(diff))<1e-12 else (1+np.sum(np.abs(boot-mean)>=abs(mean)))/10001
                        paired.append(dict(market=m,model=name,n=len(y),weeks=n,gain=mean,lo=lo,hi=hi,p=pval))
    p=pd.DataFrame(paired); ok=p.p.notna(); order=p.loc[ok].sort_values('p').index;p.loc[order,'holm']=np.minimum(1,np.maximum.accumulate(p.loc[order,'p'].to_numpy()*np.arange(len(order),0,-1))) if len(order) else []
    for name,table in [('summary',pd.DataFrame(rows)),('rare',pd.DataFrame(rare)),('paired',p),('predictions',pd.concat(frames))]:table.to_csv(OUT/(name+'.csv'),index=False)
    (OUT/'protocol.json').write_text(json.dumps(dict(pilot=args.pilot,selection=selection,features=len(aug),rejected=dict(rejected),prefix_test='passed',test='2627 exploratory, previously inspected',source_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path('feature_engineering.py'),Path('batch14.py'),*sorted(Path('data').glob('*.csv'))]}),indent=2))
if __name__=='__main__':main()
