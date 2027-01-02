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
        rows.append('<div>'+name+'<b>'+h(v['top'])+' · '+pct(v['q'][v['top']])+'</b><span>Seçim <strong>'+h(v["pick"] or "PAS")+'</strong></span></div>')
    parts.append('<div class="triplet">'+''.join(rows)+'</div><details><summary>Kararı ve olasılıkları incele</summary>')
    parts.append('<p>Lig modeli · '+h(row['source'])+' · Maç sonucu X uzmanı '+pct(markets['1X2']['expert']['X'])+'</p>')
    parts.append(table('Alan|RC20|Eşik|Oy|RC19|RC18|RC17|Package3',[
        [NAMES[m],v['top'],pct(v['threshold']),str(v['votes'])+'/3',v['rc19'],v['rc18'],v['rc17'],v['package3']] for m,v in markets.items()]))
    parts.append('<div class="joint">'+table('Sonuç|1|X|2',[[NAMES[m],*[pct(markets[m]['q'][l]) for l in '1X2']] for m in ('HT','1X2')]))
    parts.append(table('İY ↓ MS →|1|X|2',[[l,*[pct(markets['HTFT']['q'][l+'/'+a]) for a in '1X2']] for l in '1X2'])+'</div>')
    tags=[NAMES[m]+' '+label for m,v in markets.items() for label in v['signals']]
    parts.append('<p>Uzman sinyalleri · '+h(', '.join(tags) or 'Yok')+'</p>')
    scores=markets['HTFT']['expert']
    parts.append('<div class="joint"><b>Uzman senaryoları</b>'+table('İY ↓ MS →|1|X|2',[[l,*[pct(scores[l+'/'+a]) for a in '1X2']] for l in '1X2'])+'</div></details></article>')
    return ''.join(parts)

def render(d):
    meta=d['meta']
    games=d['today']
    out=['''<!doctype html><html lang="tr"><head><title>RC20 · Lig ve senaryo analizi</title><meta charset="utf-8">
<style>.note20{padding:12px 14px;background:#fff5de;color:#76460b;border-radius:10px;margin:10px 0;font-size:14px}details{margin:10px 0}article details{margin-bottom:0}.direction{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px}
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
<body><header><h1>RC20 · Lig ve senaryo analizi</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for k,title in [('mac','Maçlar'),('test','Ligler'),('ortak','Senaryolar'),('takip','Takip')]:
        add(f'<a href="#{k}">{title}</a>')
    add('</nav></header><main><div class="cards">')
    for k,x in [('Maç',len(games)),('Seçim',d['picked']),('PAS',len(games)*3-d['picked']),('Test maçı',meta['n'])]:
        add(f'<div>{k}<strong>{x}</strong></div>')
    ms=meta['markets']
    fx=d.get('fixtures')
    add('</div><section id="mac"><h2>Günün maçları</h2>')
    if fx:
        add('<p><b>Fikstür kontrolü</b> · '+h(str(fx['matched'])+'/'+str(fx['local']))+' eşleşme · ESPN '+h(fx['external'])+' maç · '+('Uyumlu' if fx['confirmed'] else 'İnceleme gerekli')+'</p>')
    else:
        add('<p>Bu güne ait fikstür doğrulaması bulunamadı.</p>')
    add('<p>Üst satır en olası sonucu gösterir. Seçim için lig eşiği, model oyları ve Package3 uyumu aranır. PAS, filtrelenmiş seçim olmadığı anlamına gelir.</p>')
    paused=[NAMES[m] for m,v in ms.items() if v['blocked'] or d['recent'][m]['blocked']]
    if paused:
        add('<div class="note20">Yoğunluk veya örnek sayısı nedeniyle seçim durdu · '+h(', '.join(paused))+'. Uzman sinyalleri ayrıca izlenir.</div>')
    if not games:
        add('<p>Başlamamış uygun maç yok.</p>')
    for row in games:
        add(fixture(row))
    add('</section><section id="test"><h2>Lig bazında model seçimi</h2><p>'+h(meta['start']+' – '+meta['end'])+' · '+str(meta['n'])+' maç. RC18 sütunu nihai kararı, diğer sütunlar en olası yönü gösterir.</p>')
    def compare(title,v):
        return [title,v['n'],*[ratio(v[k],v['n']) for k in ('rc17','rc18','rc19','rc20')]]
    add(table('Alan|Maç|RC17|RC18|RC19|RC20',[compare(NAMES[m],v['all']) for m,v in ms.items()]))
    add('<p>Pay, RC19’a eklenen modelin ağırlığıdır. Her ligde aynı tarihlerdeki maçlar kullanıldı. Aşağıdaki isabetler maç sonucuna aittir.</p>')
    rows=[]
    for l,r in meta['leagues'].items():
        z=ms['1X2']['leagues'].get(l,dict(n=0,rc19=0,rc20=0))
        rows.append([l,r['source'],pct(r['weight']),ratio(z['rc19'],z['n']),ratio(z['rc20'],z['n']),pct(ms['1X2']['rule']['by'][l]['cut']),r['reason']])
    add(table('Lig|Model|Pay|RC19|RC20|MS eşiği|Karar',rows))
    for m,v in ms.items():
        add('<details><summary>'+NAMES[m]+' · Aylık sonuçlar ve dağılım</summary>')
        add(table('Ay|Maç|RC17|RC18|RC19|RC20',[compare(k,z) for k,z in v['months'].items()]))
        add(table('Yön|Gerçek|Tahmin|İsabet',[[l,z['actual'],z['n'],ratio(z['correct'],z['n'])] for l,z in v['directions'].items()]))
        add(table('Model|Log kaybı|Brier',[[k.upper(),num(z['loss']),num(z['brier'])] for k,z in v['quality'].items()]))
        add('</details>')
    add('</section><section id="ortak"><h2>Beraberlik ve İY/MS uzmanları</h2><p>Sinyaller en olası yönü değiştirmez. Bir maçta birkaç sinyal bulunabilir. Son sütun her yönde en yüksek puanlı beşte birlik grubu gösterir.</p>')
    add(table('Yön|Eşik|Doğru / sinyal|İlk %20',[[NAMES[m]+' '+l,pct(w['rule']['cut']) if w['rule']['enabled'] else 'Kapalı',ratio(w['hits'],w['n']),ratio(w['rank_hits'],w['rank_n'])] for m,v in ms.items() for l,w in v['special'].items()]))
    add('<h2>Uzlaşma testi</h2><p>Arşivde sonuçları eşleşen maçlar üzerinden geriye dönük karşılaştırma. RC17, RC18 ve RC19 birer oy verir. Package3 ile uyum ayrıca zorunludur. İki sürümün aynı yönü seçtiği gruplarda isabetler doğal olarak eşittir.</p>')
    for m,v in ms.items():
        add('<h3>'+NAMES[m]+' · En az '+str(v['rule']['needed'])+' oy</h3>')
        add(table('Grup|Maç|Package3|RC19|RC20',[[title,z['n'],*[ratio(z[k],z['n']) for k in ('package3','rc19','rc20')]] for group,title in [('all','Eşleşen'),('rc19','RC19 seçili'),('rc20','RC20 seçili'),('both','Ortak')] for z in [v['archive'][group]]]))
    add('</section><section id="takip"><h2>Maç öncesi takip</h2><p>Yalnızca bu sürümde kaydedilen ve sonucu kesinleşen maçlar sayılır. Seçili satırı her modeli aynı RC20 seçimlerinde ölçer.</p>')
    for m,x in d['live'].items():
        add('<h3>'+NAMES[m]+'</h3>')
        add(table('Grup|Maç|Package3|RC17|RC18|RC19|RC20',[[title,n,*[ratio(x.get(prefix+k,0),n) for k in ('package3','rc17','rc18','rc19','top')]] for title,prefix,n in [('Tümü','',x.get('n',0)),('Seçili','same_',x.get('selected',0))]]))
    add('<p><a href="rc20-directions.csv">Yönleri indir · CSV</a> · <a href="rc20-status.json">Tüm ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
