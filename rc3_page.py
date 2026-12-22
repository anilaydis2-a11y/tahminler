"""Self-contained report, including local offline preview."""
from html import escape
from pathlib import Path
from datetime import datetime

CSS = """
*{box-sizing:border-box}body{background:#f0f4f6;color:#132f42;margin:0;font:15px/1.55 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{margin:auto;width:min(1180px,94%);padding:26px 0 50px}header{background:#113444;color:white;padding:28px;border-radius:18px}
b{color:#62e4bd;letter-spacing:1.4px;font-size:12px}h1{font-size:clamp(25px,4vw,38px);margin:6px 0}h2{font-size:20px;margin:0 0 8px}
section,article{background:white;border:1px solid #dbe5eb;border-radius:14px;padding:20px;margin-top:16px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}article{color:#536775;font-size:14px}
strong{display:block;font-size:26px;color:#113444}p{color:#475d6c;margin:8px 0 14px}a{color:#056451}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:right;white-space:nowrap;padding:9px 10px;border-bottom:1px solid #e6edf1}
th{background:#edf3f5;font-weight:600;color:#3d5464}td:first-child,th:first-child{text-align:left}tr:hover{background:#f5faf9}
i{display:inline-block;height:7px;border-radius:5px;background:#16836f;margin-right:8px;vertical-align:middle}
summary{cursor:pointer;padding:10px 0;font-weight:600}details{margin-top:10px}em{color:#8f4b08;background:#fff2d8;border-radius:6px;padding:3px 6px;font-style:normal}
@media(max-width:730px){.cards{grid-template-columns:1fr 1fr;gap:6px}article,section,header{padding:14px}strong{font-size:22px}article{margin-top:8px}td,th{padding:8px}}
"""

def fmt(value,n=3):
    return f"{value:.{n}f}".replace(".",",")


def pct(x):
    return "—" if x is None else "%"+fmt(x*100,2)


def table(header,rows):
    return ('<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(k)+'</th>' for k in header.split("|"))+
            '</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>')


def market_table(batch):
    values = []
    for r in sorted(batch,key=lambda x:-x["accuracy"]):
        share = pct(r["share"])
        top = {"over":"Üst","under":"Alt","yes":"Var","no":"Yok"}.get(r["top"],r["top"])
        lead = escape(top)+" · "+share
        if r["share"]>=.95:
            lead = "<em>"+lead+"</em>"
        values.append([escape(r["market"]),str(r["correct"])+"/"+str(r["n"]),
                       f'<i style="width:{round(70*r["accuracy"])}px"></i>'+pct(r["accuracy"]),lead,r["paired"],
                       pct(r["model"]),pct(r["reference"]),fmt(100*r["delta"],2) if r["paired"] else "—",
                       fmt(r["brier"]),fmt(r["loss"]),pct(r["ece"])])
    return table("Market|Doğru|İsabet|En sık seçim|Ortak n|Model|Referans|Fark (puan)|Brier|Log loss|ECE",values)


def score(s):
    return "–".join(map(str,s)) if s else "—"


def render(d):
    f = d["fixtures"]
    stamp = datetime.fromisoformat(f["reference"]).strftime("%d.%m.%Y · %H.%M")
    n = d["settled"]
    cards = [(d["games"],"Sonuçlanan maç"),(str(d["correct"])+" / "+str(n),"Doğru tahmin"),
             (pct(d["correct"]/n if n else None),"Genel isabet"),(d["total"]-n,"Bekleyen tahmin")]
    page = f"""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RC3 • Günlük futbol analizi</title><style>{CSS}</style><main><header><b>GÜNLÜK FUTBOL ANALİZİ &nbsp; / &nbsp; V4.0 RC3</b>
<h1>Veri ve tahmin denetimi</h1>{stamp} TSİ &nbsp; · &nbsp; Aktif model {escape(d['version'])}</header>"""
    page += '<div class="cards">'+''.join(f'<article><strong>{v}</strong>{label}</article>' for v,label in cards)+'</div>'
    page += f"""<section><h2>Market performansı</h2><p>{len(d['dates'])} sonuç günü var. Referans, önceki maç günlerinde en sık gerçekleşen sonucu seçer.
    İlk gün karşılaştırma dışında kalır. Model, referans ve fark sütunları aynı maçları kullanır. Turuncu hücreler tek seçimin payının en az %95 olduğunu gösterir.</p>"""
    leagues = sorted({r["league"] for r in d["markets"]})
    for name in ["Tümü"]+[x for x in leagues if x!="Tümü"]:
        body = market_table([r for r in d["markets"] if r["league"]==name])
        page += body if name=="Tümü" else "<details><summary>"+escape(name)+"</summary>"+body+"</details>"
    page += """<p>Brier ve log loss olasılık hatasını, ECE güven ile gerçekleşme arasındaki farkı ölçer. Aynı markette düşük değer daha iyidir. Küçük örneklemlerde sonuçlar değişebilir.</p></section>"""
    page += '<section><h2>Fikstür karşılaştırması</h2><p>ESPN ile '+str(f["leagues"])+' lig tarandı. Başlamamış maçlarda arşiv '+str(f["local"])+', ESPN '+str(f["external"])+', eşleşen '+str(f["matched"])+'. '
    page += ('İki liste uyuşuyor. Bu kontrol iki kaynakta da eksik olan maçları saptayamaz.' if f["all_agree"] else 'Tam eşleşme doğrulanamadı.')+'</p>'
    labels = dict(matched="Eşleşti",ambiguous="Belirsiz",external_only="Yalnız ESPN",local_only="Yalnız arşiv",time_conflict="Saat farkı")
    def names(items):
        return "<br>".join(escape(h+" – "+a+" · "+t) for h,a,t in items) or "—"
    page += table("Lig|Arşiv|ESPN|Durum",[(escape(r["league"]),names(r["local"]),names(r["espn"]),labels[r["state"]]) for r in f["rows"]])
    if f["errors"]:
        page += "<p>Kaynak uyarıları • "+escape(str(f["errors"]))+"</p>"
    page += '</section><section><h2>Geçmiş maçların sonuçları</h2>'
    for r in d["results"]:
        name = escape(" – ".join(r["key"].split("|")[2:]))
        note = "İnceleme gerekiyor • "+escape(r["state"])
        if r["state"]=="postponed":
            note = "16 Ocak 2027’ye ertelendi. Eski tarihin 9 tahmini değerlendirme dışında."
        elif r["state"] in ("filled","verified"):
            note = "İlk yarı "+score(r["expected_ht"])+" · Maç sonu "+score(r["expected_ft"])
        if r.get("corner_conflict"):
            note += ". Ham korner sayıları farklı. Güncel karar RC4 panelinde. Önbellek "+score(r["cache_corners"])+", Football-Data "+score(r["source_corners"])+"."
        page += f'<p><a href="{escape(r["source"])}">{name}</a> &nbsp; {note}</p>'
    page += f'<p>Eski sonuç önbelleğinde tamamlanmamış maç sayısı {d["cache"]}. Ertelenen maçlar ayrı tutulur.</p></section>'
    page += '<section><h2>Package3 ve Package4</h2><p>Ortak arşivdeki maçların log loss değerleri karşılaştırılır. Pozitif fark Package4 lehinedir. Otomatik model geçişi kapalı.</p>'
    page += table("Market|Ortak tahmin|Package3|Package4|Fark",[(escape(r["market"]),r["n"],fmt(r["package3"],5),fmt(r["package4"],5),fmt(round(r["delta"],6),6)) for r in d["pairs"]])
    page += '</section><section><h2>Veri bütünlüğü</h2><p>İY/MS olasılıkları maç sonu sonucuna göre toplandığında 1X2 ile aradaki mutlak fark denetlenir. Tolerans 0,0000001.</p>'
    models = dict(champion="Eski deney · temel",challenger="Eski deney · aday",production="Aktif üretim")
    page += table("Model|Maç|Uyumsuz|En büyük fark",[(models[k],v["n"],v["mismatches"],pct(v["max_gap"])) for k,v in d["gaps"].items()])
    checks = d["bootstrap"]
    page += '<p>'+("Haftalık bootstrap kontrolünde uyuşan grup sayısı "+str(sum(x["matched"] for x in checks))+"/"+str(len(checks)) if checks else "Haftalık bootstrap için henüz uygun grup yok.")+' Geçmiş eğitim verilerinin anlık kopyaları bulunmadığından veri sızıntısı tümüyle dışlanamıyor.</p>'
    page += '<details><summary>Orijinal denetim kayıtları ('+str(len(d["alerts"]))+')</summary>'+''.join('<p>'+escape(" · ".join(r.values()))+'</p>' for r in d["alerts"])+'</details></section></main></html>'
    docs = Path("docs")
    (docs/"rc3.html").write_text(page,encoding="utf8")
    path = docs/"index.html"
    old = path.read_text(encoding="utf8")
    if 'href="rc3.html"' not in old:
        mark = '<a href="fixture-reliability.html">'
        link = '<a href="rc3.html">RC3 denetimi</a> · '
        new = old.replace(mark,link+mark,1) if mark in old else old.replace("<body>","<body>"+link,1)
        path.write_text(new,encoding="utf8")
