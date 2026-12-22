"""Self-contained experiment report."""
from html import escape
from rc3_page import CSS,fmt,pct,table

NAMES = {"1X2":"Maç sonucu","HTFT":"İY/MS","draw":"Beraberlik","low":"0 veya 1 gol","BTTS":"Karşılıklı gol",
         **{"OU "+k:"Gol "+k for k in ("1.5","2.5","3.5")},
         **{"CORNER "+k:"Korner "+k for k in ("8.5","9.5","10.5")}}
MODELS = {"Poisson":"Poisson","RC5":"RC5","Logistic":"Lojistik","Conditional":"Koşullu devreler",
          "Nine":"Dokuz sınıf","Team NB":"Takım varyansı","Dixon-Coles":"Dixon–Coles"}


def render(d):
    data = {(r["model"],r["market"]):r for r in d["benchmark"]}
    n = d["rows"]["2526"]
    cards = [(n,"Test maçı"),(len(d["today"]),"Bugünkü arşiv"),(d["counts"].get("fixtures",0),"Paralel kayıt"),
             (d["counts"].get("pending",0),"Bekleyen tahmin")]
    page = f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>RC5 • Paralel model sonuçları</title><style>{CSS}h3{{font-size:17px}}h2{{line-height:1.25}}details p{{overflow-wrap:anywhere}}
    .pos{{color:#006947}}.neg{{color:#a23e1b}}</style><main><header><b>GÜNLÜK FUTBOL ANALİZİ &nbsp; / &nbsp; RC5 P0</b>
    <h1>Paralel model sonuçları</h1>{escape(d['date'])} · Aktif motor Package3 · Otomatik geçiş kapalı</header>"""
    page += '<div class="cards">'+''.join(f'<article><strong>{v}</strong>{k}</article>' for v,k in cards)+'</div>'
    page += '<section><h2>Bugünün maç öncesi tahminleri</h2><p>RC5 olasılıkları deney amaçlıdır. X sütunları iki modelin beraberlik olasılığını gösterir.</p>'
    if not d["today"]:
        page += "<p>Bugün için başlama saatinden önce kaydedilmiş tahmin bulunmuyor.</p>"
    for r in d["today"]:
        f = r["fixture"]
        page += '<h3>'+escape(f["time"]+" · "+f["home"]+" – "+f["away"])+'</h3>'
        page += table("Model|1|X|2|0–1 gol|KG Var|9,5 korner üst",[
            (label,*(pct(q["1X2"][k]) for k in "1X2"),pct(q["OU 1.5"]["under"]),pct(q["BTTS"]["yes"]),pct(q["CORNER 9.5"]["over"]))
            for label,q in (("Package3",r["package3"]),("RC5",r["rc5"]))])
        cmp = r["components"]
        page += f"""<p>Birleştirme öncesi modeller · Bağımsız X {pct(cmp['draw'])} · Dixon–Coles X {pct(cmp['dc_draw'])} · Düşük skor {pct(cmp['low'])} · Korner saçılım katsayısı {fmt(cmp['dispersion'],4)}</p>"""
        page += '<details><summary>Dokuz İY/MS olasılığı</summary>'+table("İY/MS|Package3|RC5",
            [(k,pct(r["package3"]["HTFT"][k]),pct(v)) for k,v in r["rc5"]["HTFT"].items()])+'</details>'
    page += '</section><section><h2>Package3 ile ileriye dönük karşılaştırma</h2>'
    if d["paired"]:
        page += table("Market|Ortak maç|Package3 kayıp|RC5 kayıp|Package3 isabet|RC5 isabet",[
             (NAMES[r["market"]],r["rc5"]["n"],fmt(r["package3"]["logloss"],5),fmt(r["rc5"]["logloss"],5),
              pct(r["package3"]["accuracy"]),pct(r["rc5"]["accuracy"])) for r in d["paired"]])
    else:
        page += "<p>İki modelin de maç öncesinde tahmin verdiği ilk sonuçlar bekleniyor.</p>"
    page += f"""<p>Eşleşmeyen tahmin sayısı {d['counts'].get('unmatched',0)}. Önceki protokollerden ayrı tutulan maç sayısı {d['counts'].get('other_protocol',0)}.</p></section>
    <section><h2>2025/26 sezonu · {n} maç</h2>
    <p>Referans bağımsız Poisson modelidir. Eğitim 2022/23 ve 2023/24, ayar 2024/25. Daha düşük log loss daha iyidir. Pozitif fark RC5 lehinedir. Son sütun haftalık bloklarla hesaplanan yaklaşık %95 güven aralığıdır. Sıfırı kapsayan aralıklar üstünlük göstermiyor.</p>"""
    out = []
    for k in NAMES:
        r = data["RC5",k]
        color = "pos" if r["gain"]>=0 else "neg"
        out.append([NAMES[k],fmt(data["Poisson",k]["logloss"],5),fmt(r["logloss"],5),
                    '<span class="'+color+'">'+fmt(r["gain"],5)+'</span>',pct(r["accuracy"]),
                    fmt(r["ci_low"],5)+" … "+fmt(r["ci_high"],5) if r["ci_low"] is not None else "—"])
    page += table("Market|Poisson|RC5|Fark|RC5 isabet|Güven aralığı",out)
    page += '<p>0 veya 1 gol, 1,5 alt ile aynı olaydır. Beraberlik satırında isabet, %50 eşiğiyle beraberlik ve beraberlik dışı sonuçların ikisini de ölçer.</p>'
    page += '<details><summary>Model bileşenlerinin ayrı sonuçları</summary>'+table("Bileşen|Market|Log loss|Brier|AUC",
        [(MODELS[r["model"]],NAMES[r["market"]],fmt(r["logloss"],5),fmt(r["brier"],5),
          fmt(r["auc"],4) if r["auc"] is not None else "—") for r in d["benchmark"]])+'</details></section>'
    page += '<section><h2>Beraberlik seçimi</h2><p>İlk seçim, X olasılığının hem 1 hem 2 karşısında ilk sırayı aldığı maçları gösterir. İkili sınıflandırıcı yalnızca X olasılığı üretir. AUC değeri 0,50 civarında olduğunda sıralama gücü sınırlıdır.</p>'
    page += table("Model|Beklenen|Gerçekleşen|İlk seçim|Doğru X|En yüksek X|AUC",
           [(MODELS[r["model"]],fmt(r["expected"],1),r["observed"],r["selected"] if r["selected"] is not None else "—",
             r["hits"] if r["hits"] is not None else "—",pct(r["max_p"]),fmt(r["auc"],4) if r["auc"] is not None else "—") for r in d["draw"]])+'</section>'
    page += '<section><h2>İlk yarı ve maç sonucu</h2>'+table("İY/MS|Beklenen|Gerçekleşen|İlk seçim|Doğru|Brier",
       [(r["label"],fmt(r["expected"],1),r["observed"],r["selected"],r["correct"],fmt(r["brier"],4))
        for r in d["htft"] if r["model"]=="RC5"])+'</section>'
    w = d["parameters"]
    page += f"""<section><h2>Model ayarları</h2><p>Dixon–Coles ρ {fmt(w['rho'],5)}. Düşük skor ağırlığı {pct(w['low'])}, beraberlik ağırlığı {pct(w['draw'])}.
    Koşullu devre modeliyle birleştirilen dokuz sınıflı modelin ağırlığı {pct(w['nine'])}, sıcaklık {fmt(w['temperature'],2)}.
    Korner dağılımında takım varyansının ağırlığı {pct(w['variance'])}.</p>
    <p>Geçmiş testte takım formu yalnızca önceki günlerin sonuçlarıyla güncellenir. Tarihsel CSV'ler sonradan düzeltilmiş olabilir. Sonuçlar keşif amaçlıdır.</p></section></main></html>"""
    return page
