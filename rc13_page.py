"""Offline Turkish report, no external scripts or resources."""
from html import escape
from rc13_policy import NAMES
from rc4_daily import LABELS

def pct(x):
    return '—' if x is None else ('%'+format(100*x,'.2f')).replace('.',',')

def h(x):
    return escape(str(x),quote=True)

def table(head,rows,empty='Kayıt yok'):
    cells=''.join('<th>'+h(k)+'</th>' for k in head.split('|'))
    body=''.join('<tr>'+''.join('<td>'+h(v)+'</td>' for v in row)+'</tr>' for row in rows)
    if not body:
        return '<p>'+h(empty)+'</p>'
    return '<div class="scroll"><table><thead><tr>'+cells+'</tr></thead><tbody>'+body+'</tbody></table></div>'

def render(d):
    out=['''<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>RC13 · Maç analizi</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f6f7;color:#163347;font:15px/1.6 system-ui}
main,header>div{max-width:1180px;margin:auto;padding:22px 4%}header{background:#123348;color:white}
h1{letter-spacing:-1px;font-size:clamp(28px,4vw,44px);margin:6px 0}header small{color:#97ead4;letter-spacing:2px}
a{color:#006b63;font-weight:600}nav{display:flex;gap:15px;flex-wrap:wrap}nav a{color:#acf1dd}
section{margin:0 0 22px;padding:18px 22px;background:white;border:1px solid #d5e1e6;border-radius:14px}
h2,h3{margin:5px 0 10px}h2{font-size:21px}h3{font-size:16px;color:#12655a}
.scroll{overflow:auto}table{width:100%;white-space:nowrap;font-variant-numeric:tabular-nums;border-collapse:collapse}
th,td{padding:8px 11px;text-align:right;border-bottom:1px solid #deeaef}
th{background:#edf5f6;color:#315465}td:first-child,th:first-child{text-align:left}
tbody tr:hover{background:#f5fbf9}summary{cursor:pointer;font-weight:650;padding:10px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin-bottom:20px}
.cards div{padding:15px;background:#d9f1ea;border-radius:12px}.cards strong{display:block;font-size:26px}
@media(max-width:600px){section{padding:14px}body{font-size:14px}}
</style><body><header><div><small>GÜNLÜK FUTBOL ANALİZİ · RC13</small><h1>Maç analizi</h1>''']
    add=out.append
    add('<p>'+h(d['generated'][:19].replace('T',' '))+' TSİ · Gölge test · Üretim modeli Package3</p>')
    add('<nav><a href="#liste">Günlük liste</a><a href="#canli">Canlı ölçüm</a><a href="#test">Geçmiş test</a><a href="#kontrol">Denetim</a></nav></div></header><main>')
    cards=[('Günlük öneri',len(d['ranked'])),('X adayı',len(d['candidates'])),('Sonuçlanan market',d['settled']),('Bekleyen market',d['counts']['pending'])]
    add('<div class="cards">'+''.join('<div>'+k+'<strong>'+str(v)+'</strong></div>' for k,v in cards)+'</div>')
    def fixture(x):
        return [x['time'],x['league'],x['home']+' – '+x['away']]
    add('<section id="liste"><h2>Günlük liste</h2><p>Maç başına en fazla bir seçim. Puan, doğrulamadaki güven alt sınırını ve tahmin olasılığını en sık sonucun oranıyla karşılaştırır.</p>')
    add(table('Saat|Lig|Maç|Market|Yön|Olasılık|Puan',[fixture(x)+[x['market'],x['pick'],pct(x['prob']),round(x['rank'],3)] for x in d['ranked']],'Rapor anında başlamamış ve filtreden geçmiş seçim yok.'))
    add('<h3>Beraberlik adayları</h3>')
    add(table('Saat|Lig|Maç|X olasılığı|Sinyal',[fixture(x)+[pct(x['prob']),x['method']] for x in d['candidates']],'Aktif X adayı yok.'))
    add('<details><summary>Marketler ve PAS gerekçeleri</summary>')
    add(table('Saat|Lig|Maç|Market|En olası|Filtre|Gerekçe',[fixture(x)+[x['market'],x['top'],x['pick'],x['reason']] for x in d['choices']]))
    add('</details><h3>İY/MS olasılıkları ve kadrolar</h3>')
    if not d['today']:
        add('<p>Günlük arşivde maç yok. Matris, maç öncesi kayıt oluştuğunda gösterilir.</p>')
    for row in d['today']:
        f=row['fixture']
        health=row['health']
        add('<details><summary>'+h(f['time']+' · '+f['home']+' – '+f['away'])+'</summary>')
        add(table('İY / MS|1|X|2',[[v]+[pct(row['q']['HTFT'][v+'/'+k]) for k in '1X2'] for v in '1X2']))
        add('<p>Doğrulanmış ilk 11 sayısı {lineups}/2 · Sakat {injury} · Cezalı {suspension} · Kadro dışı {excluded}</p>'.format(**health))
        add('<p>Sıfır, doğrulanmış bildirim bulunmadığını gösterir. Kadro verisi olasılıkları değiştirmez.</p></details>')
    add('</section><section id="canli"><h2>Canlı sonuçlar</h2><p>Bu ölçüm yalnızca güncel protokolü kapsar. Günlük listede doğrulanmış eski kayıtlar da yer alır. Eksik maç '+str(d['missing'])+' · Diğer protokol '+str(d['counts']['other'])+'</p>')
    for days in (7,30,90):
        add('<details><summary>Son '+str(days)+' gün</summary>')
        add(table('Market|Kapsam|Model|Adet|Doğru|Başarı',[[r['market'],r['mode'],r['model'],r['n'],r['hits'],pct(r['accuracy'])] for r in d['recent'] if r['days']==days],'Henüz sonuçlanmış canlı tahmin yok.'))
        add('</details>')
    add('<p>Son 30 günün seçim farkı nedeniyle askıya alınan marketler · '+h(', '.join(k for k,v in d['monitor'].items() if v['blocked']) or 'Yok')+'</p></section>')
    block=d['blocks'][-1]
    add('<section id="test"><h2>Geçmiş test</h2><p>{start} – {end} · {n} maç. Karşılaştırma her satırda aynı maçlara uygulanır. Filtre bir maçta birden fazla market içerebilir. Liste bunlardan en fazla birini tutar.</p>'.format(**block))
    test=d['test']
    for mode in ('Filtre','Liste','Tümü'):
        add('<h3>'+mode+'</h3>')
        rows=[]
        for m in LABELS:
            v=[r for r in test['scores'] if r['mode']==mode and r['market']==m]
            last=v[-1]
            rows.append([m,d['rules'][m]['model'],last['n'],pct(last['coverage']),*[pct(r['accuracy']) for r in v],last['hits']-v[0]['hits']])
        add(table('Market|Kaynak|Adet|Kapsama|'+'|'.join(NAMES)+'|Net / RC10',rows))
    add('<h3>Aynı maç ve marketlerde toplam sonuç</h3>')
    comparisons=[]
    for mode in ('Tümü','Filtre','Liste'):
        matched=[r for r in test['scores'] if r['mode']==mode]
        n=sum(r['n'] for r in matched if r['model']=='RC13')
        hits=[sum(r['hits'] for r in matched if r['model']==k) for k in NAMES]
        comparisons.append([mode,n,*hits,hits[-1]-hits[-2]])
    add(table('Kapsam|Tahmin|RC10 doğru|RC11 doğru|RC12 doğru|RC13 doğru|Net / RC12',comparisons))
    add('<h3>Olasılık kalitesi</h3>')
    add('<p>Logaritmik kayıptaki pozitif fark RC13 lehinedir. Üst sınır sıfırın altındaysa RC12 daha düşük kayıp vermiştir. Tarihsel ölçüm otomatik geçiş yapmaz.</p>')
    add(table('Market|RC12 eksi RC13|Alt sınır|Üst sınır',[[v['market']]+[round(v[k],5) if v[k] is not None else '—' for k in ('loss','low_loss','high_loss')] for v in test['audit'] if v['mode']=='Tümü' and v['against']=='RC12']))
    add('<h3>Beraberlik sinyali</h3>')
    add(table('Yöntem|Aday|Doğru|Başarı|Yakalama',[[n,v['signals'],v['hits'],pct(v['precision']),pct(v['recall'])] for n,v in [('RC13 denemesi',d['draw_trial']['candidate']),('Devrede · '+d['method'],d['draw']['active'])]]))
    add('<p>X sinyali ayrı değerlendirilir. En olası maç sonucu yönü değişmez.</p>')
    add('<details open><summary>Yön dağılımı</summary>')
    add(table('Market|Yön|Gerçek|En olası|Doğru|Filtre|Liste',[[r[k] for k in ('market','label','actual','top','hits','selected','listed')] for r in test['classes']]))
    add('</details></section><section id="kontrol"><h2>Denetim</h2><p>Haftalık yeniden örneklemeyle hesaplanan %95 aralıklar isabet farkını gösterir. Sekiz haftadan az veride aralık verilmez. Çoklu karşılaştırma düzeltmesi uygulanmadı.</p>')
    add(table('Market|Filtre adedi|Net / RC10|Alt sınır|Üst sınır',[[r['market'],r['n'],r['net'],pct(r['lo']),pct(r['hi'])] for r in test['audit'] if r['mode']=='Filtre' and r['against']=='RC10']))
    old=d['legacy']
    add('<p>Eski arşivde {records} maç ve {mismatches} İY/MS uyumsuzluğu var. En büyük fark {max_gap:.6f}. Tanısal kopyada kalan fark {projected_gap:.6f}. Özgün kayıtlar korundu. {snapshots}.</p><p>Eski arşivde yeniden örnekleme · {bootstrap} · {reproduced}/{eligible} uygun grup</p>'.format(**old))
    add('<h3>Veri dosyaları</h3>')
    for k,t in zip(('scores','classes','audit','checks','ranked','choices','candidates','recent'),('Skorlar','Yönler','Güven aralıkları','Eşikler','Liste','Kararlar','X adayları','Canlı sonuçlar')):
        add('<a href="rc13-'+k+'.csv">'+t+'</a> · ')
    add('<a href="rc13-status.json">JSON</a></section></main></body></html>')
    return ''.join(out)
