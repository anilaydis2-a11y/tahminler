"""Frozen Package 2 candidates, separate prospective 14-league archive."""
import json, hashlib, math, os
from pathlib import Path
from datetime import datetime, timezone, date, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import joblib
from catboost import CatBoostClassifier, CatBoostRegressor
from scipy.stats import nbinom
from feature_engineering import load, build
from batch14 import extra
from goal_research import grid, probs
from beta4 import LABELS
import evaluation, result_lookup
A=Path('package3_archive'); D=Path('docs'); TR=ZoneInfo('Europe/Istanbul')
CODES=set('D1 D2 E0 E1 E2 F1 F2 I1 I2 N1 P1 SP1 SP2 T1'.split())
KEY=['league','date','home','away']; GOALS=['1X2','BTTS','OU1.5','OU2.5','OU3.5']; CORNERS=['CORNER8.5','CORNER9.5','CORNER10.5']
SOURCES=['package3.py','feature_engineering.py','batch14.py','goal_research.py','beta4.py','evaluation.py','result_lookup.py','.github/workflows/package3.yml']
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def features(records): return pd.DataFrame(build(records)).merge(pd.DataFrame(extra(records)),on=KEY,validate='one_to_one')
def train(records):
    hist=[r for r in records if r[4] in ('2223','2324','2425','2526')]; d=features(hist); raw=pd.DataFrame([dict(league=l,date=t.isoformat(),home=h,away=a,hg=v[0],ag=v[1],total=v[8]+v[9] if v[8] is not None and v[9] is not None else None) for l,t,h,a,s,v in hist]); d=d.merge(raw,on=KEY,validate='one_to_one'); base=[c for c in d if c.startswith('f_') and not c.startswith('f_new_')]; long=base+[c for c in d if c.startswith('f_new_') and ('decay60_' in c or 'decay90_' in c)]; assert len(base)==776 and len(long)==944
    old=d.season.isin(['2324','2425']); full=old|d.season.eq('2526'); assert d.loc[full,'date'].max()<'2026-08-01'; params=dict(iterations=250,depth=5,learning_rate=.05,thread_count=2,random_seed=42,verbose=False,allow_writing_files=False); models={}
    for m in LABELS:
        labels=LABELS[m] if len(LABELS[m])>2 else [0,1]; y=d['y_'+m].map({v:i for i,v in enumerate(labels)}); ok=old&y.notna(); model=CatBoostClassifier(**params).fit(d.loc[ok,base].astype('float32'),y[ok].astype(int)); assert list(model.classes_)==list(range(len(labels))); models['ref_'+m]=model
        if m in ('1X2','HTFT'):
            cols=long if m=='1X2' else base; ok=full&y.notna(); models[m]=CatBoostClassifier(**params).fit(d.loc[ok,cols].astype('float32'),y[ok].astype(int)); assert list(models[m].classes_)==list(range(len(labels)))
    for t in ('hg','ag','total'):
        ok=full&d[t].notna(); models[t]=CatBoostRegressor(loss_function='Poisson',**params).fit(d.loc[ok,base].astype('float32'),d.loc[ok,t])
    joblib.dump((base,long,models),A/'models.joblib',compress=3); p=dict(created=datetime.now(timezone.utc).isoformat(),training_end=d.loc[full,'date'].max(),training_rows=int(full.sum()),training_sha=hashlib.sha256(repr(hist).encode()).hexdigest(),model_sha=sha(A/'models.joblib'),sources={s:sha(s) for s in SOURCES},scope=sorted(CODES),policy='Package2 fixed BTTS 0.2, NB 0.025, HTFT M1 weight 0.9999940391390134; optimized 1X2 separate; no promotion'); (A/'protocol.json').write_text(json.dumps(p,indent=2)); return p

def predict(bundle,row):
    base,long,m=bundle; x=pd.DataFrame([row]); b=x[base].astype('float32'); ref={k:m['ref_'+k].predict_proba(b)[0] for k in LABELS}; h,a,mu=[m[k].predict(b,prediction_type='Exponent') for k in ('hg','ag','total')]; assert all(np.isfinite(v).all() and (v>0).all() for v in (h,a,mu)); q=dict(zip(GOALS,[v[0] for v in probs(grid(h,a,'BTTS',.2))])); w=.9999940391390134
    def rec(v):
        v=v.reshape(3,3); return (v/v.sum(0)*q['1X2']).ravel()
    q['HTFT']=w*rec(m['HTFT'].predict_proba(b)[0])+(1-w)*rec(ref['HTFT']); p=nbinom.sf([8,9,10],40,1/(1+.025*np.clip(mu[0],.1,40)))
    for k,v in zip(CORNERS,p): q[k]=np.array([1-v,v])
    opt={'1X2':m['1X2'].predict_proba(x[long].astype('float32'))[0]}; assert np.allclose(q['HTFT'].reshape(3,3).sum(0),q['1X2']); assert q['BTTS'][1]<=q['OU1.5'][1]+1e-12
    for ks in (GOALS[2:],CORNERS): assert all(q[a][1]>=q[b][1]-1e-12 for a,b in zip(ks,ks[1:]))
    def convert(d):
        for v in d.values(): assert np.isfinite(v).all() and (v>=0).all() and np.isclose(v.sum(),1)
        return {k:dict(zip(LABELS[k],map(float,v))) for k,v in d.items()}
    return dict(integrated=convert(q),reference=convert(ref),optimized=convert(opt))

def main():
    A.mkdir(exist_ok=True); D.mkdir(exist_ok=True); records,rejected=load(); p=json.loads((A/'protocol.json').read_text()) if (A/'protocol.json').exists() else train(records); assert p['sources']=={s:sha(s) for s in SOURCES} and p['model_sha']==sha(A/'models.joblib'); digest=sha(A/'protocol.json'); bundle=joblib.load(A/'models.joblib'); today=datetime.now(TR).date(); hist=[r for r in records if r[1]<today and r[0] in CODES]; seen={(r[0],t) for r in hist for t in r[2:4]}; pending=[]; skipped=[]; path=Path('predictions')/(str(today)+'.json'); items=json.loads(path.read_text()).values() if path.exists() else []
    for item in items:
        f=item['fixture']; l,h,a=f['league_code'],f['home'],f['away'];
        if l not in CODES: continue
        kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR); key='|'.join([l,f['date'],h,a]); dest=A/(hashlib.sha256(key.encode()).hexdigest()+'.json')
        if dest.exists() or datetime.now(timezone.utc)>=kick: continue
        if (l,h) not in seen or (l,a) not in seen: skipped.append(key); continue
        pending.append((item,kick,dest,(l,today,h,a,'2627',(0,0,None,None,None,None,None,None,None,None))))
    if pending:
        z=features(sorted(hist+[x[3] for x in pending])); z=z[z.date==str(today)].set_index(['league','home','away']);
        for item,kick,dest,dummy in pending:
            row=z.loc[(dummy[0],dummy[2],dummy[3])].to_dict(); row={k:(None if pd.isna(v) else v) for k,v in row.items() if k.startswith('f_')}; pred=predict(bundle,row); now=datetime.now(timezone.utc)
            if now>=kick: continue
            live={k.replace(' ',''):v for k,v,_ in evaluation.events(item['prediction'],dict(hg=0,ag=0,hh=0,ah=0,hc=0,ac=0)) if not k.startswith('AH')}; pred['live']=live
            with dest.open('x') as out: json.dump(dict(fixture=item['fixture'],captured=now.isoformat(),kickoff=kick.isoformat(),protocol=digest,features=row,predictions=pred),out,allow_nan=False)
    report(records,digest,skipped,rejected)

def report(records,digest,skipped,rejected):
    idx=result_lookup.load(); hist={(l,str(t),h,a):dict(zip(['hg','ag','hh','ah','hs','as','hst','ast','hc','ac'],v)) for l,t,h,a,s,v in records}; rows=[]; manifest={}; freshness={}
    for l,t,h,a,s,v in records:
        if l in CODES and s=='2627':
            for team in (h,a): freshness[l,team]=max(t,freshness.get((l,team),t))
    for path in sorted(A.glob('*.json')):
        if path.name in ('protocol.json','manifest.json'):continue
        r=json.loads(path.read_text()); manifest[path.name]=sha(path); assert r['protocol']==digest and datetime.fromisoformat(r['captured'])<datetime.fromisoformat(r['kickoff']); f=r['fixture']; key=(f['league_code'],f['date'],f['home'],f['away']); old=hist.get(key); m=result_lookup.resolve(idx,f,[old] if old else []); actual={}
        if m and datetime.now(timezone.utc)>=datetime.fromisoformat(r['kickoff'])+timedelta(hours=3):
            actual['1X2']=evaluation.outcome(m['hg'],m['ag']); actual['BTTS']='yes' if min(m['hg'],m['ag'])>0 else 'no'
            for t in (1.5,2.5,3.5):actual['OU'+str(t)]='over' if m['hg']+m['ag']>t else 'under'
            if result_lookup.half_ok(m):actual['HTFT']=evaluation.outcome(m['hh'],m['ah'])+'/'+actual['1X2']
            if result_lookup.pair([m['hc'],m['ac']]):
                for t in (8.5,9.5,10.5):actual['CORNER'+str(t)]='over' if m['hc']+m['ac']>t else 'under'
        for market in LABELS:
            y=actual.get(market); row=dict(zip(KEY,key)); row.update(market=market,actual=y or '')
            for name in ('integrated','optimized','reference','live'):
                v=r['predictions'][name].get(market); ok=y is not None and v is not None and set(v)==set(LABELS[market]); row[name+'_ll']=-math.log(max(v[y],1e-15)) if ok else None; row[name+'_correct']=int(max(v,key=v.get)==y) if ok else None; row[name+'_brier']=sum((x-(k==y))**2 for k,x in v.items())/(2 if len(v)==2 else 1) if ok else None; row[name+'_confidence']=max(v.values()) if ok else None
            rows.append(row)
    mp=A/'manifest.json'; old=json.loads(mp.read_text()) if mp.exists() else {}; assert all(manifest.get(k)==v for k,v in old.items()),'Archive modified or deleted'; mp.write_text(json.dumps(manifest,indent=2)); names=('integrated','optimized','reference','live'); d=pd.DataFrame(rows,columns=KEY+['market','actual']+[n+'_'+s for n in names for s in ('ll','correct','brier','confidence')]); d.to_csv(D/'package3.csv',index=False); summary=[]; selective=[]
    for market in LABELS:
        for candidate in ('integrated','optimized'):
            if candidate=='optimized' and market!='1X2':continue
            for ref in ('reference','live'):
                for league in ['ALL']+sorted(CODES):
                    g=d[d.market.eq(market)&(True if league=='ALL' else d.league.eq(league))].dropna(subset=[candidate+'_ll',ref+'_ll']); summary.append(dict(market=market,league=league,candidate=candidate,reference=ref,n=len(g),weeks=pd.to_datetime(g.date).dt.to_period('W').nunique(),candidate_ll=g[candidate+'_ll'].mean(),reference_ll=g[ref+'_ll'].mean(),candidate_accuracy=g[candidate+'_correct'].mean(),reference_accuracy=g[ref+'_correct'].mean(),candidate_brier=g[candidate+'_brier'].mean(),reference_brier=g[ref+'_brier'].mean()))
            g=d[d.market.eq(market)].dropna(subset=[candidate+'_ll']);
            for threshold in (.7,.8,.85,.9):
                s=g[g[candidate+'_confidence']>=threshold]; selective.append(dict(market=market,model=candidate,threshold=threshold,n=len(s),eligible=len(g),accuracy=s[candidate+'_correct'].mean()))
    s=pd.DataFrame(summary); s.to_csv(D/'package3-summary.csv',index=False); pd.DataFrame(selective).to_csv(D/'package3-selective.csv',index=False); pd.DataFrame([dict(league=l,team=t,last_date=v) for (l,t),v in sorted(freshness.items())]).to_csv(D/'package3-freshness.csv',index=False); (D/'package3-status.json').write_text(json.dumps(dict(archived=len(manifest),skipped=skipped,rejected=dict(rejected),protocol=digest),indent=2)); (D/'package3.html').write_text('<meta charset="utf-8"><h1>V4.0 Paket 3 — 14 lig paralel test</h1><p>Betimsel sonuçlar; otomatik model geçişi yok.</p><a href="package3.csv">Maçlar</a> · <a href="package3-selective.csv">Güven eşikleri</a> · <a href="package3-freshness.csv">Veri güncelliği</a>'+s[s.league=='ALL'].to_html(index=False,na_rep='—'),encoding='utf-8')
if __name__=='__main__':main()
