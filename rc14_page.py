"""Self-contained report rendered before site_tema.py."""
from rc13_page import table,h,pct
from rc4_daily import LABELS

def side(s):
    return {'under':'Alt','over':'Üst','yes':'Var','no':'Yok'}.get(s,s)

def pp(x):
    return '—' if x is None else ('%+.2f puan'%(100*x)).replace('.',',')

def render(d,names):
    today=d['today']
    meta=d['meta']
    rows=[]
    settled=sum(v['n'] for v in d['live'].values())
    cards=[('Analiz edilen maç',len(today)),('RC14 önerisi',len(d['picks'])),
           ('Beraberlik adayı',sum(x['draw'] for x in today)),('Canlı sonuç',settled)]
    out=['''<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>RC14 · Model karşılaştırması</title>
<style> .r14{display:flex;flex-wrap:wrap;align-items:center;gap:8px;justify-content:space-between}
.r14 b{color:#00695e}.r14 small{color:#597086}.r14 strong{font-size:17px}.r14 span{padding:6px 11px;background:#e0f6ef;border-radius:8px;color:#00695e;font-weight:650}
.r14 .pass{background:#eef3fa;color:#4c6177}.r14grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr));gap:12px}
.r14grid div{background:#f5f8fb;padding:12px;border-radius:8px;color:#435c75;font-size:13px}
.r14grid b{display:block;font-size:15px;color:#152f49}td,th{white-space:nowrap;text-align:left}section{scroll-margin-top:12px}</style></head>
<body><header><h1>RC14 · Maç analizi</h1><p>Paralel deney · Ana model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for k,t in [('mac','Maçlar'),('canli','Canlı karşılaştırma'),('gecmis','Sezon testi'),('kontrol','Veri denetimi')]:
        add(f'<a href="#{k}">{t}</a>')
    add('</nav></header><main><div class="cards">'+''.join(f'<div>{label}<strong>{v}</strong></div>' for label,v in cards)+'</div>')
    add('<section id="mac"><h2>Günün karşılaşmaları</h2><p>İlk kaydedilen tahmin korunur. Her maçtan en fazla bir seçenek listeye girer. PAS, modelin öneri eşiğini geçemediği anlamına gelir. Ayrı beraberlik sinyali maç sonucu seçimini değiştirmez.</p>')
    if d['missing']:
        add('<p>Eksik tahmin kaydı · '+str(d['missing'])+'</p>')
    if not today:
        add('<p>Bu çalışmada başlamamış maç yok.</p>')
    for r in today:
        f=r['fixture']; q=r['q']; u=r['updates']; c=u['latest']
        pick=next((names[m]+' '+side(v['top'])+' · '+pct(v['prob']) for m,v in r['choices'].items() if v['listed']),None)
        add('<article><div class="r14"><strong>'+h(f['home']+' – '+f['away'])+'</strong><small>'+h(f['league_code']+' · '+f['time']+' TSİ')+'</small><span class="'+('' if pick else 'pass')+'">'+h(pick or 'PAS')+'</span></div>')
        add('<p>'+('Beraberlik adayı · ' if r['draw'] else '')+'Ev '+pct(q['1X2']['1'])+' &nbsp; · &nbsp; X '+pct(q['1X2']['X'])+' &nbsp; · &nbsp; Konuk '+pct(q['1X2']['2'])+'</p>')
        add('<details><summary>Olasılıklar ve seçim gerekçeleri</summary>')
        for m,v in r['choices'].items():
            rows.append([names[m],side(v['top']),pct(v['prob']),pct(r['package3'][m][v['top']]),'Öneri' if v['listed'] else v['reason']])
        add(table('Kategori|Yön|RC14|Package3 aynı yön|Karar',rows));rows=[]
        add(table('İlk yarı / Sonuç|1|X|2',[[v]+[pct(q['HTFT'][v+'/'+w]) for w in '1X2'] for v in '1X2']))
        add('</details><details><summary>Piyasa, kadro ve maç öncesi veriler</summary>')
        if c['odds']:
            add('<p>İlk gözlem, güncel oran ve marjdan arındırılmış olasılık değişimi. İlk gözlem resmî açılış oranı olmayabilir.</p>')
            add(table('Yön|İlk oran|Son oran|Değişim|RC14 − piyasa',[[v,u['first']['price'][i] if u['first'] else '—',c['odds']['price'][i],pp(u['shift'][i] if u['shift'] else None),pp(c['odds']['difference'][i])] for i,v in enumerate('1X2')]))
        else:
            add('<p>Güncel ve doğrulanabilir oran yok.</p>')
        add(table('Kaynak|Listede önde|Görülen seçenek|Model ile yön',[[v['site'],v['option'],v['choices'],'Aynı' if v['same'] else 'Farklı'] for v in c['demand']],'Karşılaştırılabilir maç sonucu talebi yok.'))
        add('<p>Kaynaklar yalnızca gösterdikleri seçenekler üzerinden karşılaştırılır. Adet, alt sınır ve sıralama birleştirilmez.</p>')
        add('<p>'+h(f"Doğrulanmış ilk 11 {c['lineups']}/2 · Muhtemel {c['probable']}/2 · Eksik oyuncu kaydı {c['absences']} · Maç öncesi xG {c['xg'] or '—'}")+'</p><p>Sıfır kayıt takımın eksiksiz olduğunu göstermez. Bu ek veriler ana tahmini değiştirmez.</p></details></article>')
    add('</section><section id="canli"><h2>Maç öncesi kayıtlar · RC14 ve Package3</h2>')
    add('<p>Yalnızca aynı maç ve aynı kategoride sonuçlanan kayıtlar karşılaştırılır. Pozitif log kaybı farkı RC14 lehinedir. Manuel inceleme için en az 500 eşleşme, 12 hafta ve istatistiksel üstünlük gerekir.</p>')
    add(table('Kategori|Adet|RC14 doğru|Package3 doğru|Fark|Hafta|İnceleme',[[names[m],v['n'],v['hits'],v['active'],round(v['gain'],5),v['weeks'],'Durduruldu' if v['blocked'] else 'Uygun' if v['review'] else 'Beklemede'] for m,v in d['live'].items()],'RC14 için henüz sonuçlanan kayıt yok.'))
    odds=d['price_test']
    add('<p>Oran deneyi · %80 RC14 ve %20 piyasa olasılığı. Eşleşme '+str(odds['n'])+' · RC14’e göre log kaybı iyileşmesi '+(str(round(odds['gain'],5)) if odds['n'] else '—')+'</p></section>')
    test=meta['periods'][-1]
    add('<section id="gecmis"><h2>Geçmiş sezon testi</h2><p>'+h(f"{test['start']} – {test['end']} · {test['n']} maç")+'. Model seçimi daha eski iki zaman diliminde yapıldı. Bu karşılaştırmada referans RC12’dir. Sonuçlar ileri dönem başarısını kanıtlamaz.</p>')
    add(table('Kategori|Model|İsabet|RC12 isabet|Log kaybı|RC12 kaybı|Öneri filtresi',[[names[m],meta['routes'][m]['model'],pct(v['accuracy']),pct(v['baseline']['accuracy']),round(v['logloss'],4),round(v['baseline']['logloss'],4),'Açık' if meta['rules'][m]['enabled'] else 'PAS'] for m,v in meta['scores'].items()]))
    add('<details><summary>Lig ve kategori bazında güven</summary><p>Alt sınır, bu tarihsel örneklemdeki isabet oranının %95 Wilson aralığının alt ucudur. Tek bir maçın olasılığını göstermez.</p>')
    add(table('Lig|Kategori|Maç|İsabet|Alt sınır|Log kaybı',[[r['league'],names[r['market']],r['n'],pct(r['hits']/r['n']),pct(r['lower']),round(r['loss'],4)] for r in meta['leagues']])+'</details>')
    x=meta['draw']
    add('<p>Beraberlik sinyali · '+('Açık' if x['enabled'] else 'PAS')+' · Testte eşik üstü isabet '+str(x['test']['hits'])+'/'+str(x['test']['n'])+'</p>')
    add('<details><summary>Yön yoğunluğu</summary>'+table('Kategori|En sık yön|Testte pay|Bugünkü dağılım',[[names[m],side(max(v['directions'],key=v['directions'].get)),pct(max(v['directions'].values())/v['n']),', '.join(side(k)+' '+str(n) for k,n in d['directions'][m].items()) or '—'] for m,v in meta['scores'].items()])+'</details></section>')
    add('<section id="kontrol"><h2>Arşiv ve veri denetimi</h2><p>RC13 kayıtları protokole göre ayrı tutulur. Aşağıdaki toplamlar birbiriyle ilişkili dokuz kategoriyi içerir.</p>')
    add(table('RC13 protokolü|Maç|Sonuç|Doğru|Bekleyen',[[v['protocol'][:10],v['fixtures'],v['settled'],v['hits'],v['pending']] for v in d['previous']]))
    legacy=d['legacy']
    add('<p>'+h(f"Eski deney arşivi · {legacy['records']} kayıt, {legacy['mismatches']} uyumsuzluk. En büyük fark {legacy['max_gap']:.5f}. Tutarlılık düzeltmesi yalnızca denetim kopyasında hesaplandı.")+'</p>')
    add('<p><a href="rc14-choices.csv">Seçimleri indir</a> · <a href="rc14-status.json">Tüm ölçümler</a> · <a href="rc14-corners.json">Korner kaynakları</a></p></section></main></body></html>')
    return ''.join(out)
