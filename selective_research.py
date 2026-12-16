"""Exploratory selective prediction; fixed base models, no live changes."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
KEY=['league','date','home','away','season']
MARKETS=['1X2','BTTS','OU1.5','OU2.5','OU3.5','HTFT','CORNER8.5','CORNER9.5','CORNER10.5']
TH=[.5,.6,.7,.8,.85,.9,.95]
def main():
 out=Path('research/selective');out.mkdir(parents=True,exist_ok=True)
 sources={s:pd.read_csv(f'research/{s}/predictions.csv',dtype={'season':str}) for s in ['ml','goals','htft','corners']}
 def get(s,m,n):
  d=sources[s];d=d[(d.market==m)&(d.model==n)].set_index(KEY).sort_index();assert len(d) and d.index.is_unique,(s,m,n);return d
 rows=[]; policies=[]; detail=[]; intervals=[]; outcomes=[]; rng=np.random.default_rng(397)
 for m in MARKETS:
  src,base,ref=('htft','CatBoost','Locked') if m=='HTFT' else ('corners','CatBoost count','Locked') if m.startswith('CORNER') else ('goals','BTTS 0.2','Locked score')
  g=get(src,m,base);r=get(src,m,ref); peers=[get('ml',m,n) for n in ['CatBoost','LightGBM','XGBoost'] if not(m=='HTFT' and n=='CatBoost')];keys=g.index
  for d in [r]+peers:keys=keys.intersection(d.index)
  meta=keys.to_frame(index=False);y=g.loc[keys,'actual'].to_numpy(int)
  def arr(d):
   d=d.loc[keys];assert np.array_equal(y,d.actual.to_numpy(int));p=np.array(d.probabilities.map(json.loads).tolist());assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1,atol=1e-6);return p
  p=arr(g);rp=arr(r);a=np.stack([arr(d) for d in peers]); pred=p.argmax(1);c=p.max(1);hit=pred==y;agree=(a.argmax(2)==pred).mean(0);spread=a[:,np.arange(len(y)),pred].std(0);va=meta.season.eq('2526').to_numpy();te=meta.season.eq('2627').to_numpy();assert va.any() and te.any() and meta.date[va].max()<meta.date[te].min()
  # Historical outcome frequency estimated only on validation; descriptive baseline for test.
  freq=np.bincount(y[va],minlength=p.shape[1])+1;freq=freq/freq.sum();baseline=np.tile(freq,(len(y),1))
  for l in meta.league.unique():
   ix=meta.league.eq(l).to_numpy();counts=np.bincount(y[va&ix],minlength=p.shape[1]);baseline[ix]=(counts+20*freq)/(counts.sum()+20)
  b=baseline[np.arange(len(y)),pred];week=pd.to_datetime(meta.date).dt.to_period('W').astype(str).to_numpy()
  def stats(mask,confidence=c,hits=hit,expected=b):
   n=int(mask.sum());return dict(n=n,correct=int(hits[mask].sum()),accuracy=float(hits[mask].mean()) if n else np.nan,confidence=float(confidence[mask].mean()) if n else np.nan,baseline=float(expected[mask].mean()) if n else np.nan)
  # Fixed policy grid; choose greatest validation coverage subject to >=75% observed accuracy, >=100 selections.
  candidates=[]
  for t in TH:
   for ag in [0,2/3,1]:
    mask=(c>=t)&(agree>=ag);s=stats(va&mask);candidates.append((t,ag,mask,s));policies.append(dict(market=m,threshold=t,agreement=ag,**s))
  eligible=[v for v in candidates if v[3]['n']>=100 and v[3]['accuracy']>=.75];winner=max(eligible,key=lambda v:(v[3]['n'],v[3]['accuracy'])) if eligible else None
  masks=[(f'confidence_{t}',c>=t) for t in TH]+[('locked',winner[2] if winner else np.zeros(len(y),bool))]
  for name,mask in masks:
   for league in ['ALL']+sorted(meta.league.unique()):
    ix=te if league=='ALL' else te&meta.league.eq(league).to_numpy();s=stats(ix&mask);rows.append(dict(market=m,policy=name,league=league,total=int(ix.sum()),coverage=s['n']/ix.sum() if ix.any() else np.nan,**s))
   ix=te&mask;weeks=np.unique(week[ix]);n=ix.sum();lo=hi=np.nan
   if n>=100 and len(weeks)>=8:
    counts=np.array([sum(ix&(week==w)) for w in weeks]);hits=np.array([sum(ix&(week==w)&hit) for w in weeks]);draw=rng.integers(0,len(weeks),(10000,len(weeks)));rates=hits[draw].sum(1)/counts[draw].sum(1);lo,hi=np.quantile(rates,[.025,.975])
   intervals.append(dict(market=m,policy=name,n=int(n),weeks=len(weeks),lower=lo,upper=hi))
  for j in range(p.shape[1]):
   for t in TH:
    ix=te&(p[:,j]>=t);outcomes.append(dict(market=m,outcome_index=j,threshold=t,**stats(ix,p[:,j],y==j,baseline[:,j])))
  for t in TH:
   ix=te&(rp.max(1)>=t);s=stats(ix,rp.max(1),rp.argmax(1)==y,baseline[np.arange(len(y)),rp.argmax(1)]);rows.append(dict(market=m,policy=f'previous_{t}',league='ALL',total=int(te.sum()),coverage=s['n']/te.sum(),**s))
  f=meta.loc[te].copy();f['market']=m;f['actual']=y[te];f['predicted']=pred[te];f['confidence']=c[te];f['agreement']=agree[te];f['spread']=spread[te];f['baseline']=b[te];f['locked']=masks[-1][1][te];detail.append(f)
  print(m,'locked',None if winner is None else (winner[0],winner[1]),'test',stats(te&masks[-1][1]),flush=True)
  policies.append(dict(market=m,threshold=winner[0] if winner else None,agreement=winner[1] if winner else None,selected=True,**(winner[3] if winner else stats(np.zeros(len(y),bool)))))
 for name,data in [('thresholds',rows),('policies',policies),('intervals',intervals),('outcomes',outcomes)]:pd.DataFrame(data).to_csv(out/f'{name}.csv',index=False)
 pd.concat(detail).to_csv(out/'predictions.csv',index=False)
 (out/'protocol.json').write_text(json.dumps(dict(test='exploratory 2627',selection='2526 only; >=100 selections, >=75% accuracy; maximize coverage',thresholds=TH,bootstrap='10000 calendar-week draws; per market; nominal intervals',baseline='2526 league outcome frequency shrunk by 20 global observations',warning='previous locked models evaluated descriptively only; no live promotion'),indent=2))
if __name__=='__main__':main()
