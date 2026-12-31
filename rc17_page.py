"""Read-only daily diagnostics in Turkish."""
from rc13_page import h,pct,table

NAMES={'1X2':'Maç sonucu','HT':'İlk yarı','HTFT':'İY/MS'}

def ratio(x,n):
    return f'{x}/{n} · '+pct(x/n) if n else '—'

def num(x):
    return f'{x:.4f}'.replace('.',',') if x is not None else '—'

def fixture(row):
    f=row['fixture']
    markets=row['markets']
    title=h(f["home"]+' – '+f["away"])
    parts=['<article><div class="direction"><strong>'+title+'</strong><small>'+h(f['league_code']+' · '+f['time'])+'</small></div>']
    rows=[]
    for m,name in NAMES.items():
        v=markets[m]
        rows.append('<div>'+name+'<b>'+h(v['top'])+' · '+pct(v['q'][v['top']])+'</b><span>Deneme <strong>'+h(v["pick"] or "PAS")+'</strong></span></div>')
    parts.append('<div class="triplet">'+''.join(rows)+'</div><details><summary>Yönleri ve olasılıkları incele</summary>')
    parts.append(table('Alan|En olası|Dengeli|RC16|Skor|Sinyaller',[
        [NAMES[m],v['top'],v['alt'],v['baseline'],v['score_top'],', '.join(v['alerts']) or '—'] for m,v in markets.items()]))
    parts.append('<div class="joint">'+table('Sonuç|1|X|2',[[NAMES[m],*[pct(markets[m]['q'][l]) for l in '1X2']] for m in ('HT','1X2')]))
    parts.append(table('İY ↓ MS →|1|X|2',[[l,*[pct(markets['HTFT']['q'][l+'/'+s]) for s in '1X2']] for l in '1X2'])+'</div></details></article>')
    return ''.join(parts)

def render(d):
    meta=d['meta']
    games=d['today']
    out=['''<!doctype html><html lang="tr"><head><title>RC17 · Yön analizi</title><meta charset="utf-8">
<style>.direction{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px}
.direction strong{font-size:17px}.direction small{color:#466279}
.triplet{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:12px auto}
.triplet div{border-radius:9px;background:#eff5fa;padding:10px 2px;font-size:12px;text-align:center}
.triplet b{display:block;color:#16465b;font-size:15px;margin:4px 0}.triplet span{color:#076456}
td,th{text-align:left;white-space:nowrap}section{scroll-margin-top:12px}summary{cursor:pointer;color:#056557;font-weight:600}
article{padding:16px 0;border-top:1px solid #dde8ec}h3{margin-top:22px}
@media(max-width:600px){.triplet b{font-size:12px}.triplet div{font-size:11px}
#pt-content .joint :is(.pt-table,.scroll){padding:0!important;margin:4px 0!important}
#pt-content .joint table{width:100%!important;min-width:0!important;table-layout:fixed}
#pt-content .joint :is(th,td){padding:8px 1px!important;font-size:11px!important;text-align:center}
#pt-content .joint :is(td,th):first-child{width:28%!important}}</style></head>
<body><header><h1>RC17 · Yön analizi</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for key,label in [('mac','Maçlar'),('test','Model testi'),('yon','Yönler'),('canli','Canlı takip')]:
        add(f'<a href="#{key}">{label}</a>')
    add('</nav></header><main><div class="cards">')
    for k,n in [('Maç',len(games)),('Deneme',d['picked']),('PAS',3*len(games)-d['picked']),('Test maçı',meta['n'])]:
        add(f'<div>{k}<strong>{n}</strong></div>')
    add('</div><section id="mac"><h2>Günün maçları</h2><p>Üst satır en olası sonucu gösterir. Deneme seçimi doğrulanmış eşiği geçemezse PAS yazar. X beraberlik, 1 ev sahibi, 2 deplasman galibiyetidir.</p>')
    if d['blocked']:
        add('<p>Son seçimlerde tek yön yoğunluğu nedeniyle durdurulanlar · '+h(', '.join(NAMES[m] for m in d['blocked']))+'</p>')
    if not games:
        add('<p>Henüz başlamamış uygun maç yok.</p>')
    for r in games:
        add(fixture(r))
    add('</section><section id="test"><h2>Geçmiş maçlarda karşılaştırma</h2><p>'+h(meta['start']+' – '+meta['end'])+' · '+str(meta['n'])+' maç. Her satır aynı maçları kapsar. Log kaybı ve Brier için düşük değer, makro F1 için yüksek değer daha iyidir. X sütunu beraberlik olasılığı en yüksek beşte birlik grubu ölçer.</p>')
    for m,name in NAMES.items():
        v=meta['markets'][m]
        add('<h3>'+name+'</h3><p>RC17 olasılık kaynağı · '+h(v['source'])+'</p>')
        rows=[]
        for k,x in v['reports'].items():
            row=[k,ratio(x['hits'],v['n']),num(x['loss']),num(x.get('macro'))]
            if m!='HTFT':
                row.extend([ratio(x['equal_hits'],x['equal_n']),num(x['brier'])])
            rows.append(row)
        add(table('Model|İsabet|Log kaybı|Makro F1'+('|X isabeti|X Brier' if m!='HTFT' else ''),rows))
        add('<p>Sınıf sıklığına göre dengelenen karar · '+ratio(v['alt_hits'],v['n'])+' · Makro F1 '+num(v['alt_macro'])+' · Denemede '+('kullanılıyor' if v['balance']['passed'] and not v['blocked'] else 'kullanılmıyor')+'</p>')
    add('</section><section id="yon"><h2>Her yönün isabeti</h2><p>Hücreler doğru sayısını ve toplamı gösterir. Aynı maçta birkaç sinyal oluşabilir. Yanlış alarm, gerçekleşmeyen sinyaldir. Deneme her alanda en fazla bir yön seçer. Sinyal modeli ve eşiği ana olasılık modelinden farklı olabilir.</p>')
    for m,name in NAMES.items():
        v=meta['markets'][m]
        add('<h3>'+name+' · Deneme '+ratio(v['correct'],v['picked'])+'</h3>')
        rows=[]
        for label,x in v['directions'].items():
            cut=v['cuts'][label]
            rows.append([label,x['actual'],*[ratio(x[k]['hits'],x[k]['n']) for k in ('first','alt','pick','alert')],
                x['alert']['false'],cut['source'],pct(cut['cut']) if cut['enabled'] else 'Kapalı'])
        add(table('Yön|Gerçek|En olası|Dengeli|Deneme|Sinyal|Yanlış alarm|Kaynak|Eşik',rows))
    add('</section><section id="canli"><h2>Maç öncesi kaydedilen tahminler</h2><p>Yalnızca bu sürümde sonucu kesinleşen maçlar sayılır. Son üç sütun aynı seçili maçları karşılaştırır.</p>')
    rows=[]
    for m,name in NAMES.items():
        x=d['live'][m]
        n=x.get('n',0)
        s=x.get('selected',0)
        rows.append([name,n,*[ratio(x.get(k,0),n) for k in ('top','alt','rc16','package3')],*[ratio(x.get(k,0),s) for k in ('pick','same16','same3')]])
    add(table('Alan|Maç|En olası|Dengeli|RC16|Package3|Deneme|RC16 seçili|Package3 seçili',rows))
    for m,name in NAMES.items():
        if d['live'][m].get('n'):
            add('<h3>'+name+'</h3>'+table('Yön|Gerçek|En olası|Dengeli|Deneme|Sinyal|Yanlış alarm',[
                [l,x.get('actual',0),*[ratio(x.get(k+'_hits',0),x.get(k,0)) for k in ('top','alt','pick','alert')],x.get('alert',0)-x.get('alert_hits',0)] for l,x in d['by'][m].items()]))
    add('<p><a href="rc17-directions.csv">Yönleri indir · CSV</a> · <a href="rc17-status.json">Tüm ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
