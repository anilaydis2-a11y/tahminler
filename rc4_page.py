"""Self-contained Turkish report. Static HTML works offline."""
from html import escape
from pathlib import Path
from rc3_page import CSS,fmt,pct,table,score


def tables(d,lg):
    cats = [r for r in d["categories"] if r["league"]==lg]
    draws = [r for r in cats if r["label"]=="X"]
    body = '<h2>Beraberlik</h2>'
    if draws:
        r = draws[0]
        body += f"""<p>{r['n']} maçın {r['observed']} tanesi berabere bitti. Olasılıkların toplamı {fmt(r['expected'],2)} beraberliğe karşılık geliyor.
        X ilk seçimde {r['selected']}, ikinci sırada {r['second']} kez yer aldı. En yüksek X olasılığı {pct(r['max_p'])}.
        Beraberlik için Brier skoru {fmt(r['brier'],4)}.</p>"""
        if r["max_p"]<1/3:
            body += "<p>Üç sonucun olasılıkları toplamı 1 olduğundan en yüksek olasılık en az %33,33 olur. Bu örneklemde X hiçbir maçta bu düzeye ulaşmadı.</p>"
        body += table("X olasılık aralığı|Maç|Ortalama olasılık|Beraberlik|Gerçekleşme",
            [(f"%{round(x['low']*100)} – %{round(x['high']*100)}",x["n"],pct(x["p"]),x["observed"],pct(x["rate"]))
            for x in d["draw_bins"] if x["league"]==lg])
    else:
        body += "<p>Sonuç bekleniyor.</p>"
    body += '<h2>İlk yarı / maç sonucu</h2><p>Beklenen sayı her kombinasyona verilen olasılıkların toplamıdır. Çizgi, oranın hesaplanamadığını belirtir.</p>'
    body += table("İY/MS|Beklenen|Gerçekleşen|İlk seçim|Doğru|Seçim isabeti|Yakalama oranı|Brier",
        [(r["label"],fmt(r["expected"],1),r["observed"],r["selected"],r["hits"],pct(r["precision"]),pct(r["recall"]),fmt(r["brier"]))
         for r in cats if r["market"]=="HTFT"])
    body += '<h2>Seçimler neden tek yönde?</h2><p>En yüksek olasılık ilk seçim olur. İki seçenekli bir markette aynı seçeneğin en düşük olasılığı bile %50 üzerindeyse her maçta o seçenek kazanır. Turuncu, en az %95 seçim yoğunluğu demektir.</p>'
    data = []
    for r in d["directions"]:
        if r["league"]!=lg:
            continue
        name = {"under":"Alt","over":"Üst","yes":"Var","no":"Yok"}.get(r["top"],r["top"])
        label = escape(name)+" · "+str(r["count"])+"/"+str(r["n"])
        if r["concentration"]:
            label = "<em>"+label+"</em>"
        data.append([escape(r["market"]),label,pct(r["min_p"]),pct(r["mean_p"]),pct(r["max_p"]),
                     pct(r["observed"]/r["n"]),r["near"],fmt(100*r["vs_fixed"],2)])
    body += table("Market|En sık seçim|En düşük|Ortalama|En yüksek|Gerçekleşme|Yakın maç|Fark (puan)",data)
    return body+'<p>Yakın maçlarda ilk iki olasılık arasındaki fark en fazla 5 puandır. Son sütun, modelin isabeti ile her maçta en sık seçimi kullanmanın isabeti arasındaki farktır. Bu karşılaştırma geriye dönüktür.</p>'


def render(d):
    daily = d["today"]
    corners = d["corners"]
    solved = sum(x["state"]=="resolved" for x in corners)
    page = f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>RC4 • Tahmin analizi</title><style>{CSS}h2{{margin-top:24px}}section h2:first-child{{margin-top:0}} summary{{font-size:16px}}</style>
    <main><header><b>GÜNLÜK FUTBOL ANALİZİ &nbsp; / &nbsp; V4.0 RC4</b><h1>Olasılıklar ve seçimler</h1>
    {escape(d['date'])} · Package3 · {d['archives']} arşivlenmiş maç</header>
    <section><h2>Günün maçları</h2><p>Maç öncesi kaydedilen olasılıklar. Aşağıdaki performans hesaplarında yalnızca sonuçlanmış tahminler kullanılır.</p>"""
    if daily:
        page += table("Karşılaşma|TSİ|MS|X olasılığı|X sırası|İY/MS|İY/MS olasılığı",
            [(escape(x["home"]+" – "+x["away"]),escape(x["time"]),x["pick"],pct(x["p_draw"]),
              x["draw_rank"],x["htft_pick"],pct(x[x["htft_pick"]])) for x in daily])
    else:
        page += "<p>Bugün için kayıt yok.</p>"
    page += "</section><section>"+tables(d,"Tümü")+"</section><section><h2>Liglere göre ayrıntılar</h2>"
    for league in sorted({r["league"] for r in d["directions"]}-{"Tümü"}):
        page += "<details><summary>"+escape(league)+"</summary>"+tables(d,league)+"</details>"
    page += f'</section><section><h2>Korner kaynak kontrolü</h2><p>{len(corners)} uyuşmazlığın {solved} tanesinde iki kaynak aynı sayıyı verdi. Açık uyuşmazlıklar günlük sonuç raporunda korner isabetine katılmaz.</p>'
    data = []
    for x in corners:
        k = x["key"]
        link = f'<a href="{escape(x["url"])}">{score(x["espn"])}</a>' if x["url"] else "—"
        data.append([escape(k[3]+" – "+k[4]),escape(k[1]),score(x["cache"]),score(x["football_data"]),
                     link,score(x["chosen"]) if x["chosen"] else "İncelenecek"])
    page += table("Maç|Tarih|Önbellek|Football-Data|ESPN|Raporda",data)
    page += '<p>ESPN verileri 22 Aralık 2026 tarihinde doğrulandı. Kaynak değerleri korunur. Yalnızca rapor hesaplaması uzlaşma kararını kullanır.</p></section></main></html>'
    (Path("docs")/"rc4.html").write_text(page,encoding="utf8")
    p = Path("docs/index.html")
    old = p.read_text(encoding="utf8")
    if 'href="rc4.html"' not in old:
        anchor = '<a href="rc3.html">'
        if anchor not in old:
            raise ValueError("Missing RC3 navigation")
        p.write_text(old.replace(anchor,'<a href="rc4.html">RC4 analizi</a> · '+anchor,1),encoding="utf8")
