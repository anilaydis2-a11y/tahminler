"""Active production reporting, without changing frozen research sources."""
import json,csv,html,re
from pathlib import Path
from collections import defaultdict
import performance_matrix as matrix
import probability_quality as quality
import production4 as prod
D=Path('docs'); A=Path('production4_archive')
def distributions(p):
    return {'1X2':p['1x2'],'BTTS':p['btts'],'HTFT':p['htft'],**{'OU '+k:v for k,v in p['ou'].items()},**{'CORNER '+k:{s:p['corners'][s+'_'+k.replace('.','_')] for s in ('over','under')} for k in ('8.5','9.5','10.5')}}
def build():
    cfg=json.loads(Path('config.rc1.json').read_text()); leagues=[x['name'] for x in cfg['leagues']]; rows=json.loads((D/'live-audit.json').read_text())['details']; assert all(r['version']==prod.VERSION and r['league'] in leagues and r['market'] in matrix.MARKETS for r in rows)
    from unittest.mock import patch
    original=Path.read_text
    def read(path,*a,**kw):
        if path==Path('config.json'): return original(Path('config.rc1.json'),*a,**kw)
        return original(path,*a,**kw)
    with patch.object(Path,'read_text',read): matrix.build()
    p=D/'performance-matrix.html'; s=p.read_text().replace('Referans modelinin','Aktif V4 motorunun').replace('Tüm referans tahminleri','Tüm aktif V4 tahminleri').replace('Öneri arşivi',prod.VERSION); prod.final4.atomic(p,s)
    idx={}
    for path in A.glob('*.json'):
        for x in json.loads(path.read_text()).values():
            f=x['fixture']; idx[(f['date'],x['league'],f['home'],f['away'],x['captured_at'])]=distributions(x['prediction'])
    groups=defaultdict(list); seen=set()
    for r in rows:
        if r['status'] not in ('Doğru','Yanlış'): continue
        key=tuple(r[k] for k in ('date','league','home','away','captured_at')); q=idx[key][r['market']]; assert r['actual'] in q and abs(q[r['prediction']]-r['probability'])<1e-9
        assert (key,r['market']) not in seen; seen.add((key,r['market']))
        for league in ('Tümü',r['league']): groups[league,r['market']].append((q,r['actual']))
    fields=['league','market','n','accuracy','brier','loss','ece']; output=[dict(league=l,market=m,**quality.metrics(v)) for (l,m),v in sorted(groups.items())]
    with (D/'production4-calibration.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(output)
    h=html.escape; body='<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:20px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="reports.html">Raporlar</a> · <a href="research-probability-quality.html">Araştırma raporu</a><h1>V4 Aktif motor – Olasılık doğruluğu ve kalibrasyon</h1><p>Yalnızca sonuçlanan üretim tahminleri. ECE: en yüksek olasılık, 10 eşit aralık. Brier: ikili kategorilerde ortalama, diğerlerinde toplam. Kalibrasyon uygulanmaz; ölçülür. Küçük örneklem güvenilirlik kanıtı değildir.</p><a href="production4-calibration.csv">CSV indir</a>'
    body+=f'<p>Toplam {len(rows)} kayıt; {len(seen)} sonuçlanan kategori.</p>'
    if not output: body+='<p>Henüz sonuçlanan tahmin yok.</p>'
    body+='<section><table><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr>'
    for r in output: body+='<tr>'+''.join('<td>'+h(f'{r[k]:.5f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>'
    prod.final4.atomic(D/'probability-quality.html',body+'</table></section>')
    p=D/'performance-live.html'; prod.final4.atomic(p,p.read_text().replace('V3.7.1','V4').replace('Referans model','Aktif V4 motor'))
    p=D/'reports.html'; s=p.read_text().replace('href="performance-explorer.html"','href="performance-explorer.html"').replace('</header>','<p><a href="probability-quality.html">Aktif V4 kalibrasyon</a> · <a href="performance-explorer.html">Bağımsız araştırma paneli</a> · <a href="research-probability-quality.html">Araştırma kalibrasyonu</a></p></header>'); prod.final4.atomic(p,s)
    print('V4 reports:',len(rows),'categories;',len(seen),'settled')
if __name__=='__main__': build()
