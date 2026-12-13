"""V3.8.2: paired, day-blocked historical comparison; no production changes."""
import argparse, csv, html, json, math
from collections import defaultdict, Counter
from itertools import groupby
from pathlib import Path
import markets, advanced, htft, corners, evaluation, calibration

SEASONS=('2425','2526','2627')

def valid(m):
    return all(math.isfinite(m[k]) and m[k]>=0 and m[k]==int(m[k]) for k in ('hg','ag','hh','ah')) and m['hh']<=m['hg'] and m['ah']<=m['ag']

def run(cfg, data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    coverage=[]
    for lg in cfg['leagues']:
        code=lg['code']; past=[]; cp=[]; month=None; fitted=None; hf=None; cf=None
        counts=defaultdict(Counter); dev=defaultdict(list); cal=defaultdict(list); locked={}; temps={}; freq=defaultdict(Counter)
        raw=markets.load_history(data,code); unique={}; conflicts=set()
        for m in raw:
            key=(m['date'],m['home'],m['away'])
            if not valid(m): continue
            if key in unique and unique[key]!=m: conflicts.add(key)
            unique[key]=m
        history=sorted((m for k,m in unique.items() if k not in conflicts),key=lambda m:m['date'])
        for day, group in groupby(history,key=lambda m:m['date']):
            batch=list(group)
            for m in batch:
                season=m['season']
                if season not in SEASONS: continue
                counts[season]['matches']+=1
                if month!=(day.year,day.month):
                    month=(day.year,day.month); fitted=advanced.fit(past,day); hf=htft.fit(past,day); cf=corners.fit(cp,day)
                p=markets.predict(past,m)
                if p is None: continue
                q=advanced.predict(fitted,m) if fitted else {}
                for market,ref,y in evaluation.events(p,m):
                    if market=='AH -0.5': continue
                    candidates={'Poisson':ref}
                    if market in q: candidates['Dixon-Coles']=q[market]
                    if market=='HTFT' and hf:
                        rates=htft.rates(hf,m); candidates['Half Rates']=htft.joint(rates); candidates['Conditional Half']=htft.joint(rates,hf[2])
                    if market.startswith('CORNER') and cf and corners.valid(m):
                        h=markets._team_rates(past,m['home'],'home'); a=markets._team_rates(past,m['away'],'away')
                        mu=max(1.,min(9.,(markets._mean(h['cf'],5.4)+markets._mean(a['ca'],5.4))/2))+max(1.,min(8.,(markets._mean(a['cf'],4.4)+markets._mean(h['ca'],4.4))/2))
                        line=float(market.split()[-1]); v=corners.over(mu,line,cf[2]); candidates['Negative Binomial']={'over':v,'under':1-v}
                    # Require all applicable candidates, so all reported models share a sample.
                    if market in ('1X2','OU 2.5') and 'Dixon-Coles' not in candidates: continue
                    if market=='HTFT' and not hf: continue
                    if market.startswith('CORNER') and (not cf or not corners.valid(m)): continue
                    c=freq[market]; total=sum(c.values())+len(ref); candidates['Lig sıklığı']={k:(c[k]+1)/total for k in ref}
                    if any(set(v)!=set(ref) or any(not math.isfinite(x) or x<0 for x in v.values()) or abs(sum(v.values())-1)>1e-6 for v in candidates.values()): continue
                    counts[season][market]+=1
                    if season=='2425': dev[market].append({k:-math.log(max(1e-15,v[y])) for k,v in candidates.items()})
                    else:
                        if market not in locked:
                            rows=dev[market]; common=set.intersection(*(set(r) for r in rows)) if rows else {'Poisson'}
                            locked[market]=min(sorted(common),key=lambda k:sum(r[k] for r in rows)) if len(rows)>=100 else 'Poisson'
                        winner=locked[market]; candidates['Kilitli seçici']=candidates.get(winner,ref)
                        if season=='2526': cal[market].append((season,dict(ref),y))
                        else:
                            if market not in temps:
                                rows=cal[market]; temps[market]=min([1.]+[i/20 for i in range(10,41)],key=lambda t:calibration.metrics(rows,t)[0]) if len(rows)>=100 else 1.
                            candidates['Kalibre Poisson']=calibration.transform(ref,temps[market])
                    for name,v in candidates.items(): evaluation.add(acc,(code,season,market,name),v,y)
            # No result from this day is visible to any prediction on this day.
            for m in batch:
                past.append(m)
                if corners.valid(m): cp.append(m)
                hg,ag=m['hg'],m['ag']; freq['1X2'][evaluation.outcome(hg,ag)]+=1
                freq['HTFT'][evaluation.outcome(m['hh'],m['ah'])+'/'+evaluation.outcome(hg,ag)]+=1
                freq['BTTS']['yes' if min(hg,ag)>0 else 'no']+=1
                for line in (1.5,2.5,3.5): freq['OU '+str(line)]['over' if hg+ag>line else 'under']+=1
                if corners.valid(m):
                    for line in corners.LINES: freq['CORNER '+str(line)]['over' if m['hc']+m['ac']>line else 'under']+=1
        for s,c in counts.items(): coverage.append(dict(league=code,season=s,**c))
        print(code,len(history),'conflicts',len(conflicts),flush=True)
    rows=[]
    for (code,s,m,name),a in sorted(acc.items()):
        n,hit,ll,brier,bins=a; rows.append(dict(league=code,season=s,market=m,model=name,n=n,accuracy=hit/n,brier=brier/n,log_loss=ll/n,ece=sum(abs(p-y) for _,p,y in bins)/sum(b[0] for b in bins)))
    return rows,coverage

def render(rows,coverage):
    if not rows: raise RuntimeError('No historical comparison rows')
    Path('docs').mkdir(exist_ok=True)
    fields=list(rows[0]); path=Path('docs/chronological.csv')
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    Path('docs/chronological-coverage.json').write_text(json.dumps(coverage,ensure_ascii=False),encoding='utf-8')
    esc=html.escape
    head='''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Kronolojik model karşılaştırması</title><style>body{font:15px system-ui;margin:24px;color:#17243a}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}select{padding:8px;margin:5px} .scroll{overflow:auto}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.2 Kronolojik model karşılaştırması</h1><p>2024/25 model seçimi; 2025/26 kalibrasyon eğitimi; 2026/27 ileri dönem izleme (önceki geliştirmelerde görüldüğü için bağımsız nihai test değildir). Aynı gün sonuçları eğitimde kullanılmaz. Brier sınıflar toplamı, ECE tüm sınıflar üzerinden 10 aralık. Düşük skor daha iyi. 100 altı örneklem ön değerlendirmedir. Üretim modeli değişmedi.</p><a href="chronological.csv">CSV indir</a> · <a href="chronological-coverage.json">Veri kapsamı</a><div id="filters"></div><div class="scroll"><table id="t"><thead><tr>'''
    body=''.join('<th>'+esc(k)+'</th>' for k in fields)+'</tr></thead><tbody>'
    for r in rows: body+='<tr>'+''.join('<td>'+esc(f'{r[k]:.5f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>'
    script='''</tbody></table></div><script>const rows=[...document.querySelectorAll('tbody tr')];const selects=[];for(let i=0;i<4;i++){let s=document.createElement('select');s.add(new Option(['Tüm ligler','Tüm sezonlar','Tüm bahisler','Tüm modeller'][i],''));for(const v of [...new Set(rows.map(r=>r.cells[i].textContent))].sort())s.add(new Option(v,v));document.querySelector('#filters').append(s);selects.push(s);s.onchange=()=>rows.forEach(r=>r.hidden=!selects.every((x,j)=>!x.value||x.value===r.cells[j].textContent));}</script></html>'''
    Path('docs/chronological.html').write_text(head+body+script,encoding='utf-8')

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--league'); args=ap.parse_args(); cfg=json.loads(Path('config.json').read_text(encoding='utf-8')); 
    if args.league: cfg['leagues']=[l for l in cfg['leagues'] if l['code']==args.league]
    render(*run(cfg))
