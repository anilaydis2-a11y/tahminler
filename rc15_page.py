"""Turkish report for the isolated RC15 shadow model."""
from rc13_page import h,pct,table
from rc14_daily import NAMES
from rc14_page import side

def ratio(hits,n):
    return '—' if not n else f'{hits}/{n} · '+pct(hits/n)

def render(d):
    games=d['today']
    def covered(r):
        v=r['context']['fpl']
        return v and all(v[k]['xg'] is not None for k in ('home','away'))
    cards=[('Maç',len(games)),('Deneme seçimi',d['selected']),
           ('X sinyali',sum('X' in r['choices']['1X2']['signals'] for r in games)),
           ('İki taraflı xG',sum(bool(covered(r)) for r in games))]
    out=['''<!doctype html><html lang="tr"><head><title>RC15 · Tahmin deneyi</title><meta charset="utf-8">
<style>.r15line,.r15team{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
.r15line strong{font-size:17px}.r15line small{color:#516581}.r15team>div{flex:1 1 255px;min-width:0;background:#f1f6fa;border-radius:10px;padding:14px;overflow-wrap:anywhere}
.r15team{align-items:stretch;margin:12px auto}.r15team b{color:#007167}.r15team p{font-size:13px}
.r15chip{color:#006555;background:#dbf5ec;padding:5px 9px;font-weight:650;border-radius:8px;font-size:13px}
td,th{text-align:left;white-space:nowrap}section{scroll-margin-top:12px}
@media(max-width:600px){#pt-content .r15matrix :is(.pt-table,.scroll){padding:0!important;margin:4px 0!important}
#pt-content .r15matrix table{width:100%!important;min-width:0!important;table-layout:fixed}
#pt-content .r15matrix :is(th,td){padding:8px 1px!important;font-size:11px!important;text-align:center}
#pt-content .r15matrix :is(td,th):first-child{width:20%!important}}</style></head>
<body><header><h1>RC15 · Tahmin deneyi</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for k,title in [('mac','Maçlar'),('yon','Yön kontrolü'),('sinyal','X ve İY/MS'),('sonuc','Canlı sonuçlar')]:
        add(f'<a href="#{k}">{title}</a>')
    add('</nav></header><main><div class="cards">'+''.join(f'<div>{k}<strong>{v}</strong></div>' for k,v in cards)+'</div>')
    add('<section id="mac"><h2>Maç öncesi görünüm</h2><p>Her kategori ayrı değerlendirilir. Seçim için geçmiş doğrulama, olasılık eşiği ve RC14 ile aynı yön gerekir. PAS olan kategoride olasılıklar görünür. Sinyal, o sonucun normalden daha olası görüldüğünü belirtir. Bir maçta birkaç sinyal olabilir.</p>')
    if not games:
        add('<p>Başlamamış maç yok.</p>')
    for r in games:
        f=r['fixture']
        q=r['q']
        c=r['choices']
        top=q['1X2']
        add('<article><div class="r15line"><strong>'+h(f['home']+' – '+f['away'])+'</strong><small>'+h(f['league_code']+' · '+f['time']+' TSİ')+'</small><span class="r15chip">'+('X sinyali' if 'X' in c['1X2']['signals'] else 'X · '+pct(top['X']))+'</span></div>')
        add('<p>Ev '+pct(top['1'])+' · X '+pct(top['X'])+' · Konuk '+pct(top['2'])+'</p>')
        picks=[NAMES[m]+' '+side(v['selection']) for m,v in c.items() if v['selection']]
        add('<p><b>Deneme</b> &nbsp; '+h(' · '.join(picks) or 'PAS')+'</p>')
        add('<details><summary>Dokuz İY/MS olasılığı ve seçim nedenleri</summary>')
        add('<div class="r15matrix">'+table('İY / MS|1|X|2',[[u]+[pct(q['HTFT'][u+'/'+v]) for v in '1X2'] for u in '1X2'])+'</div>')
        add('<p>İY/MS sinyalleri · '+h(', '.join(c['HTFT']['signals']) or 'Yok')+'</p>')
        add(table('Kategori|İlk yön|Olasılık|Deneme|Neden',[[NAMES[m],side(v['top']),pct(q[m][v['top']]),side(v['selection'] or 'PAS'),v['why']] for m,v in c.items()])+'</details>')
        more=r['context']
        data=more['fpl']
        a=more['manual']
        xg=' / '.join('—' if data[t]['xg'] is None else f"{data[t]['xg']:.2f}".replace('.',',') for t in ['home','away']) if data else 'Veri yok'
        add('<details><summary>Oyuncular ve geçmiş xG · '+h(xg)+'</summary><div class="r15team">')
        for t in ('home','away'):
            add('<div><b>'+h(f[t])+'</b>')
            if data:
                v=data[t]
                add('<p>xG ortalaması · '+h(v['xg'] if v['xg'] is not None else '—')+' · '+str(len(v['samples']))+' maç</p>')
                for typ,title in [('i','Sakatlık'),('s','Ceza'),('d','Şüpheli')]:
                    names=[x['name'] for x in v['flags'] if x['code']==typ]
                    add('<p>'+title+' · '+h(', '.join(names) or 'Kayıt yok')+'</p>')
                add('<p>Düzenli başlayanlar · '+h(', '.join(v['regulars']) or 'Yetersiz veri')+'</p>')
            else:
                add('<p>FPL verisi yok.</p>')
            add('<p>ESPN ilk 11 · '+h(', '.join(more['espn'].get(t,[])) or 'Doğrulanmadı')+'</p></div>')
        add('</div><p>'+h(more['status'])+' · Harici ilk 11 '+str(a['lineups'])+'/2 · Muhtemel kadro '+str(a['probable'])+'/2 · Harici eksik kaydı '+h(a['absences'])+' · Maç öncesi xG girdisi '+h(a['xg'] or '—')+'</p></details></article>')
    add('<p>FPL · '+h(d['fpl'])+'. Son dokuz haftadan en fazla beş doğrulanmış maçın oyuncu xG toplamları kullanılır. Ortalama için en az üç maç gerekir. Düzenli başlayanlar geçmiş maçların çoğunda ilk 11’de yer alan uygun oyunculardır. FPL durumları kesin kadro kararı sayılmaz. Kayıt bulunmaması takımın eksiksiz olduğunu göstermez. Ek veriler tahminleri değiştirmez.</p></section>')
    test=d['periods'][-1]
    add('<section id="yon"><h2>Yön ve isabet kontrolü</h2><p>'+h(test['start']+' – '+test['end'])+' · '+str(test['n'])+' maç. Sabit tercih, kalibrasyon döneminde en sık gerçekleşen sonuçtur. Yön yoğunluğu doğrulama dönemindeki en sık ilk tercihin payıdır. Test isabetleri tüm maçları kapsar.</p>')
    rows=[]
    for m,v in d['rules'].items():
        b=d['baseline'][m]
        rows.append([NAMES[m],pct(v['hits']/v['n']),pct(b['accuracy']) if b['n']==v['n'] else '—',side(v['fixed'])+' '+pct(v['fixed_hits']/v['n']),pct(v['dominant']),'Açık' if v['enabled'] else 'PAS · '+' · '.join(v['reasons'])])
    add(table('Kategori|RC15|RC14|Sabit tercih|Yoğunluk|Filtre',rows))
    add('<p>Yön kotası uygulanmaz. Doğrulamada %95 ve üzeri yoğunluk, sabit tercihe karşı yetersiz isabet farkı veya frekans modeline göre yüksek log kaybı seçimi durdurur.</p></section>')
    add('<section id="sinyal"><h2>Beraberlik ve devre geçişleri</h2><p>İlk tercih en yüksek olasılıktır. Sinyal için her sonucun kendi geçmiş eşiği kullanılır. Son sütun yalnızca doğrulamayı geçen sinyallerin testteki isabetini gösterir.</p>')
    add(table('Kategori|Yön|Gerçekleşen|İlk tercih|Eşik|Sinyal isabeti',[[NAMES[m],k,v['actual'],v['first'],pct(v['cut']),ratio(v['hits'],v['n']) if v['enabled'] else 'PAS'] for m in ('1X2','HTFT') for k,v in d['rules'][m]['signals'].items()])+'</section>')
    add('<section id="sonuc"><h2>Canlı sonuç karşılaştırması</h2><p>Aynı maç ve kategoriye ait ilk tahminler karşılaştırılır. Son sütun yalnızca deneme filtresinden geçenleri kapsar.</p>')
    add(table('Kategori|Maç|Package3|RC14|RC15|Deneme',[[NAMES[m],v['n'],v['active'],v['rc14'],v['hits'],ratio(v['correct'],v['selected'])] for m,v in d['live'].items() if v.get('n')],'Henüz sonuçlanan RC15 tahmini yok.'))
    groups=d['previous']
    add('<p>RC13 · Tüm protokollerde '+str(sum(v['fixtures'] for v in groups))+' maç, '+str(sum(v['settled'] for v in groups))+' sonuçlanmış ve '+str(sum(v['pending'] for v in groups))+' bekleyen kategori kaydı.</p>')
    add('<p><a href="rc15-choices.csv">Seçimler · CSV</a> · <a href="rc15-status.json">Ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
