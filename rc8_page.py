"""Portable Turkish report with links to the paired audit tables."""
from html import escape
from rc3_page import CSS,table,pct,fmt
from rc7_page import fold,num,pick

def render(d):
    s=d["model"]
    a=s["draw"]
    c=s["corner_selected"]
    status=d["counts"]
    page=f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RC8 · Futbol analizi</title><style>{CSS}
nav{{display:flex;gap:16px;flex-wrap:wrap}}header nav{{margin-top:20px}}header a{{color:#baffdf}}
.scroll{{max-height:500px}}th{{position:sticky;top:0}}.ok{{color:#006651;font-weight:600}}
</style><main><header><b>GÜNLÜK FUTBOL ANALİZİ · {d['day']}</b>
<h1>RC8 seçim ve veri kontrolü</h1>Package3 aktif · RC8 paralel izleniyor · Otomatik geçiş kapalı
<nav><a href="#today">Kararlar</a><a href="#models">Modeller</a><a href="#live">Canlı performans</a>
<a href="#data">Kaynaklar</a><a href="#past">Geçmiş testler</a></nav></header>
<div class="cards"><article>Bugünkü maç<strong>{len(d["today"])}</strong></article>
<article>Sonuçlanan tahmin<strong>{d["settled"]}</strong></article>
<article>Bekleyen tahmin<strong>{status["pending"]}</strong></article>
<article>Eksik devre skoru takibi<strong>{d["health"]["waiting"]}</strong></article></div>
<section id="today"><h2>Üç modelin ortak seçimleri</h2>
<p>Package3, RC6 ve Form7 aynı seçimi yaptığında ve filtreler izin verdiğinde gösterilir. Bir maçtaki seçimler ortak skora veya aynı korner toplamına bağlı olabilir. Yıldız maç başına tek önceliği gösterir.</p>"""
    common=[[r["time"],escape(r["home"]+" – "+r["away"]),r["market"],pick(r),pct(r["confidence"]),
             "★" if r["priority"] else ""] for r in d["picks"] if r["agree"] and r["pick"]!="PAS"]
    page+=table("TSİ|Karşılaşma|Market|Tercih|Olasılık|Öncelik",common) if common else "<p>Uygun ortak seçim bulunmuyor.</p>"
    if d["missing"]:
        page+=f'<p>RC7 kaydı eşleşmeyen maç sayısı {d["missing"]}.</p>'
    for r in d["today"]:
        f=r["fixture"]
        msg=f'<p>Seçim sayısı {r["exposure"]}. Aynı skor veya korner grubundaki seçim çifti sayısı {r["overlap"]}. X olasılığı {pct(r["draw"])}. Sinyal '+("var" if r["signal"] else "yok")+'.</p>'
        page+=fold(f["time"]+" · "+f["home"]+" – "+f["away"],msg+table("Market|Karar|Güven|Eşik|Ortak|PAS nedeni",[
            [m,pick(v),pct(v["confidence"]),pct(v["cut"]),"Evet" if v["agree"] else "Hayır",v["reason"] or "—"]
            for m,v in r["choices"].items()]))
    page+='</section><section id="models"><h2>Market ağırlıkları</h2><p>Ağırlıklar son 90 günlük ortak kayıtlardan hesaplanır. İlk 60 sonuç ve beş maç günü dolana kadar Package3 kullanılır. Geri dönüş, bağlantılı marketlere de uygulanır.</p>'
    page+=table("Market|Ortak sayı|Package3|RC6|Form7|Eşik|Ek model|Durum",[
        [m,v["paired7"],*[pct(x) for x in v["weights"].values()],pct(v["cut"]),"Açık" if v["specialist"] else "İzleme",
         "Geri dönüş" if v["rollback"] else "Geçici PAS" if v["blocked"] else "PAS" if v["cut"] is None else "İzleme"]
        for m,v in d["policy"].items()])
    page+='</section><section id="live"><h2>İleri dönem performansı</h2><p>Günlük pencereler bugün hariç hesaplanır. Aday model geri dönüş sırasında da sınanır. Sıralama ortalama log loss değerine göredir. Küçük örneklemler belirleyici kabul edilmez.</p>'
    if not d["settled"]:
        page+="<p>Henüz sonuçlanmış RC8 tahmini yok.</p>"
    else:
        page+=f'<p>Birden fazla sonuçlanan seçimi olan {d["risk"]["multi"]} maçın {d["risk"]["multi_loss"]} tanesinde en az iki seçim yanlış çıktı.</p>'
        for key,name,cols,titles in (("weekly","Haftalık sıralama",["week"],"Hafta"),
                                      ("matrix","Lig ve market matrisi",["league","market"],"Lig|Market"),
                                      ("favorites","Package3 favorisine göre maç sonucu",["favorite"],"Favori")):
            page+=fold(name,table(titles+"|Sıra|Model|Adet|İsabet|Log loss"+("|Haftalık fark" if key=="weekly" else ""),[
                [*[escape(v[k]) for k in cols],v["rank"],v["model"],v["n"],pct(v["accuracy"]),num(v["loss"])]
                +([pct(v["change"])] if key=="weekly" else []) for v in d[key]]))
        groups={"tümü":"Tümü","selected":"Seçilen","agree":"Üç model aynı","priority":"Maç başına tek","high":"Yüksek güven"}
        page+=fold("30, 60 ve 90 günlük değişim",table("Gün|Grup|Model|Adet|İsabet|Log loss",[
            [v["days"],groups[v["group"]],v["model"],v["n"],pct(v["accuracy"]),num(v["loss"])] for v in d["rolling"]]))
        page+=fold("Package3 ile eşleştirilmiş doğrulama",table("Market|Adet|Hafta|Fark|Alt sınır|Üst sınır|p|İnceleme",[
            [v["market"],v["n"],v["weeks"],pct(v["delta"]),pct(v["delta_lo"]),pct(v["delta_hi"]),num(v["p"]),
             "Önerildi" if v["recommend"] else "Bekle"] for v in d["validation"]]))
        page+=fold("Yüksek güvenli hatalar · gözlenen koşullar",table("Tarih|Maç|Market|Seçim|Sonuç|İşaretler",[
            [v["day"],escape(v["match"]),v["market"],v["pick"],v["actual"],v["flags"]] for v in d["errors"]]))
    page+='</section><section id="data"><h2>Veri kaynakları</h2>'
    page+=table("Kaynak|Durum|Kayıt veya çağrı",[[r["source"],r["state"],r["count"]] for r in d["health"]["checks"]])
    for r in d["health"]["results"]["rows"]:
        page+='<p>'+escape(r["key"])+' · '+escape(r["state"])+' · '+escape("–".join(map(str,r.get("half",[]))))+'</p>'
    page+=f"""</section><section id="past"><h2>Uzman modeller · {s['test']['X']['n']} maç</h2>
<p>2025/26 sezonu. X sinyali {a['signals']} maçta verildi. {a['hits']} doğru, isabet {pct(a['precision'])}, yakalanan beraberlik oranı {pct(a['recall'])}.</p>
<p>10,5 korner eşiği {pct(s['corner_cut'])}. Seçilen {c} maçta {s['corner_hits']} doğru. İsabet {pct(s['corner_hits']/c if c else None)}.</p>
<p>İlk iki sütun ayrı doğrulama dönemine aittir. Kalibrasyon yalnız log loss düşerse ve Brier kötüleşmezse kullanılır.</p>"""
    page+=table("Model|Önce|Sonra|Kalibrasyon|Test kaybı",[[k,num(v["before"]),num(v["after"]),"Uygulandı" if v["accepted"] else "Kapalı",num(s["test"][k]["logloss"])] for k,v in s["guard"].items()])
    page+=fold("Package3 arşivi · RC7 filtresinin geriye dönük kontrolü",table("Market|Adet|İsabet|Seçilen|İsabet|Kapsam",[
        [v["market"],v["total"],pct(v["before"]),v["n"],pct(v["after"]),pct(v["coverage"])] for v in d["filter"]]))
    page+='</section><section><h2>Veri dosyaları</h2><nav>'
    for k,name in (("picks","Kararlar"),("matrix","Matris"),("weekly","Haftalık"),("rolling","Dönemler"),("validation","Doğrulama"),("favorites","Favoriler"),("errors","Hatalar"),("filter","Filtre")):
        page+=f'<a href="rc8-{k}.csv">{name}</a>'
    return page+'<a href="rc8-status.json">Tüm veriler</a><a href="rc8-sources.json">Kaynaklar</a></nav></section></main></html>'
