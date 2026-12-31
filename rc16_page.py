"""Read-only Turkish diagnostics, compatible with the Piyasa theme."""
from rc13_page import h,pct,table
from rc14_daily import NAMES
from rc14_page import side

def ratio(n,k):
    return '—' if not k else f'{n}/{k} · '+pct(n/k)

def num(x):
    return f'{x:.2f}'.replace('.',',')

def pair(v):
    return ' / '.join(map(num,v))

def render(d):
    meta=d['meta']
    ms=meta['markets']
    games=d['today']
    cards=[('Maç',len(games)),('Seçim',d['picked']),('PAS',len(games)*9-d['picked']),('xG deneyi',d['coverage'])]
    out=['''<!doctype html><html lang="tr"><head><title>RC16 · Skor ve seçim</title><meta charset="utf-8">
<style>.sixline{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between}
.sixline strong{font-size:17px}.sixline small{color:#526782}.sixpill{background:#dcf5ec;color:#066450;padding:6px 10px;border-radius:9px;font-size:13px;font-weight:bold}
.sixrow{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;margin:12px auto}
.sixrow div{border-radius:9px;background:#eff5fa;padding:9px 5px;font-size:12px;text-align:center}
.sixrow b{display:block;color:#16465b;font-size:15px}
td,th{text-align:left;white-space:nowrap}section{scroll-margin-top:12px}
@media(max-width:600px){#pt-content .sixmatrix :is(.pt-table,.scroll){padding:0!important;margin:4px 0!important}
#pt-content .sixmatrix table{width:100%!important;min-width:0!important;table-layout:fixed}
#pt-content .sixmatrix :is(th,td){padding:8px 1px!important;font-size:11px!important;text-align:center}
#pt-content .sixmatrix :is(td,th):first-child{width:20%!important}}</style></head>
<body><header><h1>RC16 · Skor ve seçim</h1><p>Canlı model Package3 · Otomatik geçiş kapalı</p><div class="sub">'''+h(d['generated'][:16].replace('T',' '))+' TSİ</div><nav>']
    add=out.append
    for k,t in [('mac','Maçlar'),('secim','PAS kontrolü'),('skor','Modeller'),('yon','X ve İY/MS'),('canli','Canlı sonuçlar')]:
        add(f'<a href="#{k}">{t}</a>')
    add('</nav></header><main><div class="cards">'+''.join(f'<div>{k}<strong>{v}</strong></div>' for k,v in cards)+'</div>')
    add('<section id="mac"><h2>Maç öncesi tahminler</h2><p>İlk tahmin korunur. Her kategori ayrı sayılır. PAS seçim yapılmadığını gösterir. Sinyaller, ilgili sonucun kendi geçmiş eşiğini geçtiğini belirtir.</p>')
    if not games:
        add('<p>Şu anda başlamamış maç yok. Geçmiş test ve canlı sonuçları aşağıda görebilirsin.</p>')
    for r in games:
        f,q,c,s=r['fixture'],r['q'],r['choices'],r['score']
        add('<article><div class="sixline"><strong>'+h(f['home']+' – '+f['away'])+'</strong><small>'+h(f['league_code']+' · '+f['time']+' TSİ')+'</small><span class="sixpill">'+('X sinyali' if 'X' in c['1X2']['alerts'] else 'X sinyali yok')+'</span></div>')
        add('<div class="sixrow">'+''.join('<div>'+name+'<b>'+pct(q['1X2'][k])+'</b></div>' for k,name in zip('1X2',['Ev','Beraberlik','Konuk']))+'</div>')
        chosen=[NAMES[m]+' '+side(v['pick']) for m,v in c.items() if v['pick']]
        add('<p><b>Seçim</b> &nbsp; '+h(' · '.join(chosen) or 'PAS')+'</p>')
        add('<details><summary>İlk yarı ve dokuz İY/MS olasılığı</summary><div class="sixmatrix">')
        add(table('İY / MS|1|X|2',[[u]+[pct(q['HTFT'][u+'/'+v]) for v in '1X2'] for u in '1X2'])+'</div>')
        add('<p>İY/MS sinyalleri · '+h(', '.join(c['HTFT']['alerts']) or 'Yok')+'</p>')
        add('<p>Bağımsız ilk yarı modeli · 1 / X / 2 &nbsp; '+h(' / '.join(map(pct,s['half'])))+'</p>')
        add('<p>Skor modelinin beklediği gol sayısı, ev / konuk sırasıyla ilk yarıda '+pair(s['first'])+', maç genelinde '+pair(s['goals'])+'.</p>')
        add(table('Devrede ev sahibi|İkinci yarı ev golü|İkinci yarı konuk golü',[[label]+[num(x) for x in s['second'][str(i)]] for i,label in zip(range(-2,3),['En az iki geride','Bir geride','Eşit','Bir önde','En az iki önde'])])+'</details>')
        add('<details><summary>Kategori kararları ve PAS nedenleri</summary>')
        add(table('Kategori|İlk yön|Olasılık|Seçim|Gerekçe',[[NAMES[m],side(v['top']),pct(v['prob']),side(v['pick'] or 'PAS'),v['reason']] for m,v in c.items()])+'</details>')
        obs=r['effect']
        add('<details><summary>xG, xGA ve kadro deneyi</summary>')
        if obs:
            add(table('Takım|Maç|xG|xGA|Eksik K / S / H',[[f[side_],t['n'],num(t['xg']),num(t['xga']),f"{t['gk']} / {t['defence']} / {t['attack']}"] for side_,t in zip(['home','away'],obs['teams'])]))
            add(table('Senaryo|1|X|2',[[label]+[pct(obs[k][j]) for j in '1X2'] for k,label in [('control','Yalnız skor'),('xg','+ xG ve xGA'),('players','+ kadro')]]))
            add('<p>FPL · K / S / H kaleci, savunma ve orta saha dahil hücum grubudur. Etki katsayıları deneyseldir. Seçimleri değiştirmez.</p>')
        else:
            add('<p>Bu maç için doğrulanmış girdi yok. '+h(r['source'])+'</p>')
        add('</details></article>')
    add('</section><section id="secim"><h2>Seçim sonrası isabet</h2><p>'+h(meta['start']+' – '+meta['end'])+' · '+str(meta['n'])+' maç. Aynı satırdaki modeller yalnızca RC16’nın seçtiği aynı karşılaşmalarda ölçüldü. Kapsam, seçilen maçların payıdır.</p>')
    add(table('Kategori|Kapsam|RC16 doğru|RC14 doğru|RC15 doğru|PAS',[[NAMES[m],pct(v['picked']/v['n'])]+[ratio(v['report'][k]['same'],v['picked']) for k in ('RC16','RC14','RC15')]+[v['n']-v['picked']] for m,v in ms.items()]))
    add('<details><summary>Filtreler ve yön yoğunluğu</summary><p>Doğrulama grubunda eşik üstü seçimlerde tek yön payı %95’e, İY/MS’de 1/1 ve 2/2 toplamı %90’a ulaşırsa seçim durur. Ayrıca son 30–60 maçın ilk yönleri kontrol edilir.</p>')
    add(table('Kategori|Eşik|Doğrulama yoğunluğu|Karar|Canlı engel',[[NAMES[m],pct(v['rule']['cut']),pct(v['rule']['share']),' · '.join(v['rule']['reasons']) or 'Açık','Var' if m in d['blocked'] else '—'] for m,v in ms.items()])+'</details></section>')
    add('<section id="skor"><h2>Bütün maçlarda model karşılaştırması</h2><p>Skor sütunu Dixon–Coles ve koşullu ikinci yarı modelinin bağımsız denemesidir. RC16 her kategorinin modelini önceki dönemlerdeki olasılık hatasına göre seçer. Skor modeli korner tahmini üretmez.</p>')
    add(table('Kategori|Model|RC16|RC14|RC15|Skor',[[NAMES[m],v['model']]+[pct(v['report'][k]['hits']/v['n']) if k in v['report'] else '—' for k in ('RC16','RC14','RC15','Skor')] for m,v in ms.items()]))
    add('<p>Maç sonucu X olasılığının kaynağı · '+h(ms['1X2']['draw_model'])+'. Model seçimi '+str(meta['fit'])+' maçta, doğrulama '+str(meta['check'])+' maçta yapıldı. Test sonuçları otomatik geçiş başlatmaz.</p></section>')
    add('<section id="yon"><h2>Beraberlik ve devre geçişleri</h2><p>Her modelin X olasılığı en yüksek beşte birlik grubu karşılaştırılır. Brier hatası tüm maçlarda hesaplanır. Düşük değer daha iyidir.</p>')
    add(table('Model|X isabeti|Brier hatası',[[k,ratio(v['hits'],v['n']),f"{v['brier']:.5f}"] for k,v in ms['1X2']['equal'].items()]))
    add(table('Yön|Gerçek|İlk tercih|Doğru|Sinyal isabeti',[[k,v['actual'],v['first'],v['correct'],ratio(v['alert_hits'],v['alerts'])] for m in ('1X2','HTFT') for k,v in ms[m]['directions'].items()])+'</section>')
    add('<section id="canli"><h2>Arşivden canlı karşılaştırma</h2><p>Sonuçlanan maçlarda ilk tahmin ve seçim sonrası isabet ayrı hesaplanır. Kategoriler aynı maçı içerebilir.</p>')
    add(table('Kategori|Tüm RC16|PAS|RC16 seçim|Aynı maç Package3|Aynı maç RC14|Aynı maç RC15',[[NAMES[m],ratio(v['RC16'],v['n']),v['n']-v['picked']]+[ratio(v.get('same_'+k,0),v['picked']) for k in ('RC16','Package3','RC14','RC15')] for m,v in d['live'].items() if v.get('n')],'Henüz sonuçlanan RC16 kaydı yok.'))
    e=d['effects']
    if e.get('n'):
        add(table('Deney|Ortak maç|Ortalama log kaybı',[[label,e['n'],round(e[k]/e['n'],5)] for k,label in [('control','Yalnız skor'),('xg','xG ve xGA'),('players','Kadro dahil')]]))
    add('<p><a href="rc16-choices.csv">Kararları indir · CSV</a> · <a href="rc16-status.json">Tüm ölçümler · JSON</a></p></section></main></body></html>')
    return ''.join(out)
