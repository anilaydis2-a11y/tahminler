"""Self-contained HTML. Filtering is optional and no provider is queried by the browser."""
from collections import defaultdict
from html import escape
from piyasa_sources import PAGES,TR
from datetime import datetime

def h(x):
    return escape(str(x),quote=True)

def human(n):
    return f"{n:,}".replace(",",".")

def summary(m,option):
    if m=="Maç sonucu":
        return {"1":"1 · Ev sahibi","X":"X · Beraberlik","2":"2 · Deplasman"}.get(option,option)
    return option

def metric(r):
    n=human(r["value"])
    return n+". sırada" if r["unit"]=="sıra" else n+("+" if r["unit"]=="alt sınır" else "")+" kez"

def options(seq):
    return "".join('<option value="'+h(k)+'">'+h(k)+'</option>' for k in seq)

def group(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r["market"],r["option"]].append(r)
    return sorted(groups.items(),key=lambda item:-len(item[1]))

STYLE="""
:root{--ink:#152f49;--soft:#627489;--line:#dce5ed;--sea:#00695e;--blue:#1c4c97}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:#f3f6fa;color:var(--ink);font-variant-numeric:tabular-nums}
header{background:#102d49;color:white}main,.inner{max-width:1140px;margin:auto;padding:0 24px}
nav,.bar,.fixture,.stats,.tools,.sources,.badges{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
nav{gap:22px;border-bottom:1px solid #ffffff30;font-size:14px}nav a,nav b{padding:14px 0;color:#d5e3f3;text-decoration:none}
nav b{border-bottom:3px solid #60d7c5;color:white}a{color:var(--blue);text-underline-offset:3px}
.bar,.fixture{justify-content:space-between}h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,4vw,37px);letter-spacing:-1px;line-height:1.2}
.bar{padding:26px 0 42px}.bar p{color:#c6d8ea;margin-top:6px;font-size:14px}.time{color:#95ebd6;font-size:14px}
.stats{margin-top:-20px;gap:10px}.stats div,article,details,.tools,.empty{background:white;border:1px solid var(--line);border-radius:12px}
.stats div{padding:14px 18px;flex:1;min-width:128px;color:var(--soft);font-size:13px}.stats b{font-size:25px;line-height:1.2;color:var(--ink);display:block}
.tools{margin:16px 0 10px;padding:14px;align-items:end;gap:12px}.tools label{flex:1;min-width:145px;font-size:12px;font-weight:650;color:#476079}
input,select,button{display:block;font:14px system-ui;width:100%;height:39px;padding:0 10px;border-radius:7px;background:white;border:1px solid #bfcedc;color:var(--ink);margin-top:5px;min-width:0}
button{width:auto;cursor:pointer;font-weight:600;background:#eef4fa;border-color:transparent}button:hover{background:#dceaf7}button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #3184ce}
.note,small,footer{color:var(--soft);font-size:13px}.note{padding:4px 2px 12px}.demo{margin:16px 0 0;border-radius:8px;padding:10px 15px;color:#75470d;background:#fff1ce}
article{margin:0 0 14px;overflow:hidden}.fixture{background:#f8fafc;padding:15px 18px;gap:6px;border-bottom:1px solid var(--line)}
h2{font-size:18px;line-height:1.35}.fixture b{font-size:14px;color:var(--blue);margin-right:10px}
.offer{display:grid;grid-template-columns:26% 26% 1fr;align-items:center;padding:12px 18px;gap:10px;overflow-wrap:anywhere}
.offer+.offer{border-top:1px solid #ecf0f4}.offer>span{font-size:14px}.offer strong{font-size:15px}
.offer.multi{border-left:4px solid #168c7d;padding-left:14px;background:#f4fcfa}
.badges{gap:6px}.tag{display:flex;gap:6px;align-items:center;background:#ebf1f8;padding:5px 9px;border-radius:6px;font-size:12px}
.multi .tag{background:#def4ef;color:#075d55}.tag b{font-size:13px}.tail{padding:10px 18px 14px;margin:0;color:var(--blue);font-size:13px;background:none}
.empty{padding:28px 20px;margin:12px 0}.empty p{margin:7px 0;color:var(--soft)}details{padding:14px 16px;margin:0 0 16px}summary{cursor:pointer;font-weight:650}
.sources{align-items:stretch;margin:14px 0;gap:10px}.sources div{flex:1;min-width:145px;border:1px solid var(--line);border-radius:9px;padding:10px}
.sources span,.sources small{display:block;margin-top:4px}.sources span{font-size:13px}.ok{color:var(--sea)}.wait{color:#875318}
footer{padding:6px 0 28px}footer a{margin-right:16px}#count{float:right} [hidden]{display:none!important}
@media(max-width:700px){main,.inner{padding:0 12px}.bar{padding:18px 0 36px}.stats div{flex:1 0 42%;padding:10px 12px}.tools label{flex:1 0 42%;min-width:0}.tools{gap:8px;padding:10px}.offer{grid-template-columns:1fr 1fr;padding:10px 13px;gap:6px}.offer.multi{padding-left:9px}.badges{grid-column:1/-1}nav{gap:14px;font-size:13px}.fixture{padding:12px}#count{float:none;display:block}.tag{flex-wrap:wrap}.sources div{min-width:120px}h2{font-size:16px}.help,.bar p{display:none}.bar{padding:10px 0 28px;gap:3px}.stats div{display:flex;gap:7px;align-items:center;padding:6px 8px;font-size:12px}.stats b{font-size:19px}.demo{margin-top:10px;font-size:12px;padding:8px}.tools{margin:10px 0 2px}.tools input,.tools select{height:34px}.tools button{height:30px;margin:0}.note{padding:6px 0}details{font-size:13px;padding:10px;margin-bottom:9px}}
"""
SCRIPT="""
const $=s=>document.querySelector(s), all=(el,s)=>[...el.querySelectorAll(s)];
const norm=v=>v.toLocaleLowerCase('tr-TR').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replaceAll('ı','i').trim();
function update(){
 const search=norm($('#query').value),site=$('#site').value,market=$('#market').value,mode=$('#mode').value;
 let count=0;
 for(const match of all(document,'article')){
   const rows=all(match,'.offer'),btn=match.querySelector('button');
   let n=0;
   const eligible=norm(match.dataset.teams).includes(search);
   for(const row of rows){
     const tags=all(row,'.tag');
     const ok=eligible&&(!site||tags.some(t=>t.dataset.site===site))&&(!market||row.dataset.market===market)&&
        (!mode||(mode==='multi'&&tags.length>1)||(mode==='solo'&&tags.length===1));
     if(ok)n++;
     row.hidden=!ok||(n>4&&btn.dataset.open!=='1');
   }
   match.hidden=!eligible||(!n&&(rows.length>0||site||market||mode));
   if(!match.hidden)count++;
   btn.hidden=n<=4;
   btn.textContent=btn.dataset.open==='1'?'Daha az göster':'Diğer '+(n-4)+' seçeneği göster';
 }
 $('#count').textContent=count+' maç gösteriliyor';
 $('#none').hidden=count>0;
}
for(const el of all(document,'input,select'))el.addEventListener('input',update);
for(const btn of all(document,'.tail'))btn.onclick=()=>{btn.dataset.open=btn.dataset.open==='1'?'0':'1';update()};
$('#clear').onclick=()=>{for(const el of all(document,'input,select'))el.value='';for(const btn of all(document,'.tail'))btn.dataset.open='0';update()};
update();
"""

def render(d):
    demo=d["preview"]
    games=d["matches"]
    markets=sorted({r["market"] for g in games for r in g["rows"]})
    present=sum(bool(g["rows"]) for g in games)
    distinct=sum(len(group(g["rows"])) for g in games)
    multi=sum(len(items)>1 for g in games for k,items in group(g["rows"]))
    stamp=datetime.fromisoformat(d["generated"]).astimezone(TR).strftime("%d.%m.%Y · %H.%M TSİ")
    nav='<a href="index.html">Günlük analiz</a><a href="rc13.html">RC13</a>' if not demo else "<span>Günlük Futbol Analizi</span>"
    out=['<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Piyasa Tahminleri · Günlük Futbol Analizi</title><style>',STYLE,'</style></head><body><header><div class="inner"><nav>',nav,'<b aria-current="page">Piyasa Tahminleri</b></nav><div class="bar"><div><h1>Piyasa Tahminleri</h1><p>Maç öncesinde hangi bahis seçenekleri öne çıkıyor?</p></div><span class="time">',stamp,'</span></div></div></header><main><div class="stats">']
    add=out.append
    for n,title in ((len(games),"Örnek maç" if demo else "Analiz edilen maç"),(present,"Veri bulunan maç"),(distinct,"Farklı seçenek"),(multi,"En az iki kaynakta")):
        add(f'<div><b>{n}</b>{title}</div>')
    add('</div>')
    if demo:
        add('<p class="demo"><b>Örnek ekran · 26 Aralık 2026</b> &nbsp; Football-Data fikstürüyle eşleştirilen 25 Aralık tarihli kaynak görüntüsü. Bu kayıtlar canlı RC13 arşivine eklenmedi.</p>')
    if games:
        add('<div class="tools"><label>Takım veya lig<input type="search" id="query" placeholder="Takım ara"></label>')
        add('<label>Kaynak<select id="site"><option value="">Tüm kaynaklar</option>'+options(PAGES)+'</select></label>')
        add('<label>Bahis türü<select id="market"><option value="">Tüm türler</option>'+options(markets)+'</select></label>')
        add('<label>Görünürlük<select id="mode"><option value="">Tüm seçenekler</option><option value="multi">En az iki kaynak</option><option value="solo">Tek kaynak</option></select></label><button id="clear">Temizle</button></div>')
        add('<div class="note"><b id="count" aria-live="polite"></b> <span class="help">Birden çok kaynakta görünen seçenekler yeşil renkle öne çıkar. Kaynak filtresi, eşleşen seçeneğin diğer kaynaklarını da gösterir.</span></div>')
        add('<div id="none" class="empty" hidden>Bu filtrelere uyan maç bulunamadı.</div>')
    else:
        add('<div class="empty"><h2>Bugün için analiz edilmiş maç bulunmuyor</h2><p>RC13 maç öncesi tahmin kaydettiğinde, eşleşen piyasa tercihleri burada görünecek.</p></div>')
    add('<details'+(' open' if not present else '')+'><summary>Kaynak durumu ve verilerin anlamı</summary><div class="sources">')
    for site,v in d["sources"].items():
        cls="ok" if v["status"]=="Alındı" else "wait"
        add(f'<div><a href="{PAGES[site]}" target="_blank" rel="noopener noreferrer">{h(site)}</a><span class="{cls}">{h(v["status"])}</span><small>{h(v["mode"])} · {v["linked"]} eşleşme</small></div>')
    add('</div><p class="note">Adet, kaynağın ilgili seçenek için bildirdiği oynanma sayısıdır. “+” alt sınırı gösterir. Misli’de futbol listesindeki sıra kullanılır. Kaynakların ölçüm dönemleri ve kapsamları farklı olabilir. Değerler toplanmaz ve kazanma olasılığına çevrilmez. Listede görünmeyen seçeneklerin talebi bilinmiyor.</p></details>')
    for game in games:
        desc=game["home"]+" – "+game["away"]
        groups=group(game["rows"])
        status="Maç öncesi arşiv" if game["started"] else "Maç öncesi"
        add(f'<article data-teams="{h(desc+" "+game["league_code"])}"><div class="fixture"><h2><b>{h(game["time"])}</b>{h(desc)}</h2><small>{h(game["league_code"])} · {status} · {len(groups)} seçenek</small></div>')
        if not groups:
            add('<p style="padding:14px 18px" class="note">Bu maç için doğrulanmış piyasa tercihi yok. Kaynak durumunu yukarıdan kontrol edebilirsin.</p>')
        for (market,option),rows in groups:
            cls="offer multi" if len(rows)>1 else "offer"
            add(f'<div class="{cls}" data-market="{h(market)}"><span>{h(market)}</span><strong>{h(summary(market,option))}</strong><div class="badges">')
            for r in rows:
                when=datetime.fromisoformat(r["observed"]).astimezone(TR).strftime("%d.%m %H.%M")
                add(f'<span class="tag" data-site="{h(r["site"])}" title="Gözlem {when} TSİ">{h(r["site"])} <b>{h(metric(r))}</b></span>')
            add('</div></div>')
        add('<button class="tail" hidden>Diğer seçenekler</button></article>')
    add('<footer><p>Popülerlik yalnızca kaynakların yayımladığı listeleri yansıtır. Model seçimleri bu verilerden etkilenmez. Tüm saatler Türkiye saatidir.</p><br><a href="piyasa.csv" download>CSV indir</a><a href="piyasa.json" download>JSON indir</a></footer></main>')
    if games:
        add('<script>'+SCRIPT+'</script>')
    return "".join(out)+'</body></html>'
