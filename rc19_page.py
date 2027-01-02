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
    profile=row['profile']
    def n(x):
        return format(x,'+.2f').replace('.',',')
    parts.append('<div class="joint">'+table('Profil|Ev sahibi|Deplasman',[[name,*(fmt(x) for x in profile[key])] for key,name,fmt in [
        ('attack','Hücum',n),('conceded','Gol yeme',n),('form','Form',n),('draw','Beraberlik',pct)]])+'</div>')
    parts.append('<p>Form, rakip gücüne göre beklenen sonucun ne kadar aşıldığını gösterir. Gol yemenin pozitif olması daha fazla gol yenmesine işaret eder. Beraberlik oranı takımın ağırlıklı geçmişinden gelir.</p>')
    parts.append(table('Alan|RC19|RC18|RC17|Package3|Üçlü uyum|Eşik',[
        [NAMES[m],v['top'],v['rc18'],v['rc17'],v['package3'],'Evet' if v['agree'] else 'Hayır',pct(v['threshold'])] for m,v in markets.items()]))
    parts.append('<div class="joint">'+table('Sonuç|1|X|2',[[NAMES[m],*[pct(markets[m]['q'][l]) for l in '1X2']] for m in ('HT','1X2')]))
    parts.append(table('İY ↓ MS →|1|X|2',[[l,*[pct(markets['HTFT']['q'][l+'/'+s]) for s in '1X2']] for l in '1X2'])+'</div></details></article>')
    return ''.join(parts)

def render(d):
    meta=d['meta']
    games=d['today']
    out=['''<!doctype html><html lang="tr"><head><title>RC19 · Takım gücü ve form</title><meta charset="utf-8">
<style>.note19{padding:12px 14px;background:#fff5de;color:#76460b;border-radius:10px;margin:10px 0;font-size:14px}details{margin:10px 0}article details{margin-bottom:0}.direction{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px}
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
<body><header><h1>RC19 · Takım gücü ve form</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for k,title in [('mac','Maçlar'),('test','Aylık test'),('ortak','Uzlaşma'),('takip','Takip')]:
        add(f'<a href="#{k}">{title}</a>')
    add('</nav></header><main><div class="cards">')
    for k,x in [('Maç',len(games)),('Seçim',d['picked']),('PAS',len(games)*3-d['picked']),('Test maçı',meta['n'])]:
        add(f'<div>{k}<strong>{x}</strong></div>')
    ms=meta['markets']
    add('</div><section id="mac"><h2>Günün maçları</h2><p>Üst satır RC19’un en olası sonucunu gösterir. Seçim için dört model aynı yönde olmalı ve olasılık eşiği aşılmalı. PAS, seçim yapılmadığını belirtir.</p>')
    warnings=[]
    for m,v in ms.items():
        if v['blocked'] or d['recent'][m]['blocked']:
            warnings.append(NAMES[m]+' seçimleri yoğunluk veya örnek sayısı nedeniyle kapalı.')
    inactive=[NAMES[m].lower() for m,v in ms.items() if 'draw_watch' in v and not v['draw_watch']['rule']['enabled']]
    if inactive:
        warnings.append('Bağımsız X sinyali kapalı ('+' ve '.join(inactive)+'). Dört model uzlaşırsa X yine seçilebilir.')
    if warnings:
        add('<div class="note19">'+h(' '.join(warnings))+'</div>')
    if not games:
        add('<p>Başlamamış uygun maç bulunamadı. Geçmiş karşılaştırmalar aşağıdadır.</p>')
    for row in games:
        add(fixture(row))
    add('</section><section id="test"><h2>Geçmiş test</h2><p>'+h(meta['start']+' – '+meta['end'])+' · '+str(meta['n'])+' maç. Takım gücü ve form modelinin ağırlığı '+pct(meta['blend']['weight'])+'. Kalan pay skor modeline ait. RC17 için en olası yön, RC18 için nihai karar kullanıldı.</p>')
    def batch(name,x):
        return [name,x['n'],*[ratio(x[k],x['n']) for k in ('rc17','rc18','rc19')]]
    add(table('Alan|Maç|RC17|RC18|RC19',[batch(NAMES[m],v['all']) for m,v in ms.items()]))
    add('<p>Takım bilgileri geçmiş maç günleriyle güncellenir. Lig ayarları her ayın başında önceki aylardan hesaplanır. İlk yarı geçiş modeli maç başlamadan olası üç devre sonucunu birlikte değerlendirir.</p>')
    for m,v in ms.items():
        add('<details><summary>'+NAMES[m]+' · Ay, lig ve yön dağılımı</summary>')
        for key,title in [('months','Ay'),('leagues','Lig')]:
            add(table(title+'|Maç|RC17|RC18|RC19',[batch(name,x) for name,x in v[key].items()]))
        add(table('Yön|Gerçek|Tahmin|İsabet',[[l,x['actual'],x['predicted'],ratio(x['correct'],x['predicted'])] for l,x in v['directions'].items()]))
        add('<p>Log kaybı '+num(v['metric']['loss'])+' · Brier '+num(v['metric']['brier'])+' · Makro F1 '+num(v['metric']['macro'])+'</p>')
        if 'draw' in v:
            x=v['draw']
            add('<p>X olasılığı en yüksek beşte birlik grupta beraberlik · '+ratio(x['hits'],x['n'])+'</p>')
        add('</details>')
    add('</section><section id="ortak"><h2>Package3 ile uzlaşma</h2><p>Yalnızca arşiv ve geçmiş veri sonuçları eşleşen maçlar. Üçlü uyumda Package3, RC17 ve RC18 aynı yöndedir. Ortak seçimde ayrıca RC17 ile RC18 filtreleri bu yönü seçmiştir. RC19 seçimi dört modelin uyumunu ve RC19 filtrelerini gerektirir.</p>')
    for m,v in ms.items():
        add('<h3>'+NAMES[m]+'</h3>')
        add(table('Grup|Maç|Package3|RC17|RC18|RC19',[[title,x['n'],*[ratio(x[k],x['n']) for k in ('package3','rc17','rc18','rc19')]]
            for group,title in [('all','Eşleşen'),('agree','Üçlü uyum'),('strict','Ortak seçim'),('selected','RC19 seçimi')] for x in [v['archive'][group]]]))
        add('<p>Farklı sonuç nedeniyle dışlanan maç · '+str(v['conflicts'])+'</p>')
    add('</section><section id="takip"><h2>Maç öncesi takip</h2><p>Yalnızca bu sürümle maç öncesinde kaydedilmiş ve sonucu kesinleşmiş karşılaşmalar sayılır. Geçmiş test burada yer almaz.</p>')
    add(table('Alan|Maç|Package3|RC17|RC18|RC19|RC19 seçimi',[[NAMES[m],x.get('n',0),*[ratio(x.get(k,0),x.get('n',0)) for k in ('package3','rc17','rc18','top')],ratio(x.get('same_top',0),x.get('selected',0))] for m,x in d['live'].items()]))
    add('<p><a href="rc19-directions.csv">Yönleri indir · CSV</a> · <a href="rc19-status.json">Tüm ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
