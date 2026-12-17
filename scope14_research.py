"""Read-only research; never invoke main.py or modify frozen experiments."""
import argparse, json, hashlib, time
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
import feature_engineering as fe

OUT=Path('research/scope14')
KEY=['league','date','home','away']

def metrics(y,p):
    assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1)
    return dict(n=len(y),accuracy=float((p.argmax(1)==y).mean()),log_loss=float(-np.log(np.clip(p[np.arange(len(y)),y],1e-15,1)).mean()),brier=float(((p-np.eye(p.shape[1])[y])**2).sum(1).mean()/(2 if p.shape[1]==2 else 1)))

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--inventory-only',action='store_true'); args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    cfg=json.loads(Path('config.json').read_text()); scope=json.loads(Path('config.scope14.json').read_text()); codes={x['code'] for x in scope['leagues']}; allcodes={x['code'] for x in cfg['leagues']}
    assert len(codes)==14 and len(allcodes)==22 and codes<allcodes
    records,rejected=fe.load(); records=[r for r in records if r[0] in allcodes]; target=[r for r in records if r[0] in codes]
    inventory=[]
    for l in sorted(allcodes):
        for s in cfg['seasons']:
            g=[r for r in records if r[0]==l and r[4]==s]; inventory.append(dict(league=l,season=s,active=l in codes,n=len(g),ht=sum(r[5][2] is not None for r in g),corners=sum(r[5][8] is not None for r in g),shots=sum(r[5][4] is not None for r in g),last_date=max((r[1].isoformat() for r in g),default='')))
    pd.DataFrame(inventory).to_csv(OUT/'inventory.csv',index=False)
    protocol=dict(scope=sorted(codes),excluded=sorted(allcodes-codes),rows22=len(records),rows14=len(target),rejected=dict(rejected),seasons14=dict(Counter(r[4] for r in target)),train=['2324','2425'],validation='2526',exploratory='2627',warmup='2223',iterations=250,source_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path('config.json'),Path('config.scope14.json'),Path('feature_engineering.py'),Path(__file__),*sorted(Path('data').glob('*.csv'))]},inventory_only=args.inventory_only)
    (OUT/'protocol.json').write_text(json.dumps(protocol,indent=2)); print(json.dumps({k:v for k,v in protocol.items() if k!='source_hashes'}),flush=True)
    if args.inventory_only:return
    t=time.perf_counter(); rows=fe.build(records); d=pd.DataFrame(rows); del rows; protocol['feature_seconds22']=time.perf_counter()-t
    assert not d.duplicated(KEY).any(); cols=[c for c in d if c.startswith('f_')]; assert len(cols)==776
    x=d[cols].astype('float32'); active=d.league.isin(codes); summary=[]; timing=[]; preds=[]
    for market in fe.TARGETS:
        labels=['1','X','2'] if market=='1X2' else [a+'/'+b for a in ['1','X','2'] for b in ['1','X','2']] if market=='HTFT' else [0,1]
        y=d['y_'+market].map({v:i for i,v in enumerate(labels)})
        train=d.season.isin(['2324','2425']) & y.notna(); valid=active & (d.season=='2526') & y.notna(); test=active & (d.season=='2627') & y.notna()
        assert d.loc[train,'date'].max()<d.loc[valid,'date'].min() and d.loc[valid,'date'].max()<d.loc[test,'date'].min()
        for name,mask in [('A22',train),('B14',train&active)]:
            yt=y[mask].astype(int); assert set(yt)==set(range(len(labels)))
            model=CatBoostClassifier(iterations=250,depth=5,learning_rate=.05,thread_count=2,random_seed=42,verbose=False,allow_writing_files=False)
            t=time.perf_counter(); model.fit(x.loc[mask],yt); elapsed=time.perf_counter()-t; assert list(model.classes_)==list(range(len(labels)))
            timing.append(dict(market=market,model=name,train_n=int(mask.sum()),fit_seconds=elapsed))
            for season,ev in [('2526',valid),('2627',test)]:
                idx=np.flatnonzero(ev); p=model.predict_proba(x.iloc[idx]); actual=y.iloc[idx].to_numpy(int); leagues=d.league.iloc[idx].to_numpy()
                for league in ['ALL']+sorted(codes):
                    m=np.ones(len(idx),bool) if league=='ALL' else leagues==league
                    if m.any():summary.append(dict(market=market,model=name,season=season,league=league,**metrics(actual[m],p[m])))
                frame=d.iloc[idx][KEY].copy(); frame['season']=season; frame['market']=market; frame['model']=name; frame['actual']=actual; frame['probabilities']=[json.dumps(v.tolist()) for v in p]; preds.append(frame)
        print(market,'done',flush=True)
    s=pd.DataFrame(summary); s.to_csv(OUT/'summary.csv',index=False); pd.DataFrame(timing).to_csv(OUT/'timing.csv',index=False); pd.concat(preds).to_csv(OUT/'predictions.csv',index=False)
    a=s[s.model=='A22'].drop(columns='model'); b=s[s.model=='B14'].drop(columns='model'); paired=a.merge(b,on=['market','season','league'],suffixes=('_22','_14'),validate='one_to_one'); assert (paired.n_22==paired.n_14).all(); paired['log_loss_gain14']=paired.log_loss_22-paired.log_loss_14; paired.to_csv(OUT/'paired.csv',index=False)
    protocol['policy']='Research only; 2627 previously inspected; no promotion; no live changes; independent classifiers not coherent joint distributions.'; (OUT/'protocol.json').write_text(json.dumps(protocol,indent=2))
if __name__=='__main__':main()
