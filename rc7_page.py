"""Self-contained RC7 report, usable directly from the extracted artifact."""
from html import escape
from rc3_page import CSS,table,pct,fmt
from rc4_daily import LABELS


def num(x):
    return "—" if x is None else fmt(x,4)


def interval(r):
    return "—" if r["lo"] is None else pct(r["lo"])+" – "+pct(r["hi"])


def fold(title,body):
    return '<details><summary>'+escape(title)+'</summary>'+body+'</details>'


def band_table(rows):
    names = {"all":"Tümü","selected":"Seçilen","high":"Yüksek güven"}
    return table("Filtre|Grup|Model|Doğru / adet|İsabet|Kapsam",[
        [r["selector"],names[r["band"]],r["model"],f'{r["hits"]} / {r["n"]}',pct(r["accuracy"]),pct(r["coverage"])]
        for r in rows])


def pick(t):
    return {"over":"Üst","under":"Alt","yes":"Var","no":"Yok"}.get(t["pick"],t["pick"])


def render(d):
    sample = d["example"]
    label = "ÖRNEK RAPOR · GEÇMİŞ FİKSTÜR" if sample else "MAÇ ÖNCESİ ARŞİV"
    n = d["counts"]["pending"]
    alerts = sum(r["status"]=="pause" for r in d["policy"].values())
    rows,top = [],[]
    for r in d["today"]:
        f = r["fixture"]
        match = f['time']+" · "+f['home']+" – "+f['away']
        items = []
        for m in LABELS:
            p = r["choices"]["Package3"][m]
            t = r["choices"]["RC7"][m]
            for name,u in (("Package3",p),("RC7",t)):
                if u["high"]:
                    top.append([escape(match),m,name,pick(u),pct(u["calibrated"]),u["bin_n"]])
            items.append([m,pick(p),pct(p["cut"]),t["source"],"Farklı" if t["conflict"] else "Aynı",
                          pick(t),pct(t["cut"]),pct(t["confidence"]),pct(t["calibrated"]),t["reason"] or "—"])
        text = "<p>Bağımsız beraberlik olasılığı "+pct(r["draw"])+". "+("X sinyali var." if r["signal"] else "X sinyali yok.")+"</p>"
        rows.append(fold(match,text+table("Market|Package3|P3 eşik|Kaynak|Tercihler|RC7|Eşik|Ham|Düzeltilmiş|PAS nedeni",items)))
    page = f"""<!doctype html><html lang="tr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RC7 · Günlük futbol analizi</title><style>{CSS}
nav{{display:flex;gap:16px;flex-wrap:wrap}}header a{{color:#c0fff0}}header nav{{margin-top:20px}}
.scroll{{max-height:540px}}th{{position:sticky;top:0}}.note{{background:#fff4dc;padding:12px;border-radius:9px;color:#7b4700}}
</style><main><header><b>{label} · {escape(d["day"])}</b><h1>Günün seçimleri ve model takibi</h1>
Package3 aktif · RC7 paralel izleniyor · Otomatik model değişimi kapalı
<nav><a href="#best">Yüksek güven</a><a href="#games">Maçlar</a><a href="#track">İzleme</a>
<a href="#week">Haftalık</a><a href="#past">Geçmiş testler</a></nav></header>
<div class="cards"><article>Bugünkü kayıt<strong>{len(rows)}</strong></article><article>Canlı sonuç<strong>{d["settled"]}</strong></article>
<article>Sonuç bekleyen<strong>{n}</strong></article><article>Geçici PAS<strong>{alerts}</strong></article></div>
<section id="best"><h2>Yüksek güvenli seçimler</h2>"""
    if sample:
        page+='<p class="note">Örnek maçlar sonradan hesaplandı. Bu dosya canlı tahmin arşivine yazılmadı.</p>'
    page += (table("Maç|Market|Filtre|Seçim|Düzeltilmiş|Benzer kayıt",sorted(top,key=lambda r:r[0]))
             if top else "<p>Güven ve örneklem koşullarını karşılayan seçim bulunmuyor.</p>")
    page += """<p>En az 40 benzer gerçekleşmiş tahmin, en az %70 düzeltilmiş güven ve %55 Wilson alt sınırı aranır. Güven oranı gelecekteki başarıyı garanti etmez.</p></section>
<section id="games"><h2>Maç kararları</h2><p>Saatler Türkiye saatidir. Package3 filtresi bağımsız çalışır. Kaynak sütunu RC7 için tutarlılık düzeltmesinden önce seçilen modeli gösterir. Beraberlik sinyali ayrı bir deneydir.</p>"""
    page += "".join(rows) or "<p>Bugün için uygun kayıt yok.</p>"
    if d["missing"]:
        page += f'<p>Uyumlu RC6 kaydı eksik olan maç sayısı {d["missing"]}.</p>'
    page += '</section><section id="track"><h2>Market seçimi ve sapma kontrolü</h2><p>Yeterli geçmiş oluşana kadar Package3 kullanılır. Son 7 günün performansı önceki 28 günle karşılaştırılır. Geçici PAS yalnız RC7 seçimlerini etkiler.</p>'
    states = {"insufficient":"Veri bekleniyor","ok":"Normal","pause":"<em>Geçici PAS</em>"}
    page += table("Market|Genel|Ayrışmada|Ortak|Ayrışan|7 gün|28 gün|Durum",[
        [m,v["leader"],v["different"],v["support"],v["disputes"],v["recent"],v["prior"],states[v["status"]]]
        for m,v in d["policy"].items()])
    page += "<h3>Model değişikliği önerileri</h3>"
    rec = [r["market"]+" · "+r["model"] for r in d["comparison"] if r["recommend"]]
    page += "<p>"+(" / ".join(rec) if rec else "Tüm kanıt koşullarını karşılayan aday yok.")+"</p>"
    if d["settled"]:
        page += fold("Aynı seçim gruplarında canlı performans",band_table(d["performance"]))
        page += fold("Model bazlı isabet ve eşleştirilmiş test",table("Market|Model|Adet|İsabet|%95 Wilson|Log loss|Hafta|İsabet farkı|%95 fark aralığı|p",[
            [r["market"],r["model"],r["n"],pct(r["accuracy"]),interval(r),num(r["loss"]),r.get("weeks","—"),
             pct(r.get("delta")),"—" if r.get("delta_lo") is None else pct(r["delta_lo"])+" / "+pct(r["delta_hi"]),num(r.get("p"))]
            for r in d["comparison"]]))
    else:
        page += "<p>Doğrulanmış ortak canlı sonuç bekleniyor.</p>"
    page += """<p>Farklar Package3’e göredir. Eşleştirilmiş testler ISO haftalarını birlikte değerlendirir. Tek model aralıkları yaklaşık değerlerdir.</p>
</section><section id="week"><h2>Haftalık değerlendirme</h2>"""
    page += table("Pazartesi|Hafta|Model|Sonuç|İsabet|RC7 seçimi|Seçilenlerde isabet",[
        [r["start"],"Geçmiş" if r["complete"] else "Sürüyor",r["model"],r["n"],pct(r["accuracy"]),r["selected"],pct(r["selected_accuracy"])] for r in d["weekly"]])
    page += '</section><section id="past"><h2>Package3 filtresinin geçmiş testi</h2><p>Her maç gününden önceki tarihlere ait sonuçlar kullanıldı. Sonradan gelen veri düzeltmeleri testi etkileyebilir. Küçük gruplarda oranlar oynaktır.</p>'
    page += band_table(d["replay"])
    a = d["form"]
    b = a["draw"]
    page += f"""</section><section><h2>Form7 · 2025/26 sezon testi</h2>
<p>{a['test']} maçta ayrı beraberlik eşiği {pct(a['draw_cut'])}. Verilen {b['signals']} sinyalin {b['hits']} tanesi doğru. İsabet {pct(b['precision'])}, yakalanan beraberlik oranı {pct(b['recall'])}.</p>
<p>İY/MS sınıf düzeltmesi öncesi log loss {num(a['ht_before']['logloss'])}, sonrası {num(a['markets']['HTFT']['logloss'])}. Daha düşük değer daha iyidir.</p>"""
    page += table("Market|İsabet|Log loss|Brier",[[m,pct(v["accuracy"]),num(v["logloss"]),num(v["brier"])] for m,v in a["markets"].items()])
    l = d["legacy"]
    page += f"""</section><section><h2>Eski İY/MS kayıtları</h2><p>{l['total']} karşılaştırmada düzeltmeden önce {l['before']}, türetilen tabloda {l['after']} uyumsuzluk var. İlk kayıtlar saklanır. Eski denetim bu nedenle uyarı vermeye devam edebilir.</p>
<nav>"""+' '.join(f'<a href="rc7-{k}.{ext}">{name}</a>' for k,ext,name in [
        ("picks","csv","Kararlar"),("policy","csv","Sapma"),("models","csv","İstatistikler"),
        ("weekly","csv","Haftalık rapor"),("legacy","csv","İY/MS düzeltmeleri"),("status","json","Tüm sonuçlar")])
    return page+"</nav></section></main></html>"
