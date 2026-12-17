"""Separate frozen postprocessing experiment; never modifies package3 or main."""
import json, hashlib, html, math
from pathlib import Path
from datetime import datetime, timezone, timedelta
import numpy as np
import pandas as pd
from scipy.special import softmax
from scipy.optimize import minimize_scalar
from sklearn.metrics import average_precision_score
CODES=set('D1 D2 E0 E1 E2 F1 F2 I1 I2 N1 P1 SP1 SP2 T1'.split())
LABELS={'1X2':['1','X','2'],'HTFT':[a+'/'+b for a in '1X2' for b in '1X2'],'BTTS':['no','yes']}
for k in ['OU1.5','OU2.5','OU3.5','CORNER8.5','CORNER9.5','CORNER10.5']: LABELS[k]=['under','over']
KEY=['league','date','home','away']; A=Path('package4_archive'); D=Path('docs')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def loss(y,p):return -np.log(np.maximum(p[np.arange(len(y)),y],1e-15))
def transform(p,t):return softmax(np.log(np.maximum(p,1e-15))/t,axis=-1)
def adjust(q,o,league,c):
    q={k:np.array(v,float) for k,v in q.items()}; o=np.array(o,float)
    for k in q: q[k]=transform(q[k],c['temperature'].get(k,1))
    w=c['weights'].get(league,c['weight']); q['1X2']=(1-w)*q['1X2']+w*transform(o,c['opt_temperature'])
    for keys in [['OU1.5','OU2.5','OU3.5'],['CORNER8.5','CORNER9.5','CORNER10.5']]:
        for a,b in zip(keys,keys[1:]):
            v=min(q[a][1],q[b][1]); q[b]=np.array([1-v,v])
    v=min(q['BTTS'][1],q['OU1.5'][1]); q['BTTS']=np.array([1-v,v]); h=q['HTFT'].reshape(3,3); q['HTFT']=(h/h.sum(0)*q['1X2']).ravel()
    assert all(np.isfinite(v).all() and (v>=0).all() and np.isclose(v.sum(),1) for v in q.values())
    return q

def fit(path):
    d=pd.read_csv(path,dtype={'season':str}); d=d[d.model.isin(['Integrated','Selected classifier'])]; assert not d.duplicated(KEY+['market','model']).any(); d['p']=d.probabilities.map(json.loads)
    base=d[d.model.eq('Integrated')]; opt=d[(d.model.eq('Selected classifier'))&d.market.eq('1X2')].set_index(KEY); days=sorted(base[base.season.eq('2526')].date.unique()); cut=days[len(days)//2]; fit=base[base.season.eq('2526')&base.date.lt(cut)]; tune=base[base.season.eq('2526')&base.date.ge(cut)]
    def temp(y,p):return float(minimize_scalar(lambda t:loss(y,transform(p,t)).mean(),bounds=(.6,1.6),method='bounded').x)
    c={'temperature':{},'weights':{},'weight':0.,'opt_temperature':1.}
    for m,g in fit.groupby('market'):c['temperature'][m]=temp(g.actual.to_numpy(int),np.stack(g.p))
    g=fit[fit.market.eq('1X2')]; z=opt.loc[pd.MultiIndex.from_frame(g[KEY])]; y=g.actual.to_numpy(int); assert np.array_equal(y,z.actual); p=transform(np.stack(g.p),c['temperature']['1X2']); c['opt_temperature']=temp(y,np.stack(z.p)); o=transform(np.stack(z.p),c['opt_temperature']); w=lambda y,p,o:float(minimize_scalar(lambda w:loss(y,(1-w)*p+w*o).mean(),bounds=(0,1),method='bounded').x); c['weight']=w(y,p,o)
    for l in CODES:
        ix=g.league.to_numpy()==l; n=ix.sum()
        if n>=100:c['weights'][l]=(n*w(y[ix],p[ix],o[ix])+200*c['weight'])/(n+200)
    raw={'temperature':{},'weights':{},'weight':0.,'opt_temperature':1.}; global_c={**c,'weights':{}}; candidates={'raw':raw,'global':global_c,'league':c}
    def evaluate(frame,c):
        rows=[]
        for key,g in frame.groupby(KEY,sort=False):
            if set(g.market)!=set(LABELS):continue
            q=dict(zip(g.market,g.p)); o=opt.loc[key]; assert int(o.actual)==int(g[g.market.eq('1X2')].actual.iloc[0]); pred=adjust(q,o.p,key[0],c)
            for r in g.itertuples():rows.append((*key,r.market,int(r.actual),pred[r.market]))
        return pd.DataFrame(rows,columns=KEY+['market','actual','p'])
    def score(z):return np.mean([loss(g.actual.to_numpy(),np.stack(g.p)).mean() for _,g in z.groupby('market')])
    scores={k:score(evaluate(tune,v)) for k,v in candidates.items()}; winner=min(scores,key=scores.get); chosen=candidates[winner]; results=[]; rare=[]
    for name,v in candidates.items():
        z=evaluate(base[base.season.eq('2627')],v)
        for m,g in z.groupby('market'):
            p=np.stack(g.p); y=g.actual.to_numpy(); results.append(dict(model=name,market=m,n=len(y),ll=loss(y,p).mean(),accuracy=(p.argmax(1)==y).mean(),brier=np.mean(np.sum((p-np.eye(p.shape[1])[y])**2,1))/(2 if p.shape[1]==2 else 1)))
            if m in ('1X2','HTFT'):
                for j,label in enumerate(LABELS[m]):
                    hit=y==j; top=np.argsort(-p[:,j])[:len(y)//10]; rare.append(dict(model=name,market=m,label=label,actual=int(hit.sum()),ap=average_precision_score(hit,p[:,j]),top_hits=int(hit[top].sum()),top_n=len(top)))
    pd.DataFrame(results).to_csv('package4-backtest.csv',index=False); pd.DataFrame(rare).to_csv('package4-rare.csv',index=False); Path('package4-policy.json').write_text(json.dumps(dict(policy=chosen,winner=winner,tune_scores=scores,cut=cut,source_sha=sha(path),note='2526 predictions already used for Package2 selection; 2627 exploratory; no independent claim'),indent=2))

def run():
    A.mkdir(exist_ok=True); D.mkdir(exist_ok=True); policy=json.loads(Path('package4-policy.json').read_text()); p3=Path('package3_archive'); protocol=p3/'protocol.json'; assert protocol.exists(); pp=json.loads(protocol.read_text()); assert pp['model_sha']==sha(p3/'models.joblib'); assert all(sha(k)==v for k,v in pp['sources'].items()); digest=sha(protocol); frozen={'source':sha(__file__),'policy':sha('package4-policy.json'),'parent':digest}; fp=A/'protocol.json'; now=datetime.now(timezone.utc)
    if not fp.exists():fp.write_text(json.dumps({**frozen,'created':now.isoformat()},indent=2))
    lock=json.loads(fp.read_text()); assert all(lock[k]==v for k,v in frozen.items()); manifest=A/'manifest.json'; old=json.loads(manifest.read_text()) if manifest.exists() else {}; assert all((A/k).exists() and sha(A/k)==v for k,v in old.items()); diagnostics=[]; today=now.astimezone(__import__('zoneinfo').ZoneInfo('Europe/Istanbul')).date(); cards=[]
    path=Path('predictions')/(str(today)+'.json')
    for item in (json.loads(path.read_text()).values() if path.exists() else []):
        f=item['fixture']; reason='outside_scope' if f['league_code'] not in CODES else 'in_scope'; diagnostics.append({**f,'reason':reason})
        if reason=='in_scope':cards.append(f)
    for path in p3.glob('*.json'):
        if path.name in ('manifest.json','protocol.json'):continue
        r=json.loads(path.read_text()); assert r['protocol']==digest; kick=datetime.fromisoformat(r['kickoff']); captured=datetime.fromisoformat(r['captured']); assert captured<kick; dest=A/path.name
        if dest.exists() or now>=kick or captured<datetime.fromisoformat(lock['created']):continue
        q={m:[r['predictions']['integrated'][m][k] for k in labels] for m,labels in LABELS.items()}; o=[r['predictions']['optimized']['1X2'][k] for k in LABELS['1X2']]; pred=adjust(q,o,r['fixture']['league_code'],policy['policy']); stamp=datetime.now(timezone.utc)
        if stamp>=kick:continue
        with dest.open('x') as out:json.dump(dict(fixture=r['fixture'],captured=stamp.isoformat(),kickoff=r['kickoff'],parent_sha=sha(path),predictions={m:dict(zip(LABELS[m],map(float,v))) for m,v in pred.items()}),out,allow_nan=False)
    files=[p for p in A.glob('*.json') if p.name not in ('protocol.json','manifest.json')]; manifest.write_text(json.dumps({p.name:sha(p) for p in files},indent=2)); pd.DataFrame(diagnostics).to_csv(D/'package4-fixtures.csv',index=False)
    results=pd.read_csv(D/'package3.csv',dtype=str); rows=[]
    for path in files:
        r=json.loads(path.read_text()); assert sha(p3/path.name)==r['parent_sha']; f=r['fixture']; g=results[(results.league==f['league_code'])&(results.date==f['date'])&(results.home==f['home'])&(results.away==f['away'])]; assert not g.market.duplicated().any()
        for row in g.itertuples():
            if row.actual not in LABELS[row.market]:continue
            p=r['predictions'][row.market]; rows.append(dict(league=row.league,date=row.date,market=row.market,actual=row.actual,ll=-math.log(max(p[row.actual],1e-15)),reference_ll=float(row.integrated_ll),correct=int(max(p,key=p.get)==row.actual),confidence=max(p.values())))
    z=pd.DataFrame(rows,columns=['league','date','market','actual','ll','reference_ll','correct','confidence']); z.to_csv(D/'package4-results.csv',index=False); summaries=[]
    for m,g in z.groupby('market'):
        for t in [0,.7,.8,.85,.9]:
            s=g[g.confidence>=t]; summaries.append(dict(market=m,threshold=t,n=len(s),accuracy=s.correct.mean(),ll=s.ll.mean(),reference_ll=s.reference_ll.mean()))
    s=pd.DataFrame(summaries,columns=['market','threshold','n','accuracy','ll','reference_ll']); s.to_csv(D/'package4-summary.csv',index=False); esc=html.escape; body=''.join('<li>'+esc(f['home']+' – '+f['away']+' | '+f['time'])+'</li>' for f in cards); (D/'package4.html').write_text('<!doctype html><meta charset=utf-8><title>V4.0 Paket 4</title><h1>14 lig – paralel deney</h1><p>Canlı ana motor değişmedi. Aday: '+esc(policy['winner'])+'</p><p>Arşiv: '+str(len(files))+' maç; sonuçlanan kategori: '+str(len(z))+'</p><ul>'+body+'</ul>'+s.to_html(index=False)+'<p><a href="package3.html">Paket 3</a> · <a href="index.html">Ana sayfa</a></p>'); print('Package4:',len(files),len(z),len(cards))
if __name__=='__main__':
    import sys
    fit(sys.argv[2]) if len(sys.argv)>2 and sys.argv[1]=='fit' else run()
