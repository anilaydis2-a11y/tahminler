"""Offline Turkish direction report."""
from html import escape
from rc3_page import CSS,table,pct,fmt
from rc4_daily import LABELS
from rc7_page import fold,num

NAMES={"top":"İlk tercih","relative":"Göreli yön","signal":"Yön sinyali","selection":"Seçim"}
MARKETS={"1X2":"Maç sonucu","HTFT":"İY/MS","BTTS":"KG Var/Yok"}


def tr(k):
    return {"yes":"Var","no":"Yok","over":"Üst","under":"Alt",None:"—"}.get(k,k)


def market(k):
    return MARKETS.get(k,k.replace("OU ","Gol ").replace("CORNER ","Korner "))


def diff(v):
    if v is None:
        return "—"
    return f'<span class="{"positive" if v>0 else "negative" if v<0 else ""}">{v:+d}</span>'


def scores(data,scope,mode):
    rows=[]
    for r in data["scores"]:
        if (r["scope"],r["mode"])!=(scope,mode):
            continue
        bar="" if not r["n"] else f'<i style="width:{round(65*r["share"])}px;background:{"#be641f" if r["warning"] else "#128572"}"></i>'
        rows.append([market(r["market"]),f'{r["hits"]} / {r["n"]}',pct(r["accuracy"]),pct(r["coverage"]),
                     tr(r["constant"]),diff(r["net"]),diff(r["net_local"]),r["distinct"],tr(r["dominant"]),
                     bar+pct(r["share"]),num(r["logloss"])])
    return table("Market|Doğru / adet|İsabet|Kapsam|Sabit|Fark|Lig farkı|Yön sayısı|En sık|Pay|Log loss",rows)


def classes(data,scope,m):
    rows=[r for r in data["classes"] if r["scope"]==scope and r["market"]==m]
    lookup={(r["mode"],r["label"]):r for r in rows}
    view=[]
    for k in LABELS[m]:
        if ("top",k) not in lookup:
            continue
        a,b,c,d=[lookup[mode,k] for mode in NAMES]
        view.append([tr(k),a["observed"],fmt(a["expected"],1),a["picks"],a["hits"],pct(a["recall"]),
                     b["picks"],f'{c["hits"]} / {c["picks"]}',f'{d["hits"]} / {d["picks"]}',num(a["brier"])])
    return table("Yön|Gerçek|Beklenen|İlk tercih|Doğru|Yakalama|Göreli yön|Sinyal isabeti|Seçim isabeti|Brier",view)


def render(data):
    d=data["model"]
    x=d["draw_test"]
    total=d["blocks"][-1]
    half=next(r for r in data["scores"] if r["scope"]=="season" and r["mode"]=="selection" and r["market"]=="HTFT")
    page=f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RC9 · Tahmin yönleri</title>
<style>{CSS}
header{{background:#102e45}}nav{{display:flex;gap:12px 20px;flex-wrap:wrap}}header a{{color:#a6f4dc}}
header nav{{margin-top:20px}}.positive{{color:#06624a;font-weight:650}}.negative{{color:#af412c;font-weight:650}}
.scroll{{max-height:500px}}th{{position:sticky;top:0}}.notice{{border-left:4px solid #bd7337;background:#fff5e8;padding:12px}}
.cardnote{{color:#4a6172;font-size:13px}}.kicker{{color:#147360;font-size:12px;letter-spacing:1.4px;font-weight:bold}}
</style><main><header><b>RC9 · {data['day']} · PARALEL DENEY</b>
<h1>Tahmin yönleri, beraberlik ve İY/MS</h1>
Package3 aktif. RC9 kararları ayrı arşivleniyor.
<nav><a href="#day">Günün maçları</a><a href="#live">Canlı takip</a><a href="#season">Yön çeşitliliği</a>
<a href="#draw">Beraberlik</a><a href="#half">İY/MS</a><a href="#files">Veriler</a></nav></header>
<div class="cards"><article>Maç öncesi kayıt<strong>{data['counts']['fixtures']}</strong>RC9 arşivi</article>
<article>Doğrulanmış sonuç<strong>{data['settled']}</strong>Canlı market sayısı</article>
<article>Beraberlik sinyali<strong>{pct(x['precision'])}</strong>Sezon testi · {x['signals']} sinyal</article>
<article>İY/MS seçim isabeti<strong>{pct(half['accuracy'])}</strong>Sezon testi · {pct(half['coverage'])} kapsam</article></div>
<section id="day"><h2>Günün maçları</h2>
<p>İlk tercih en yüksek olasılıktır. Göreli yön, ligdeki geçmiş sıklığına kıyasla en çok yükselen sonuçtur. Sinyal gözlem amaçlıdır. Seçim için ilk tercih ile sinyalin aynı olması ve doğrulama koşullarının sağlanması gerekir.</p>"""
    if not data["today"]:
        page+='<p class="notice">Bugün için uygun bir maç öncesi kayıt yok.</p>'
    if data["missing"]:
        page+=f'<p>Eksik RC8 kaydı bulunan maç sayısı {data["missing"]}.</p>'
    for item in data["today"]:
        f=item["fixture"]
        body='<p>Beraberlik olasılığı '+pct(item["q"]["1X2"]["X"])+'. Ayrı X sinyali '+('var.' if item["x"] else 'yok.')+'</p>'
        body+=table("Market|İlk tercih|Olasılık|Göreli yön|Olasılık|Lig tabanı|Yön sinyali|Seçim",[
            [market(m),tr(v["pick"]),pct(v["probability"]),tr(v["relative"]),pct(v["relative_p"]),
             pct(v["base"]),tr(v["signal"]),tr(v["selection"])] for m,v in item["choices"].items()])
        body+=table("İY/MS|Olasılık",[[k,pct(v)] for k,v in item["q"]["HTFT"].items()])
        page+=fold(f["time"]+" · "+f["home"]+" – "+f["away"],body)
    page+='</section><section id="live"><h2>Canlı takip</h2>'
    if data["settled"]:
        ld=data["live_draw"]
        page+=f'<p>X sinyalinde {ld["signals"]} sinyalden {ld["hits"]} doğru. Gerçekleşen beraberlik sayısı {ld["observed"]}.</p>'
        page+=fold("Aynı maçlarda ilk tercihler",table("Market|Model|Adet|Doğru|İsabet|Log loss",[
            [market(v["market"]),v["model"],v["n"],v["hits"],pct(v["accuracy"]),num(v["loss"])] for v in data["paired"]]))
        for mode,name in NAMES.items():
            page+=fold(name,scores(data,"live",mode))
        page+=fold("Canlı İY/MS sınıfları",classes(data,"live","HTFT"))
    else:
        page+='<p>Henüz doğrulanmış RC9 sonucu yok. Aşağıdaki geçmiş testler canlı istatistiğe eklenmez.</p>'
    page+=fold("Package3 arşivi · mevcut yön dağılımı",scores(data,"Package3","top"))+"</section>"
    page+=f"""<section id="season"><div class="kicker">2025/26 · {total} MAÇ</div><h2>Yön çeşitliliği ve referans farkı</h2>
<p>Fark aynı satırlarda sabit tercihe kıyasla ek doğru sayısını gösterir. Lig farkı her ligin ayrı referansını kullanır. Referanslar eğitim döneminde belirlenir. En az 30 tercihte %90 ve üzeri yoğunlaşma turuncuyla gösterilir.</p>"""
    page+=scores(data,"season","top")
    for mode in ("selection","signal","relative"):
        page+=fold(NAMES[mode],scores(data,"season",mode))
    page+='<p class="notice">Daha fazla yön seçmek isabeti düşürebilir. Özellikle göreli yönü ve izleme sinyalini maç sonucu tercihi olarak yorumlamayın.</p>'
    for m in list(LABELS)[2:]:
        page+=fold(market(m),classes(data,"season",m))
    page+='</section><section id="draw"><h2>Beraberlik · bağımsız X sinyali</h2>'
    page+=f"""<p>Sezon testinde {x["observed"]} beraberliğin {x["hits"]} tanesi yakalandı. Yanlış sinyal sayısı {x["signals"]-x["hits"]}. İsabet {pct(x["precision"])}, yakalama {pct(x["recall"])}. Eşik {pct(d["cut"])}. Canlı izleme {'açık' if d["enabled"] else 'kapalı'}.</p>
<p>X sinyali doğrudan beraberlik olasılığına bakar. Yön sinyali ise üç olasılığı lig tabanlarına göre karşılaştırır.</p>"""
    page+=classes(data,"season","1X2")
    page+=fold("X olasılık modelleri",table("Model|Log loss|Brier|AUC",[
        [escape(k),num(v["logloss"]),num(v["brier"]),num(v["auc"])] for k,v in d["draw_models"].items()]))
    page+='</section><section id="half"><h2>İY/MS · dokuz sınıf</h2>'
    page+=classes(data,"season","HTFT")
    page+='<p>Beklenen sayı sınıf olasılıklarının toplamıdır. Yakalama sütunu gerçekleşen sınıfın ilk tercih olarak kaç kez doğru bilindiğini oran olarak gösterir.</p>'
    page+=fold("İY/MS modelleri",table("Model|İsabet|Log loss|Brier",[
        [escape(k),pct(v["accuracy"]),num(v["logloss"]),num(v["brier"])] for k,v in d["half_models"].items()]))
    page+=fold("Ayrı doğrulama döneminde karışım seçimi",table("Model|Temel kayıp|Karışım kaybı|Karar",[
        [name,num(v["reference"]),num(v["candidate"]),"Karışım" if v["accept"] else "Temel"] for name,v in
        [("Beraberlik",d["draw_guard"]),("İY/MS",d["half_guard"])]]))
    page+='</section><section id="files"><h2>Veriler</h2><nav>'
    for k,label in (("directions","Yönler"),("classes","Sınıflar"),("picks","Günlük"),("rules","Eşikler"),("paired","Canlı karşılaştırma")):
        page+=f'<a href="rc9-{k}.csv">{label}</a>'
    return page+'<a href="rc9-status.json">Tüm sonuçlar</a></nav></section></main></html>'
