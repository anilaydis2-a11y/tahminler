"""Read-only probability audit; never changes predictions or recommendation threshold."""
import csv,json,math,html
from pathlib import Path
from collections import defaultdict

def distributions(p):
    return {'1X2':p['1x2'],'BTTS':p['btts'],'HTFT':p['htft'],**{'OU '+k:p['ou'][k] for k in ('1.5','2.5','3.5')},**{'CORNER '+k:{s:p['corners'][s+'_'+k.replace('.','_')] for s in ('over','under')} for k in ('8.5','9.5','10.5')}}
def summarize(items):
    groups=defaultdict(list)
    for x in items:
        for m,q in distributions(x['prediction']).items():
            if not q or any(not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1 for v in q.values()) or abs(sum(q.values())-1)>1e-6: raise ValueError('Invalid distribution '+m)
            groups[m].append(max(q.values()))
    return [dict(market=m,n=len(v),maximum=max(v),above80=sum(a>.8 for a in v),above70=sum(a>.7 for a in v)) for m,v in sorted(groups.items())]
def build(root=Path('.')):
    rows=[]; all_items=[]
    for p in sorted((root/'production4_archive').glob('????-??-??.json')):
        items=list(json.loads(p.read_text()).values()); all_items.extend(items)
        rows.extend(dict(date=p.stem,**r) for r in summarize(items))
    rows.extend(dict(date='Tümü',**r) for r in summarize(all_items)); d=root/'docs'; d.mkdir(exist_ok=True)
    fields=['date','market','n','maximum','above80','above70']
    with (d/'confidence-audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    body='<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;margin:20px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="daily-picks.html">Günün Önerileri</a><h1>Olasılık dağılımı denetimi</h1><p>İlk arşivlenen üretim tahminleri; başlamış maçlar dahil. %70 sütunu yalnızca dağılım teşhisidir, öneri değildir. %80 üzeri kesinlikle başarı garantisi değildir.</p><a href="confidence-audit.csv">CSV</a><section><table><tr><th>Tarih</th><th>Kategori</th><th>Maç</th><th>En yüksek</th><th>&gt;%80</th><th>&gt;%70</th></tr>'
    for r in rows: body+='<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['date'],r['market'],r['n'],f"{r['maximum']:.2%}",r['above80'],r['above70']])+'</tr>'
    (d/'confidence-audit.html').write_text(body+'</table></section>',encoding='utf-8')
    p=d/'daily-picks.html'; link='<p><a href="confidence-audit.html">Tüm kategorilerin olasılık dağılımı denetimi</a></p>'
    if p.exists():
        s=p.read_text(encoding='utf-8');
        if link not in s and '</header>' in s:p.write_text(s.replace('</header>',link+'</header>',1),encoding='utf-8')
if __name__=='__main__':build()
