import json, os
from collections import defaultdict
import markets, advanced, evaluation

def run(cfg,data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    for lg in cfg['leagues']:
        code=lg['code']; history=markets.load_history(data,code); odds=evaluation.odds_index(data,code); past=[]; pending=[]; day=None; month=None; fitted=None
        for m in history:
            d=m['date']
            if d!=day:past.extend(pending);pending=[];day=d
            pending.append(m)
            if m['season']=='2223':continue
            if (d.year,d.month)!=month:month=(d.year,d.month);fitted=advanced.fit(past,d)
            if fitted is None:continue
            p=markets.predict(past,m)
            if p is None:continue
            q=advanced.predict(fitted,m)
            for market,probs,y in evaluation.events(p,m):
                if market not in q:continue
                for source,v in [('Poisson',probs),('Dixon-Coles experimental',q[market])]:evaluation.add(acc,(code,market,source),v,y)
                keys={'1X2':('AvgH','AvgD','AvgA'),'OU 2.5':('Avg>2.5','Avg<2.5')}[market]
                implied=evaluation.implied(odds.get((d,m['home'],m['away']),{}),keys)
                if implied:
                    labels=['1','X','2'] if market=='1X2' else ['over','under']
                    for source,v in [('Poisson paired',probs),('Dixon-Coles paired',q[market]),('Market paired',dict(zip(labels,implied)))]:
                        evaluation.add(acc,(code,market,source),v,y)
    return [{'league':k[0],'market':k[1],'source':k[2],'n':a[0],'accuracy':a[1]/a[0],'log_loss':a[2]/a[0],'brier':a[3]/a[0]} for k,a in sorted(acc.items())]
if __name__=='__main__':
    rows=run(json.load(open('config.json')));os.makedirs('docs',exist_ok=True);json.dump(rows,open('docs/comparison.json','w'),indent=2)
    import html
    with open('docs/comparison.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}</style><a href="index.html">Günlük rapor</a><h1>Deneysel model karşılaştırması</h1><p>Aynı maçlar, aylık yeniden eğitim, yalnızca geçmiş sonuçlar. Üretim modeli değişmedi. Paired satırları aynı maçlarda üç modeli karşılaştırır; tarihsel oranların kayıt saati bilinmiyor.</p><table><tr><th>Lig</th><th>Pazar</th><th>Model</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th></tr>')
        for r in rows:f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['league'],r['market'],r['source'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}"])+'</tr>')
        f.write('</table>')
