"""V4.0 Beta shadow experiment. Never writes existing live archives."""
import json, hashlib, math, csv, html
from pathlib import Path
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from collections import defaultdict
import numpy as np
import pandas as pd
import joblib
from catboost import CatBoostClassifier, CatBoostRegressor
from scipy.stats import poisson
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import PoissonRegressor
from feature_engineering import load, build
from goal_research import grid, probs
import evaluation, result_lookup
A=Path('beta4_archive'); D=Path('docs'); TR=ZoneInfo('Europe/Istanbul')
LABELS={'1X2':['1','X','2'],'BTTS':['no','yes'],'HTFT':[a+'/'+b for a in ['1','X','2'] for b in ['1','X','2']]}
for k in ['OU1.5','OU2.5','OU3.5','CORNER8.5','CORNER9.5','CORNER10.5']: LABELS[k]=['under','over']
SOURCES=['beta4.py','feature_engineering.py','goal_research.py','.github/workflows/beta4.yml']
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(f): return '|'.join(f[k] for k in ['league_code','date','home','away'])
def train(records):
    hist=[r for r in records if r[4] in ('2223','2324','2425') and r[1]<date(2025,8,1)]
    d=pd.DataFrame(build(hist)); cols=[c for c in d if c.startswith('f_')]; assert len(cols)==776
    raw=pd.DataFrame([dict(league=l,date=day.isoformat(),home=h,away=a,hg=v[0],ag=v[1],total=None if v[8] is None else v[8]+v[9]) for l,day,h,a,s,v in hist]); d=d.merge(raw,on=['league','date','home','away'],validate='one_to_one'); d=d[d.season.isin(['2324','2425'])]; x=d[cols].astype(float); models={}
    for m,labels in LABELS.items():
        y=d['y_'+m].map({v:i for i,v in enumerate(labels if len(labels)>2 else [0,1])}); ok=y.notna(); assert set(y[ok])==set(range(len(labels)))
        model=CatBoostClassifier(iterations=250,depth=5,learning_rate=.05,verbose=False,thread_count=2,random_seed=42,allow_writing_files=False); model.fit(x[ok],y[ok].astype(int)); models[m]=model
    gc=[c for c in cols if c.endswith(('_gf','_ga','_shots','_shots_against','_sot','_sot_against','_conversion','_sot_conversion','_elo','_rest','_n')) or c in ['f_elo_diff','f_league_goals','f_league_draw']]
    for t in ['hg','ag']:
        model=make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),PoissonRegressor(alpha=1,max_iter=300)); model.fit(x[gc],d[t]); models[t]=model
    ok=d.total.notna(); model=CatBoostRegressor(loss_function='Poisson',iterations=250,depth=5,learning_rate=.05,verbose=False,thread_count=2,random_seed=42,allow_writing_files=False); model.fit(x[ok],d.total[ok]); models['count']=model
    A.mkdir(exist_ok=True); joblib.dump((cols,gc,models),A/'models.joblib',compress=3)
    p=dict(created=datetime.now(timezone.utc).isoformat(),training_rows=len(d),training_sha=hashlib.sha256(repr(hist).encode()).hexdigest(),training_end=str(max(r[1] for r in hist)),model_sha=sha(A/'models.joblib'),sources={s:sha(s) for s in SOURCES},policy='BTTS 0.2 score grid; CatBoost HTFT M1; CatBoost count Poisson; raw CatBoost comparator; exploratory architecture; no promotion')
    (A/'protocol.json').write_text(json.dumps(p,indent=2)); return p

def predict(bundle,row):
    cols,gc,models=bundle; x=pd.DataFrame([row])[cols].astype(float); ref={m:models[m].predict_proba(x)[0] for m in LABELS}; h=models['hg'].predict(x[gc]); a=models['ag'].predict(x[gc]); q=dict(zip(['1X2','BTTS','OU1.5','OU2.5','OU3.5'],[v[0] for v in probs(grid(h,a,'BTTS',.2))])); ht=ref['HTFT'].reshape(3,3); q['HTFT']=(ht/ht.sum(0)*q['1X2']).ravel(); mu=float(models['count'].predict(x,prediction_type='Exponent')[0]); assert math.isfinite(mu) and mu>0
    for t in [8.5,9.5,10.5]:
        v=float(poisson.sf(int(t),np.clip(mu,.1,40))); q['CORNER'+str(t)]=np.array([1-v,v])
    for v in list(q.values())+list(ref.values()): assert np.isfinite(v).all() and (v>=0).all() and abs(v.sum()-1)<1e-7
    assert np.allclose(q['HTFT'].reshape(3,3).sum(0),q['1X2']); assert q['OU1.5'][1]>=q['OU2.5'][1]>=q['OU3.5'][1] and q['BTTS'][1]<=q['OU1.5'][1]; assert q['CORNER8.5'][1]>=q['CORNER9.5'][1]>=q['CORNER10.5'][1]
    return {m:dict(zip(LABELS[m],map(float,v))) for m,v in q.items()},{m:dict(zip(LABELS[m],map(float,v))) for m,v in ref.items()}

def main():
    records,_=load(); p=train(records) if not (A/'protocol.json').exists() else json.loads((A/'protocol.json').read_text()); assert p['sources']=={s:sha(s) for s in SOURCES} and p['model_sha']==sha(A/'models.joblib'); bundle=joblib.load(A/'models.joblib'); digest=sha(A/'protocol.json'); today=datetime.now(TR).date(); path=Path('predictions')/(str(today)+'.json'); items=json.loads(path.read_text()).values() if path.exists() else []; upcoming=[]; skipped=[]
    for item in items:
        f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR); dest=A/(hashlib.sha256(key(f).encode()).hexdigest()+'.json')
        if dest.exists() or datetime.now(timezone.utc)>=kick: continue
        upcoming.append((item,kick,dest))
    if upcoming:
        hist=[r for r in records if r[1]<today]; seen=defaultdict(set)
        for l,day,h,a,s,v in hist: seen[l].update([h,a])
        dummy=[]; valid=[]
        for item,kick,dest in upcoming:
            f=item['fixture']; l=f['league_code']; h=f['home']; a=f['away']
            if not {h,a}<=seen[l]: skipped.append(key(f)); continue
            dummy.append((l,today,h,a,'2627',(0,0,None,None,None,None,None,None,None,None))); valid.append((item,kick,dest))
        if dummy:
            features={(r['league'],r['home'],r['away']):r for r in build(sorted(hist+dummy)) if r['date']==str(today)}
            for item,kick,dest in valid:
                f=item['fixture']; q,ref=predict(bundle,features[f['league_code'],f['home'],f['away']]); live={m.replace(' ',''):v for m,v,_ in evaluation.events(item['prediction'],dict(hg=0,ag=0,hh=0,ah=0,hc=0,ac=0)) if not m.startswith('AH')}; now=datetime.now(timezone.utc)
                if now>=kick: continue
                with dest.open('x') as out: json.dump(dict(fixture=f,captured=now.isoformat(),kickoff=kick.isoformat(),protocol=digest,beta=q,catboost=ref,live=live,feature_sha=hashlib.sha256(json.dumps(features[f['league_code'],f['home'],f['away']],sort_keys=True).encode()).hexdigest()),out,indent=2)
    print('Unknown teams:',skipped); report(records,digest)

def report(records,digest):
    idx=result_lookup.load(); hist={(l,str(day),h,a):dict(zip(['hg','ag','hh','ah','hs','as','hst','ast','hc','ac'],v)) for l,day,h,a,s,v in records}; rows=[]
    for path in A.glob('*.json'):
        if path.name=='protocol.json':continue
        r=json.loads(path.read_text()); assert r['protocol']==digest and datetime.fromisoformat(r['captured'])<datetime.fromisoformat(r['kickoff']); f=r['fixture']; old=hist.get((f['league_code'],f['date'],f['home'],f['away'])); m=result_lookup.resolve(idx,f,[old] if old else []); actual={}
        if m:
            actual['1X2']=evaluation.outcome(m['hg'],m['ag']); actual['BTTS']='yes' if min(m['hg'],m['ag'])>0 else 'no'
            for t in [1.5,2.5,3.5]: actual['OU'+str(t)]='over' if m['hg']+m['ag']>t else 'under'
            if result_lookup.half_ok(m): actual['HTFT']=evaluation.outcome(m['hh'],m['ah'])+'/'+actual['1X2']
            if result_lookup.pair([m['hc'],m['ac']]):
                for t in [8.5,9.5,10.5]: actual['CORNER'+str(t)]='over' if m['hc']+m['ac']>t else 'under'
        for market in LABELS:
            y=actual.get(market); row=dict(league=f['league_code'],date=f['date'],home=f['home'],away=f['away'],market=market,actual=y or '')
            for name in ['beta','catboost','live']:
                v=r[name].get(market); ok=y is not None and v is not None and set(v)==set(LABELS[market]); row[name+'_ll']=-math.log(max(v[y],1e-15)) if ok else None; row[name+'_correct']=int(max(v,key=v.get)==y) if ok else None; row[name+'_brier']=sum((x-(k==y))**2 for k,x in v.items())/(2 if len(v)==2 else 1) if ok else None
            rows.append(row)
    D.mkdir(exist_ok=True); fields=['league','date','home','away','market','actual']+[n+'_'+s for n in ['beta','catboost','live'] for s in ['ll','correct','brier']]; d=pd.DataFrame(rows,columns=fields); d.to_csv(D/'beta4.csv',index=False); summary=[]
    for market in LABELS:
        for ref in ['catboost','live']:
            g=d[d.market.eq(market)].dropna(subset=['beta_ll',ref+'_ll']); summary.append(dict(market=market,reference=ref,n=len(g),beta_ll=g.beta_ll.mean(),reference_ll=g[ref+'_ll'].mean(),beta_accuracy=g.beta_correct.mean(),reference_accuracy=g[ref+'_correct'].mean(),beta_brier=g.beta_brier.mean(),reference_brier=g[ref+'_brier'].mean()))
    s=pd.DataFrame(summary); s.to_csv(D/'beta4-summary.csv',index=False); (D/'beta4.html').write_text('<meta charset="utf-8"><h1>V4.0 Beta — Paralel deney</h1><p>Otomatik geçiş yok. Sonuçlar betimsel, bağımsız üstünlük kararı yok.</p><p><a href="beta4.csv">Maç bazlı CSV</a></p>'+s.to_html(index=False,na_rep='—'),encoding='utf-8'); print('Archive market rows:',len(d))
if __name__=='__main__': main()
