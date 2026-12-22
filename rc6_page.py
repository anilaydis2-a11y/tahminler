"""Offline, static RC6 dashboard."""
from html import escape
from rc3_page import CSS,table,pct,fmt
from rc4_daily import LABELS


def number(x):
    return "—" if x is None else fmt(x,5)


def delta(x):
    return "—" if x is None else f"{x*100:+.2f}".replace(".",",")+" puan"


def fold(title,body):
    return "<details><summary>"+escape(title)+"</summary>"+body+"</details>"


def totals(rows):
    n = sum(r["n"] for r in rows)
    hits = sum(r["hits"] for r in rows)
    total = sum(r["total"] for r in rows)
    return [str(hits)+" / "+str(n),pct(hits/n if n else None),pct(n/total if total else None)]


def block(d,scope):
    t = [r for r in d["results"] if r["scope"]==scope]
    if not t:
        return "<p>Sonucu doğrulanmış ortak tahmin bekleniyor.</p>"
    models = list(dict.fromkeys(r["model"] for r in t))
    out = []
    for b,title in (("all","Tümü"),("selected","PAS sonrası"),("high","Yüksek güven")):
        out.extend([[title,name,*totals([r for r in t if r["band"]==b and r["model"]==name])] for name in models])
    body = table("RC6 filtresi|Model|Doğru / tahmin|İsabet|Kapsam",out)
    body += "<p>Her filtre içinde modeller aynı satırlarda ölçülür. Bir maç dokuz tahmine kadar katkı verir.</p>"
    for b,title in (("high","Yüksek güven paneli"),("selected","PAS sonrası"),("all","Tüm tahminler")):
        body += fold(title,table("Market|Model|Doğru / tahmin|İsabet|Kapsam|Log loss|Brier",[
            [r["market"],r["model"],*totals([r]),number(r["logloss"]),number(r["brier"])]
            for r in t if r["band"]==b]))
    for i,a in enumerate(models):
        for b in models[i+1:]:
            body += fold(a+" ve "+b+" · aynı ve farklı seçimler",
                         table("Market|Seçim|Adet|Pay|"+a+" isabet|"+b+" isabet",[
                             [r["market"],"Aynı" if r["same"] else "Farklı",r["n"],pct(r["share"]),
                              pct(r["accuracy_a"]),pct(r["accuracy_b"])] for r in d["agreement"]
                             if r["scope"]==scope and r["a"]==a and r["b"]==b]))
    for k,title in (("day","Günlük"),("week","Haftalık"),("month","Aylık")):
        body += fold(title+" değişim · RC6 seçilenler",table("Başlangıç|Seçim / toplam|İsabet|Fark|Kapsam|Fark",[
            [r["start"],str(r["n"])+" / "+str(r["total"]),pct(r["accuracy"]),delta(r["delta"]),
             pct(r["coverage"]),delta(r["coverage_delta"])] for r in reversed(d["periods"])
            if r["scope"]==scope and r["period"]==k]))
    return body


def render(d):
    diag = d["diagnostics"]
    alerts = sum(r["status"]=="warning" for r in d["drift"])
    pending = d["counts"].get("pending",0)
    head = f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RC6 · Tahmin ve performans</title><style>{CSS}
nav{{display:flex;flex-wrap:wrap;gap:16px;padding-top:16px}}header a{{color:#b5f9e6}}
.tag{{font-weight:650;color:#056451}}.scroll{{max-height:560px}}th{{position:sticky;top:0}}
</style><main><header><b>GÜNLÜK FUTBOL ANALİZİ · {escape(d['date'])}</b>
<h1>RC6 seçim ve performans</h1>Package3 aktif · RC5 ve RC6 paralel izleniyor
<nav><a href="#today">Günün kayıtları</a><a href="#live">Canlı sonuçlar</a>
<a href="#replay">Ortak maçlar</a><a href="#test">Sezon testi</a><a href="#rules">Eşikler</a>
<a href="#drift">Sapma kontrolü</a></nav></header>
<div class="cards"><article>Bugünkü maç kaydı<strong>{len(d['today'])}</strong></article>
<article>Bekleyen tahmin<strong>{pending}</strong></article>
<article>Sonuçlanan canlı tahmin<strong>{d['live_events']}</strong></article>
<article>Uyarı veren market<strong>{alerts}</strong></article></div>
<section id="today"><h2>Bugünün maç öncesi kayıtları</h2>
<p>Saatler Türkiye saatidir. PAS, güven eşiğinin karşılanmadığını gösterir. Yüksek güven her marketin kendi dağılımına göredir.</p>"""
    for data in d["today"]:
        f = data["fixture"]
        title = f["time"]+" · "+f["home"]+" – "+f["away"]
        cells = []
        for m,(pick,high) in data["choices"].items():
            q = data["predictions"]
            p = q["RC6"][m]
            label = {"under":"Alt","over":"Üst","yes":"Var","no":"Yok"}
            def top(name):
                k = max(q[name][m],key=q[name][m].get)
                return label.get(k,k)
            cells.append([m,top("Package3"),top("RC5"),top("RC6"),pct(max(p.values())),
                          "PAS" if pick=="PAS" else '<span class="tag">'+label.get(pick,pick)+'</span>',
                          "Yüksek" if high else "—"])
        head += fold(title,table("Market|Package3|RC5|RC6 en olası|Olasılık|Karar|Güven",cells))
    if not d["today"]:
        head += "<p>Bugün için maç öncesi kayıt bulunmuyor.</p>"
    head += '</section><section id="live"><h2>Canlı karşılaştırma</h2><p>Yalnızca üç modelin maçtan önce arşivlendiği ve sonucu doğrulanan satırlar.</p>'+block(d,"live")+'</section>'
    head += f"""<section id="replay"><h2>Ortak geçmiş · {d['replay_fixtures']} maç</h2>
<p>Package3 maç öncesi kayıtlarından alındı. RC5 ve RC6 geçmiş verilerle yeniden hesaplandı. Bu tabloda {d['replay_events']} sonuç var. Sonradan düzeltilen veriler tahminleri etkileyebilir.</p>"""+block(d,"replay")+"</section>"
    head += f"""<section id="test"><h2>2025/26 sezon testi · {d['sizes']['test']} maç</h2>
<p>Package3 bu sezonu eğitimde kullandı. RC5 ve RC6 için dönem dışı simülasyon yapıldı. Log loss ve Brier değerlerinde düşük sonuç daha iyidir.</p>"""+block(d,"season")
    head += f"""<h3>Beraberlik ve İY/MS</h3><p>{diag['observed']} beraberlik gerçekleşti. RC6'da X toplam {diag['draw_first']} kez ilk tercih oldu. En yüksek X olasılığı {pct(diag['max_draw'])}. Ayrı beraberlik modelinin ağırlığı {pct(d['params']['draw'])}, koşullu geçişin ağırlığı {pct(d['params']['transition'])}.</p>"""
    head += table("Bileşen|Log loss|Brier|AUC",[[k,number(v["logloss"]),number(v["brier"]),number(v["auc"])] for k,v in diag["checks"].items()])
    head += fold("İY/MS ilk seçim dağılımı",table("Sınıf|Adet",diag["ht_first"].items()))+"</section>"
    head += '<section id="rules"><h2>Market eşikleri ve lig kalibrasyonu</h2><p>Son iki sütun 2024/25 seçim dönemine aittir. Uygun eşik bulunmazsa tüm seçimler PAS olur.</p>'
    head += table("Market|Seçim eşiği|Yüksek güven|Seçim / toplam|İsabet",[
        [m,pct(v["cut"]),pct(v["high"]),str(v["support"])+" / "+str(v["n"]),pct(v["accuracy"])]
        for m,v in d["thresholds"].items()])
    head += fold("Liglere göre sıcaklık katsayıları",table("Lig|"+"|".join(LABELS),[
        ["Genel" if k=="all" else escape(k),*[fmt(v[m]) for m in LABELS]] for k,v in d["temps"].items()]))
    head += fold("Kalibrasyonun sezon testine etkisi",table("Market|Log loss iyileşmesi",[
        [m,number(v)] for m,v in diag["calibration_gain"].items()]))+"</section>"
    head += '<section id="drift"><h2>Otomatik sapma kontrolü</h2><p>Son 7 tamamlanmış gün önceki 28 günle karşılaştırılır. En az 40 ve 120 canlı sonuç ile 3 ve 10 farklı maç günü gerekir. Log loss artışı 0,10 veya mutlak kapsam farkı 20 puana ulaştığında uyarı verilir.</p>'
    status = {"insufficient":"Veri bekleniyor","ok":"Normal","warning":"<em>Uyarı</em>"}
    head += table("Market|7 gün|28 gün|Log loss farkı|Kapsam farkı|Durum",[
        [r["market"],r["recent"],r["prior"],number(r["loss_delta"]),delta(r["coverage_delta"]),status[r["status"]]]
        for r in d["drift"]])
    return head+"""</section><section><h2>Veri dosyaları</h2><p>Dönem farkları önceki takvim dönemine göredir. Henüz tamamlanmayan dönemler değişebilir. Boş ölçümler çizgiyle gösterilir.</p>
<nav>"""+' '.join(f'<a href="rc6-{k}.{ext}">{label}</a>' for k,ext,label in [
        ("results","csv","Sonuçlar"),("thresholds","csv","Eşikler"),("agreement","csv","Uyum"),
        ("periods","csv","Dönemler"),("drift","csv","Sapma"),("status","json","Tüm veriler")])+"</nav></section></main></html>"
