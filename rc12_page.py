"""Local Turkish report. No external assets or client-side data calls."""
from rc10_page import pct,num,esc,table,section
from rc12_metrics import NAMES

CSS="""
*{box-sizing:border-box}body{background:#edf3f6;color:#143048;font:15px/1.55 system-ui;margin:0}
main{max-width:1180px;margin:auto;padding:16px}header,section{padding:clamp(16px,3vw,30px);border-radius:16px;margin-bottom:16px;background:white}
header{background:#0e3046;color:#fff}small,nav a{color:#8ff0d6}small{letter-spacing:2px}h1,h2{line-height:1.2}
h1{font-size:clamp(26px,4vw,42px);margin:14px 0}h2{font-size:21px;margin:0 0 14px}h3{font-size:16px}
a,summary{color:#066961;font-weight:650;cursor:pointer}a{display:inline-block;margin:5px 14px 5px 0}
.flex{display:flex;flex-wrap:wrap;gap:12px}.pill{flex:1 1 158px;background:#21455d;padding:14px;border-radius:10px}
b{display:block;font-size:23px}strong{margin-right:18px}.scroll{overflow:auto}table{border-spacing:0;width:100%;font-size:14px;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #dee7ec;text-align:right;padding:9px}th{background:#f1f6f9}td:first-child,th:first-child{text-align:left}
tbody tr:hover{background:#edf9f6}details{margin-top:15px}.empty{color:#557288}article{flex:1 1 320px;min-width:0}
svg{width:100%;fill:#475e74;font-size:12px}.notice{padding:14px;background:#e4f5f1;border-left:4px solid #008070}
"""
COLORS=("#565f7a","#b85815","#3768b7","#007565")


def chart(d,m):
    s=f'<article><h3>{m}</h3><svg viewBox="0 0 420 240" role="img" aria-label="{m} kapsam ve isabet">'
    for t in range(0,101,20):
        y=205-1.8*t
        s+=f'<path d="M45 {y}H395" stroke="#d8e2e9"/><text x="37" y="{y+4}" text-anchor="end">%{t}</text>'
        s+=f'<text x="{45+3.5*t}" y="228" text-anchor="middle">%{t}</text>'
    for name,color in zip(NAMES,COLORS):
        pts=[x for x in d["curve"] if x["market"]==m and x["model"]==name]
        path=" ".join("%.3f,%.3f"%(45+350*x["coverage"],205-180*x["accuracy"]) for x in pts)
        s+=f'<polyline stroke="{color}" points="{path}" stroke-width="2.5" fill="none"/>'
        for r in pts:
            s+=f'<circle cx="{45+350*r["coverage"]}" cy="{205-180*r["accuracy"]}" r="3" fill="{color}"><title>{name} · {r["hits"]}/{r["n"]} · {pct(r["accuracy"])}</title></circle>'
    return s+"</svg></article>"


def render(d):
    t=d["test"]
    health=d["health"]
    end=d["blocks"][-1]
    h='<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RC12 · Günlük seçimler</title><style>'+CSS+'</style>'
    h+='<main><header><small>GÜNLÜK FUTBOL ANALİZİ　/　RC12</small><h1>Günlük seçimler</h1>'+esc(d["generated"][:16].replace("T"," "))+" TSİ · Package3 aktif · RC12 paralel deney"
    h+='<p class="flex">'
    for label,n in (("Bugünkü maç",len(d["today"])),("Başlamamış seçim",len(d["ranked"])),("Canlı market sonucu",d["settled"]),("Referansa dönen",sum(int(r["blocked"]) for r in d["monitor"].values()))):
        h+=f'<span class="pill"><b>{n}</b>{label}</span>'
    h+='</p><nav><a href="#model">Model seçimi</a><a href="#test">Geçmiş test</a><a href="#live">Canlı</a><a href="#source">Kaynaklar</a><a href="#files">Veriler</a></nav></header>'
    h+=section("Günün sıralaması","<p>Rapor hazırlanırken başlamamış maçlar. Sıralama, model olasılığı ile yön ve market isabetinin doğrulama alt sınırlarından en düşüğünü kullanır. Güven etiketi garanti vermez.</p>"+
        (table("Saat|Maç|Market|Seçim|Olasılık|Güven|Gerekçe",[[x["time"],x["home"]+" – "+x["away"],x["market"],x["pick"],pct(x["prob"]),x["confidence"],x["reason"]] for x in d["ranked"]])
        if d["ranked"] else '<p class="notice">Bu raporda başlamamış maçlar için uygun seçim yok.</p>'))
    for r in d["today"]:
        f=r["fixture"]
        c=r["context"]
        odds=c["odds"]
        note=f'İY beraberlik sinyali {"var" if r["half"] else "yok"} · MS beraberlik sinyali {"var" if r["draw"] else "yok"} · Doğrulanan eksik oyuncu {c["absences"]} · Kadrosu doğrulanan takım {c["lineups"]}/2'
        note+="<p>Eksik bilgi olasılıkları değiştirmez.</p>"
        if odds:
            note+="<p>"+esc(odds["source"])+" · Gözlem "+esc(odds["observed"][:16])+" · Marj "+pct(odds["margin"])+"</p>"
            note+=table("Yön|Oran|Marjsız|Model|Fark (puan)",[[k,odds["price"][i],pct(odds["rate"][i]),pct(r["q"]["1X2"][k]),round(odds["difference"][i]*100,2)] for i,k in enumerate("1X2")])
        else:
            note+="<p>Doğrulanmış güncel oran yok.</p>"
        note+=table("Market|Model|İlk|Seçim|Gerekçe",[[m,r["models"][m],v["top"],v["pick"],v["reason"]] for m,v in r["choices"].items()])
        h+=section(f["time"]+" · "+f["home"]+" – "+f["away"],note)
    h+='<div id="model"></div>'
    h+=section("Market bazında karar","<p>RC10 referans alınır. Aday her iki dönemde olasılık kaybını azaltmalı, Brier skorunu ve isabeti korumalıdır. Seçim filtresi ayrıca doğrulanır.</p>"+
        table("Market|Doğrulanan|Bugün|Eşik|30 gün N|Net doğru|Geri dönüş",[[m,v["validated"],v["model"],pct(d["rules"][m]["cut"]) if d["rules"][m]["enabled"] else "PAS",d["monitor"][m]["n"],d["monitor"][m]["net"],"Evet" if v["rollback"] else "Hayır"] for m,v in d["routes"].items()])+
        "<details><summary>Dönemler</summary>"+table("Aşama|Başlangıç|Bitiş|Maç",[[a,b["start"],b["end"],b["n"]] for a,b in zip(("Ayar","Kontrol 1","Kontrol 2","Test"),d["blocks"])])+"</details>")
    h+='<div id="test"></div>'
    h+=section("Geçmiş test · "+str(end["n"])+" maç","<p>Geçmiş verilerle yeniden oluşturulan tahminler. Eşikleri geçen RC12 seçimlerinde tüm modeller aynı karşılaşmalarda ölçülür. PAS olan marketlerde seçim yoktur.</p>"+
        table("Market|Seçilen|Kapsam|RC9|RC10|RC11|RC12",[
        [m,b["n"],pct(b["n"]/end["n"]),*[pct(v["accuracy"]) for v in t["equal"] if v["market"]==m and v["mode"]=="RC12 seçimleri"]]
        for b in t["equal"] if b["mode"]=="RC12 seçimleri" and b["model"]=="RC12" for m in [b["market"]]])+
        "<details><summary>İlk tercihler ve en düşük log loss</summary>"+table("Market|RC9|RC10|RC11|RC12|En düşük kayıp|Kayıp",
        [[v["market"],*[pct(r["accuracy"]) for r in t["scores"] if r["market"]==v["market"]],v["models"],num(v["loss"])] for v in t["leaders"]])+"</details>")
    h+=section("İsabet ve kapsam","<p>Yatay eksen kapsanan maç payını, dikey eksen isabeti gösterir. Her sürüm tüm maçları kendi ilk tercih olasılığıyla sıralar. Aynı sonuçlarda çizgiler örtüşür.</p>"+
        "".join(f'<strong style="color:{c}">● {n}</strong>' for n,c in zip(NAMES,COLORS))+
        '<div class="flex">'+chart(t,"1X2")+chart(t,"HTFT")+"</div>")
    h+=section("Beraberlik sinyalleri","<p>Bu sinyaller maç sonucu ve İY/MS seçimlerinden ayrı izlenir.</p>"+table("Sinyal|Etkin|Sinyal sayısı|Doğru|İsabet|Yakalama",
        [[label,"Evet" if x["enabled"] else "Hayır",v["signals"],v["hits"],pct(v["precision"]),pct(v["recall"])] for label,x in (("Maç sonu",d["draw"]),("İlk yarı",d["half"])) for v in [x["active"]]]))
    h+=section("RC10’a göre değişimler",table("Market|Değişen|Kazanılan|Kaybedilen|Net doğru",[[r[k] for k in ("market","changed","won","lost","net")] for r in t["delta"] if r["against"]=="RC10"])+
        "<details><summary>Yön güvenilirliği</summary>"+table("Market|Yön|Gerçek|İlk tercih|Doğru|İsabet|%95 alt sınır|Seçilen",[[r["market"],r["label"],r["actual"],r["n"],r["hits"],pct(r["precision"]),pct(r["lower"]) if r["n"] else None,r["selected"]] for r in t["classes"]])+"</details>")
    h+='<div id="live"></div>'+section("Canlı · Son 7, 14 ve 30 gün","<p>Yalnızca başlangıç öncesinde kaydedilen ve sonucu gelen ortak maçlar.</p>"+table("Gün|Market|Sürüm|Maç|Doğru|İsabet",[[r["days"],r["market"],r["model"],r["n"],r["hits"],pct(r["accuracy"])] for r in d["recent"]]))
    h+='<div id="source"></div>'+section("Kaynakların güncelliği",f'<p>Kaynak kontrolü (UTC) {esc(health["updated"])} · Eşleşmeyen kayıt {d["missing"]}</p>'+
        table("Kaynak|Kayıt|Kullanım",[["Geçmiş CSV",health["csv_count"],"Maç ve gol"],["Şut",health["shot_rows"],"Geçmiş maçlar"],["Tarihsel oran",health["priced"],"Zaman damgası yok · eğitim dışı"],["Fikstür oranı",health["price_rows"],"Eşleşirse karşılaştırma"],["Eksik oyuncu",health["absence_rows"],"Ham kayıt"],["İlk 11",health["lineup_rows"],"Ham kayıt"]])+
        "<details><summary>Liglerde son maç tarihi</summary>"+table("Lig|Son maç|İndirme",[[k,v,health["downloads"].get(k)] for k,v in sorted(health["latest"].items())])+"</details>")
    files={"picks":"Seçimler","scores":"Başarı","delta":"Değişimler","equal":"Ortak maçlar","curve":"Kapsam","classes":"Sınıflar","audit":"İstatistik","leaders":"Liderler","recent":"Canlı","checks":"Kontroller"}
    h+='<div id="files"></div>'+section("Veri dosyaları","".join(f'<a href="rc12-{k}.csv">{v}</a>' for k,v in files.items())+'<a href="rc12-status.json">JSON rapor</a>')
    return h+"</main></html>"
