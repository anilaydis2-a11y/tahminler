"""Chronological baseline evaluation; no future results used."""
import math, json, os, csv, glob
from datetime import datetime
from collections import defaultdict
import markets

def implied(row, keys):
    try:
        odds=[float(row[k]) for k in keys]
        if not all(math.isfinite(x) and x>1 for x in odds): return None
        inv=[1/x for x in odds]; return [x/sum(inv) for x in inv]
    except (KeyError, ValueError, TypeError): return None

def odds_index(data, code):
    out={}
    for path in sorted(glob.glob(os.path.join(data,code+'_*.csv'))):
        with open(path,encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                try: key=(datetime.strptime(r['Date'],'%d/%m/%Y').date(),r['HomeTeam'],r['AwayTeam'])
                except (ValueError,KeyError): continue
                out[key]=r
    return out

def outcome(h,a): return '1' if h>a else '2' if h<a else 'X'

def events(p,m):
    yield '1X2',p['1x2'],outcome(m['hg'],m['ag'])
    for line,v in p['ou'].items(): yield 'OU '+line,v,'over' if m['hg']+m['ag']>float(line) else 'under'
    yield 'BTTS',p['btts'],'yes' if min(m['hg'],m['ag'])>0 else 'no'
    yield 'HTFT',p['htft'],outcome(m['hh'],m['ah'])+'/'+outcome(m['hg'],m['ag'])
    yield 'AH -0.5',p['ah'],'home_minus_0_5' if m['hg']>m['ag'] else 'away_plus_0_5'
    if p['corners'] and m['hc'] is not None and m['ac'] is not None:
        for line in (8.5,9.5,10.5):
            k=str(line).replace('.','_'); c=p['corners']; yield 'CORNER '+str(line),{'over':c['over_'+k],'under':c['under_'+k]},'over' if m['hc']+m['ac']>line else 'under'

def add(acc,key,p,y):
    a=acc[key]; a[0]+=1; a[1]+=max(p,key=p.get)==y; a[2]+=-math.log(max(1e-15,p[y])); a[3]+=sum((v-(k==y))**2 for k,v in p.items())
    for k,v in p.items():
        b=a[4][min(9,int(v*10))]; b[0]+=1; b[1]+=v; b[2]+=k==y

def evaluate(cfg,data):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    for lg in cfg['leagues']:
        code=lg['code']; history=markets.load_history(data,code); odds=odds_index(data,code); past=[]; pending=[]; day=None
        for m in history:
            if m['date']!=day: past.extend(pending); pending=[]; day=m['date']
            pending.append(m)
            if m['season']=='2223': continue
            p=markets.predict(past,m)
            if p is None: continue
            row=odds.get((day,m['home'],m['away']),{})
            for market,probs,y in events(p,m):
                add(acc,(code,market,'model'),probs,y)
                keys={'1X2':('AvgH','AvgD','AvgA'),'OU 2.5':('Avg>2.5','Avg<2.5')}.get(market)
                q=implied(row,keys) if keys else None
                if q:
                    labels=['1','X','2'] if market=='1X2' else ['over','under']
                    add(acc,(code,market,'model paired'),probs,y); add(acc,(code,market,'market paired'),dict(zip(labels,q)),y)
    return [{'league':k[0],'market':k[1],'source':k[2],'n':a[0],'accuracy':a[1]/a[0],'log_loss':a[2]/a[0],'brier':a[3]/a[0],'calibration':a[4]} for k,a in sorted(acc.items())]

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument('--data',default='data'); ap.add_argument('--config',default='config.json'); args=ap.parse_args()
    with open(args.config,encoding='utf-8') as f: cfg=json.load(f)
    rows=evaluate(cfg,args.data)
    os.makedirs('docs',exist_ok=True)
    with open('docs/backtest.json','w') as f: json.dump(rows,f,indent=2)
    import html
    with open('docs/performance.html','w',encoding='utf-8') as f:
        f.write('<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Model performansı</title><style>body{font:15px system-ui;margin:20px}table{border-collapse:collapse}td,th{padding:6px;border:1px solid #aaa}</style><a href="index.html">Günlük rapor</a><h1>Geçmiş performans — Poisson referansı</h1><p>2022/23 başlangıç eğitimi; sonraki sezonlarda her maç için yalnızca önceki günlerin sonuçları. Paired satırları aynı maçlarda model ve marjı çıkarılmış tarihsel ortalama oranları karşılaştırır. Oranların kesin kayıt saati bilinmiyor. Brier: sınıflar toplamı; düşük değer daha iyi.</p><table><tr><th>Lig</th><th>Pazar</th><th>Kaynak</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th></tr>')
        for r in rows: f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['league'],r['market'],r['source'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}"])+'</tr>')
        f.write('</table></html>')
    print('Evaluation rows:',len(rows))
