import result_lookup as rl
import csv, json, glob, html
from datetime import datetime
from collections import defaultdict
import markets, evaluation

def run(cfg,data='data',archive='selector_predictions'):
    live=rl.load(); results=defaultdict(list)
    for lg in cfg['leagues']:
        for m in markets.load_history(data,lg['code']): results[(lg['code'],m['home'],m['away'],m['date'])].append(m)
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    seen=set(); counts=defaultdict(int)
    for path in sorted(glob.glob(archive+'/*.json')):
        for key,item in json.load(open(path,encoding='utf-8')).items():
            if key in seen: continue
            seen.add(key); f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR); captured=datetime.fromisoformat(item['captured_at'])
            if captured.tzinfo is None or captured>=kick: counts['invalid']+=1; continue
            ms=results[(f['league_code'],f['home'],f['away'],kick.astimezone(markets.UK).date())]
            m=rl.resolve(live,f,ms)
            if kick>=datetime.now(markets.TR) or m is None: counts['pending']+=1; continue
            counts['matched']+=1
            for market,r in item['live_selector'].items():
                y=evaluation.outcome(m['hg'],m['ag']) if market=='1X2' else ('over' if m['hg']+m['ag']>2.5 else 'under')
                if r['model']=='Poisson': continue
                for league in ('ALL',f['league_code']):
                    for model,p in [('Poisson',r['baseline']),('Selector',r['probabilities'])]: evaluation.add(acc,(league,market,model),p,y)
    return counts,[dict(league=k[0],market=k[1],model=k[2],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0]) for k,a in sorted(acc.items())]

if __name__=='__main__':
    counts,rows=run(json.load(open('config.json')))
    with open('docs/selector-live.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['league','market','model','n','accuracy','log_loss','brier']); w.writeheader(); w.writerows(rows)
    with open('docs/selector-live.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:20px}td,th{padding:8px;border-bottom:1px solid #ddd}</style><a href="index.html">Günlük rapor</a><h1>V3.3.1 Canlı model karşılaştırması</h1><p>Yalnızca maç öncesi kaydedilmiş, alternatif model üretilen eşit örneklem. Düşük Log Loss ve Brier daha iyi.</p><p>'+html.escape(str(dict(counts)))+'</p><a href="selector-live.csv" download>CSV indir</a><table><tr><th>Lig</th><th>Pazar</th><th>Model</th><th>N</th><th>İsabet</th><th>Log Loss</th><th>Brier</th></tr>')
        for r in rows: f.write('<tr>'+''.join('<td>'+html.escape(f'{v:.4f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>')
        f.write('</table>')
