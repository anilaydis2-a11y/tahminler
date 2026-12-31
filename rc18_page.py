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
    parts.append(table('Alan|En olası|Aday|RC17|Karar|Sinyaller',[
        [NAMES[m],v['top'],v['proposal'],v['baseline'],v['decision'],', '.join(v['alerts']) or '—'] for m,v in markets.items()]))
    parts.append('<div class="joint">'+table('Sonuç|1|X|2',[[NAMES[m],*[pct(markets[m]['q'][l]) for l in '1X2']] for m in ('HT','1X2')]))
    parts.append(table('İY ↓ MS →|1|X|2',[[l,*[pct(markets['HTFT']['q'][l+'/'+s]) for s in '1X2']] for l in '1X2'])+'</div></details></article>')
    return ''.join(parts)

def render(d):
    meta=d['meta']
    games=d['today']
    out=['''<!doctype html><html lang="tr"><head><title>RC18 · Karar motoru</title><meta charset="utf-8">
<style>.note18{padding:12px 14px;background:#fff5de;color:#76460b;border-radius:10px;margin:10px 0;font-size:14px}details{margin:10px 0}article details{margin-bottom:0}.direction{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px}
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
<body><header><h1>RC18 · Karar motoru</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for key,label in [('mac','Maçlar'),('test','Karşılaştırma'),('yon','Yönler'),('canli','Canlı takip')]:
        add(f'<a href="#{key}">{label}</a>')
    add('</nav></header><main><div class="cards">')
    for k,n in [('Maç',len(games)),('Seçim',d['picked']),('PAS',3*len(games)-d['picked']),('Test maçı',meta['n'])]:
        add(f'<div>{k}<strong>{n}</strong></div>')
    add('</div><section id="mac"><h2>Günün kararları</h2>')
    add('<p>Üstte en olası sonuç ve olasılığı, altta filtreyi geçen seçim yer alır. PAS seçim yapılmadığını gösterir. 1 ev sahibi galibiyeti, X beraberlik, 2 deplasman galibiyetidir.</p>')
    ms=meta['markets']
    for m,v in ms.items():
        issues=[]
        if v['rule']['blocked']:
            issues.append('doğrulama dönemindeki yoğunluk veya örnek sayısı nedeniyle PAS')
        if d['recent'][m]['blocked']:
            issues.append('son adaylar tek yönde yoğunlaştığı için PAS')
        if m!='HTFT' and not v['gates']['X']['enabled']:
            issues.append('X sinyali doğrulama eşiğini geçmedi')
        if issues:
            add('<div class="note18"><b>'+NAMES[m]+'</b> · '+' · '.join(issues)+'</div>')
    if not games:
        add('<p>Henüz başlamamış uygun maç yok. Geçmiş test sonuçları aşağıda yer alıyor.</p>')
    for r in games:
        add(fixture(r))
    add('</section><section id="test"><h2>Aynı maçlarda karşılaştırma</h2><p>'+h(meta['start']+' – '+meta['end'])+' · '+str(meta['n'])+' maç. Aday, yön sinyallerinden çıkar. Karar, değişiklik yeterli kanıt bulamazsa RC17’ye döner. Seçim için ayrıca sinyal ve yoğunluk kontrolü gerekir.</p>')
    add(table('Alan|RC17|RC18 en olası|RC18 karar|Karar farkı',[
        [NAMES[m],ratio(x['rc17'],x['n']),ratio(v['rc18']['hits'],x['n']),ratio(x['rc18'],x['n']),format(x['rc18']-x['rc17'],'+d')]
        for m,v in ms.items() for x in [v['pairs']['all']]]))
    add('<h3>RC18’in seçim yaptığı maçlar</h3><p>İlk iki oran aynı seçili maçları kapsar. Son iki sütunda her iki sürümün de seçim yaptığı maçlar değerlendirilir. Çizgi, örnek bulunmadığını gösterir.</p>')
    add(table('Alan|RC17 en olası|RC18 seçim|Ortakta RC17 seçim|Ortakta RC18 seçim',[
        [NAMES[m],ratio(x['rc17'],x['n']),ratio(x['rc18'],x['n']),ratio(z['pick17'],z['n']),ratio(z['pick18'],z['n'])]
        for m,v in ms.items() for x,z in [(v['pairs']['on18'],v['pairs']['both'])]]))
    add('<details open><summary>Package3 arşiviyle geriye dönük karşılaştırma</summary><p>Maç öncesi Package3 kaydı ve aynı kesinleşmiş sonucu bulunan karşılaşmalar. RC17 ile RC18 geçmiş verilerden yeniden hesaplandı.</p>')
    add(table('Alan|Grup|Maç|Package3|RC17|RC18 karar|Sonucu farklı',[
        [NAMES[m],label,z['n'],*[ratio(z[key],z['n']) for key in ('package3','rc17','rc18')],v['archive']['conflicts'] if group=='all' else '—']
        for m,v in ms.items() for group,label in [('all','Ortak'),('selected','RC18 seçili')] for z in [v['archive'][group]]]))
    add('</details><details><summary>Olasılık kalitesi ve X sıralaması</summary><p>Log kaybı ve Brier için düşük değer daha iyidir. X sıralaması en yüksek beraberlik olasılığına sahip beşte birlik grubu kapsar. Olasılık kaynağı · '+('yön bazlı modeller' if meta['accepted'] else 'RC17')+'</p>')
    add(table('Alan|Sürüm|Log kaybı|Brier|X Brier|X sıralaması',[
        [NAMES[m],key.upper(),num(v[key]['loss']),num(v[key]['brier']),num(v[key].get('draw_brier')),ratio(v[key].get('draw_hits'),v[key].get('draw_n'))]
        for m,v in ms.items() for key in ('rc17','rc18')]))
    add('</details></section><section id="yon"><h2>Yön denetimi</h2><p>Yoğunluk, İY/MS için 1/1 ile 2/2 toplamını veya daha yüksekse tek yönün payını, diğer alanlarda en sık yönü ölçer. Karar ve sinyal hücreleri doğru sayısı ile toplamı gösterir.</p>')
    for m,name in NAMES.items():
        v=ms[m]
        add('<h3>'+name+'</h3>')
        add(table('Grup|Örnek|Yoğunluk|Uyarı',[
            [title,z['n'],pct(z['share']),', '.join(z['warnings']) or '—'] for title,z in [
                ('En olası',v['monitor']['top']),('Aday',v['monitor']['proposal']),('Karar',v['monitor']['decision']),
                ('Seçim',v['monitor']['pick']),('Son kararlar',d['recent'][m]['decision']),('Son aday seçimler',d['recent'][m]['candidate'])]]))
        rows=[]
        for label,r in v['directions'].items():
            g=v['gates'][label]
            rows.append([label,r['actual'],*[ratio(r[k]['hits'],r[k]['n']) for k in ('decision','pick','signal')],
                         r['signal']['false'],g['source'],pct(g['cut']) if g['enabled'] else 'Kapalı',
                         'Açık' if v['rule']['switch'][label]['enabled'] else 'Kapalı'])
        add(table('Yön|Gerçek|Karar|Seçim|Sinyal|Yanlış alarm|Sinyal modeli|Eşik|RC17’den geçiş',rows))
    add('</section><section id="canli"><h2>Maç öncesi takip</h2><p>Yalnızca bu RC18 sürümünde maçtan önce kaydedilmiş ve sonucu kesinleşmiş karşılaşmalar sayılır. Son üç sütun RC18’in seçtiği maçları kapsar.</p>')
    add(table('Alan|Maç|Package3|RC17|RC18|Package3 seçili|RC17 seçili|RC18 seçili',[
        [NAMES[m],x.get('n',0),*[ratio(x.get(k,0),x.get('n',0)) for k in ('package3','rc17','rc18')],
         *[ratio(x.get('same_'+k,0),x.get('selected',0)) for k in ('package3','rc17','rc18')]] for m,x in d['live'].items()]))
    add('<p><a href="rc18-directions.csv">Yönleri indir · CSV</a> · <a href="rc18-status.json">Tüm ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
