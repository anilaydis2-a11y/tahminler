"""V3.5.1 shadow forecasts and matched prospective evaluation."""
import result_lookup as rl
import csv, json, math, html
from pathlib import Path
from collections import defaultdict
from datetime import datetime
import markets, htft, corners, evaluation

def attach(items,data,today):
    cache={}
    for item in items:
        fx=item['fixture']; code=fx['league_code']; p=item['prediction']; out={}; notes=[]
        if code not in cache:
            history=[m for m in markets.load_history(data,code) if m['date']<today]
            # Match experimental monthly fit schedule, using no current-month results.
            cutoff=today.replace(day=1)
            past=[m for m in history if m['date']<cutoff]
            cache[code]=(history,htft.fit(past,cutoff),corners.fit([m for m in past if corners.valid(m)],cutoff))
        history,h,c=cache[code]
        def eligible(teams):
            return min(teams.get(('h',fx['home']),[0])[-1],teams.get(('a',fx['away']),[0])[-1])>=5
        def add(key,name,base,alt):
            if set(base)==set(alt) and all(math.isfinite(v) and 0<=v<=1 for v in alt.values()) and abs(sum(alt.values())-1)<1e-8:
                out[key]={'model':name,'baseline':base,'probabilities':alt}
        if h and eligible(h[1]): add('HTFT','Half Rates',p['htft'],htft.joint(htft.rates(h,fx)))
        else: notes.append('HTFT: ağırlıklı takım verisi yetersiz')
        if c and p.get('corners') and eligible(c[3]):
            mu=corners.weighted_mean(c,fx)
            for line in corners.LINES:
                k=str(line).replace('.','_'); v=corners.over(mu,line,c[2]); b=p['corners']['over_'+k]
                add('CORNER '+str(line),'Weighted NB',{'over':b,'under':1-b},{'over':v,'under':1-v})
        else: notes.append('CORNER: ağırlıklı takım veya HC/AC verisi yetersiz')
        item['shadow_v351']=out; item['shadow_notes']=notes

def archive(items,now,root='shadow_predictions'):
    root=Path(root); root.mkdir(exist_ok=True); path=root/(now.date().isoformat()+'.json')
    saved=json.loads(path.read_text()) if path.exists() else {}
    for item in items:
        f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR)
        if now>=kick or not item.get('shadow_v351'): continue
        key='|'.join(f[k] for k in ('league_code','date','home','away'))
        saved.setdefault(key,dict(item,captured_at=now.isoformat(),model_version='shadow-v3.5.1'))
    path.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding='utf-8')

def audit(cfg,data='data',root='shadow_predictions',docs='docs'):
    live=rl.load(); results=defaultdict(list); counts=defaultdict(int); acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    for lg in cfg['leagues']:
        for m in markets.load_history(data,lg['code']): results[(lg['code'],m['home'],m['away'],m['date'])].append(m)
    seen=set()
    for path in sorted(Path(root).glob('*.json')):
        for key,item in json.loads(path.read_text()).items():
            if key in seen: continue
            seen.add(key); f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR); captured=datetime.fromisoformat(item['captured_at'])
            if captured.tzinfo is None or captured>=kick: counts['invalid']+=1; continue
            ms=results[(f['league_code'],f['home'],f['away'],kick.astimezone(markets.UK).date())]
            m=rl.resolve(live,f,ms)
            if kick>=datetime.now(markets.TR) or m is None: counts['pending_or_ambiguous']+=1; continue
            counts['matched']+=1
            for market,r in item['shadow_v351'].items():
                if market=='HTFT':
                    if not rl.half_ok(m): counts['missing_market']+=1; continue
                    y=htft.result(m['hh']-m['ah'])+'/'+htft.result(m['hg']-m['ag'])
                else:
                    if not corners.valid(m): counts['missing_market']+=1; continue
                    y='over' if m['hc']+m['ac']>float(market.split()[1]) else 'under'
                for league in ('ALL',f['league_code']):
                    for model,p in [('Poisson',r['baseline']),(r['model'],r['probabilities'])]: evaluation.add(acc,(league,market,model),p,y)
    rows=[dict(league=k[0],market=k[1],model=k[2],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0]/(2 if k[1].startswith('CORNER') else 1)) for k,a in sorted(acc.items())]
    docs=Path(docs); docs.mkdir(exist_ok=True)
    fields=['league','market','model','n','accuracy','log_loss','brier']
    with (docs/'shadow-live.csv').open('w',newline='',encoding='utf-8-sig') as f: w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    s='<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;max-width:1000px;margin:24px auto;padding:12px}td,th{padding:8px;border-bottom:1px solid #ddd}meter{width:100%}</style><a href="index.html">Günlük analiz</a><h1>V3.5.1 İleri dönem performansı</h1><p>Maç öncesi arşivlenen eşit örneklem. Korner Brier ikili, HTFT Brier çok sınıflı toplam. Düşük hata daha iyi.</p><p>'+html.escape(str(dict(counts)))+'</p><a href="shadow-live.csv">CSV indir</a>'
    if not rows:s+='<p>Henüz sonuçlanmış eşleşen tahmin yok.</p>'
    s+='<h2>Genel Log Loss grafikleri</h2>'
    for r in rows:
        if r['league']=='ALL':s+='<p>'+html.escape(r['market']+' · '+r['model'])+f" — {r['log_loss']:.4f} (N={r['n']})<br><meter min='0' max='{max(3,r['log_loss'])}' value='{r['log_loss']}'></meter></p>"
    s+='<div style="overflow:auto"><table><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr>'
    for r in rows:s+='<tr>'+''.join('<td>'+html.escape(f'{v:.5f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>'
    (docs/'shadow-live.html').write_text(s+'</table></div>',encoding='utf-8')
    return counts,rows

if __name__=='__main__': audit(json.loads(Path('config.json').read_text()))
