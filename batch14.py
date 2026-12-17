"""Read-only combined scope, data, form and model research."""
import json, hashlib, time, argparse
from pathlib import Path
from collections import defaultdict, Counter
from itertools import groupby
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier
import feature_engineering as fe
OUT=Path('research/batch14')
KEY=['league','date','home','away']
FIELDS=['gf','ga','hf','ha','shots','shots_against','sot','sot_against','corners','corners_against']

def extra(records):
    out=[]
    for league,games in groupby(records,key=lambda r:r[0]):
        hist=defaultdict(list); lh=[]
        for day,block in groupby(games,key=lambda r:r[1]):
            block=list(block)
            for _,_,h,a,s,v in block:
                r=dict(league=league,date=day.isoformat(),home=h,away=a)
                def stats(prefix,subset,half=None):
                    r[prefix+'n']=len(subset)
                    for j,k in enumerate(FIELDS):
                        z=[(x[0],x[3][j]) for x in subset if x[3][j] is not None]
                        w=[2**(-(day-d).days/half) if half else 1 for d,_ in z]
                        r[prefix+k]=sum(t*b for t,(_,b) in zip(w,z))/sum(w) if w else None
                        r[prefix+k+'_n']=len(z)
                for p,t,venue in [('h',h,1),('a',a,0)]:
                    past=hist[t]; assert all(x[0]<day for x in past)
                    current=[x for x in past if x[1]==s]
                    r['f_new_'+p+'_last_days']=(day-past[-1][0]).days if past else None
                    stats('f_new_'+p+'_season_',current)
                    stats('f_new_'+p+'_season_venue_',[x for x in current if x[2]==venue])
                    for half in (15,30,60,90):
                        stats(f'f_new_{p}_decay{half}_',past,half)
                        stats(f'f_new_{p}_venue_decay{half}_',[x for x in past if x[2]==venue],half)
                for label,subset in [('season',[x for x in lh if x[1]==s])]+[(str(n),[x for x in lh if (day-x[0]).days<=n]) for n in (30,60,90)]:
                    for j,k in enumerate(('goals','draw','corners')):
                        z=[x[2][j] for x in subset if x[2][j] is not None]; r[f'f_new_league_{label}_{k}']=sum(z)/len(z) if z else None
                    r[f'f_new_league_{label}_n']=len(subset)
                out.append(r)
            for _,_,h,a,s,v in block:
                hist[h].append((day,s,1,v)); hist[a].append((day,s,0,tuple(v[i^1] for i in range(10))))
                lh.append((day,s,(v[0]+v[1],int(v[0]==v[1]),v[8]+v[9] if v[8] is not None else None)))
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--audit-only',action='store_true'); args=ap.parse_args(); OUT.mkdir(parents=True,exist_ok=True)
    codes={x['code'] for x in json.loads(Path('config.scope14.json').read_text())['leagues']}; allcodes={x['code'] for x in json.loads(Path('config.json').read_text())['leagues']}; assert len(codes)==14 and len(allcodes)==22 and codes<allcodes
    records,rejected=fe.load(); records=[r for r in records if r[0] in allcodes]; inventory=[]
    for (l,s),g in groupby(sorted(records,key=lambda r:(r[0],r[4])),key=lambda r:(r[0],r[4])):
        g=list(g); inventory.append(dict(league=l,season=s,active=l in codes,n=len(g),last_date=max(r[1] for r in g),**{k:sum(r[5][j] is not None for r in g) for j,k in enumerate(fe.FIELDS)}))
    pd.DataFrame(inventory).to_csv(OUT/'inventory.csv',index=False)
    teams={}
    for l,d,h,a,s,v in records:
        if l in codes and s=='2627':
            for t in (h,a): teams.setdefault((l,t),[]).append(d)
    pd.DataFrame([dict(league=l,team=t,n=len(ds),last_date=max(ds)) for (l,t),ds in sorted(teams.items())]).to_csv(OUT/'team_freshness.csv',index=False)
    protocol=dict(rejected=dict(rejected),scope=sorted(codes),train=['2324','2425'],validation='2526',exploratory='2627',source_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path('feature_engineering.py'),Path('config.json'),Path('config.scope14.json'),*sorted(Path('data').glob('*.csv'))]},policy='Research only; no promotion; 2627 previously inspected; independent category classifiers; no live changes')
    (OUT/'protocol.json').write_text(json.dumps(protocol,indent=2))
    if args.audit_only:return
    z=extra(records); cut='2025-08-01'; assert extra([r for r in records if r[1].isoformat()<cut])==[r for r in z if r['date']<cut]
    d=pd.DataFrame(fe.build(records)).merge(pd.DataFrame(z),on=KEY,validate='one_to_one'); del z
    base=[c for c in d if c.startswith('f_') and not c.startswith('f_new_')]; aug=[c for c in d if c.startswith('f_')]; assert len(base)==776
    active=d.league.isin(codes); summary=[]; preds=[]; timing=[]
    for market in fe.TARGETS:
        labels=['1','X','2'] if market=='1X2' else [a+'/'+b for a in ['1','X','2'] for b in ['1','X','2']] if market=='HTFT' else [0,1]
        y=d['y_'+market].map({v:i for i,v in enumerate(labels)}); train=d.season.isin(['2324','2425'])&y.notna()
        for name,cols,mask in [('A22',base,train),('B14',base,train&active),('C22_form',aug,train),('D14_form',aug,train&active)]:
            x=d[cols].astype('float32'); model=CatBoostClassifier(iterations=250,depth=5,learning_rate=.05,thread_count=2,random_seed=42,verbose=False,allow_writing_files=False)
            t=time.perf_counter(); model.fit(x.loc[mask],y[mask].astype(int)); timing.append(dict(market=market,model=name,n=int(mask.sum()),features=len(cols),seconds=time.perf_counter()-t)); assert list(model.classes_)==list(range(len(labels)))
            for season in ('2526','2627'):
                idx=np.flatnonzero(active&(d.season==season)&y.notna()); assert d.loc[mask,'date'].max()<d.iloc[idx].date.min(); p=model.predict_proba(x.iloc[idx]); actual=y.iloc[idx].to_numpy(int); assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1)
                loss=-np.log(np.clip(p[np.arange(len(idx)),actual],1e-15,1)); brier=((p-np.eye(len(labels))[actual])**2).sum(1)/(2 if len(labels)==2 else 1); correct=p.argmax(1)==actual
                for l in ['ALL']+sorted(codes):
                    m=np.ones(len(idx),bool) if l=='ALL' else d.iloc[idx].league.to_numpy()==l
                    if m.any():summary.append(dict(market=market,model=name,season=season,league=l,n=int(m.sum()),accuracy=correct[m].mean(),log_loss=loss[m].mean(),brier=brier[m].mean()))
                f=d.iloc[idx][KEY].copy(); f['season']=season; f['market']=market; f['model']=name; f['actual']=actual; f['probabilities']=[json.dumps(v.tolist()) for v in p]; f['loss']=loss; preds.append(f)
        print(market,'done',flush=True)
    s=pd.DataFrame(summary); s.to_csv(OUT/'summary.csv',index=False); pd.DataFrame(timing).to_csv(OUT/'timing.csv',index=False); p=pd.concat(preds); assert not p.duplicated(KEY+['market','model']).any(); p.to_csv(OUT/'predictions.csv',index=False)
    sel=s[(s.season=='2526')&(s.league=='ALL')].sort_values(['log_loss','model']).drop_duplicates('market')[['market','model']]; sel.merge(s[(s.season=='2627')&(s.league=='ALL')],on=['market','model']).to_csv(OUT/'selected.csv',index=False)
    protocol['features']=len(aug); protocol['prefix_test']='passed'; (OUT/'protocol.json').write_text(json.dumps(protocol,indent=2))
if __name__=='__main__':main()
