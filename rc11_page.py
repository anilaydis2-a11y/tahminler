"""Standalone RC11 report with offline coverage curves."""
from rc10_page import pct, num, esc, table, section
from rc11_metrics import NAMES

MAIN=("1X2","HTFT")
COLORS=("#57647c","#af5703","#007468")


def chart(data,m):
    rows=[r for r in data if r["market"]==m]
    if not rows:
        return ""
    s=f'<article><h3>{m}</h3><svg viewBox="0 0 430 249" role="img" aria-label="{m} kapsam ve isabet">'
    for t in range(0,101,20):
        y=207-1.82*t
        s+=f'<path d="M45 {y}H401" stroke="#d8e2e9"/><text x="36" y="{y+4}" text-anchor="end">%{t}</text>'
        s+=f'<text x="{45+3.56*t}" y="229" text-anchor="middle">%{t}</text>'
    for name,color in zip(NAMES,COLORS):
        part=[r for r in rows if r["model"]==name]
        points=[(45+356*r["coverage"],207-182*r["accuracy"]) for r in part]
        path=" ".join(f"{x:.2f},{y:.2f}" for x,y in points)
        s+=f'<polyline stroke="{color}" points="{path}" stroke-width="2.6" fill="none"/>'
        for (x,y),r in zip(points,part):
            s+=f'<circle cx="{x}" cy="{y}" r="3.5" fill="{color}"><title>{name} · {r["hits"]}/{r["n"]} · {pct(r["accuracy"])}</title></circle>'
    return s+"</svg></article>"


def shared(d):
    return table("Market|Liste|Model|Maç|Doğru|İsabet",[
        [x["market"],x["mode"],x["model"],x["n"],x["hits"],pct(x["accuracy"])]
        for x in sorted(d["shared"],key=lambda r:(r["market"],r["mode"])) if x["market"] in MAIN])


def results(d):
    return table("Market|Tür|Maç|İsabet|Kapsam|Baskın|Pay|Net doğru",[
        [x["market"],x["mode"],x["n"],pct(x["accuracy"]),pct(x["coverage"]),x["dominant"],pct(x["share"]),x["net"]]
        for x in d["scores"] if x["model"]=="RC11"])


def changes(d):
    return table("Market|Rakip|Liste|Maç|Değişen|Kazanılan|Kaybedilen|Net",[
        [x[k] for k in ("market","against","mode","n","changed","won","lost","net")]
        for x in d["diff"] if x["market"] in MAIN])


def render(d):
    season=d["season"]
    live=d["live"]
    model=d["model"]
    h="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RC11 · Ortak maç analizi</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf3f6;color:#16324a;font:15px/1.55 system-ui}
main{max-width:1120px;margin:auto;padding:16px}header,section{background:#fff;padding:clamp(16px,3vw,30px);border-radius:15px;margin:0 0 16px}
header{background:#11354c;color:white}small{letter-spacing:2px;color:#87e6ca}h1{line-height:1.15;font-size:clamp(24px,4vw,40px);margin:12px 0}
h2{font-size:21px;margin:0 0 12px}h3{font-size:16px}a,summary{color:#046b63;font-weight:600;cursor:pointer}
nav a{color:#a5f6d7}a{display:inline-block;margin-right:14px;padding:6px 0}details{margin-top:14px}
.scroll{overflow:auto}table{width:100%;border-spacing:0;font-size:14px;font-variant-numeric:tabular-nums;white-space:nowrap}
td,th{padding:9px;text-align:right;border-bottom:1px solid #dee9ed}th{background:#eff6f7}td:first-child,th:first-child{text-align:left}
tbody tr:hover{background:#f1fbf8}article{flex:1 1 330px;min-width:0}svg{width:100%;font-size:12px;fill:#486077}
.flex{display:flex;flex-wrap:wrap;gap:14px}.pill{background:#214760;border-radius:10px;padding:12px;flex:1 1 170px}
b{display:block;font-size:24px}.empty{color:#5b7187}strong{margin-right:20px}
</style><main><header><small>GÜNLÜK FUTBOL ANALİZİ　/　RC11</small><h1>Ortak maç analizi</h1>"""
    h+=esc(d["day"])+' · Package3 aktif · Otomatik geçiş kapalı<p class="flex">'
    for label,n in [("Sezon testindeki maç",d["x"]["test"]["n"]),("Arşivlenen canlı maç",d["counts"]["fixtures"]),
                    ("Sonuçlanan market",d["settled"]),("Bekleyen market",d["counts"]["pending"])]:
        h+=f'<span class="pill"><b>{n}</b>{label}</span>'
    h+='</p><nav><a href="#live">Bugün</a><a href="#test">Sezon testi</a><a href="#quality">Doğrulama</a><a href="#files">Veriler</a></nav></header><div id="live"></div>'
    rows=[]
    for r in d["today"]:
        f=r["fixture"]
        for m,v in r["q"].items():
            rows.append([f["time"],f["home"]+" – "+f["away"],m,max(v,key=v.get),pct(max(v.values())),r["picks"][m],
                         ("Var" if r["draw"] else "Yok") if m=="1X2" else None])
    h+=section("Maç öncesi kayıtlar",table("Saat|Karşılaşma|Market|İlk|Olasılık|Seçim|X sinyali",rows) if rows else "<p>Bugün için uygun kayıt yok.</p>")
    h+=section("Canlı karşılaştırma",shared(live)+("<details><summary>Canlı seçim ve değişimler</summary>"+results(live)+changes(live)+"</details>" if live["scores"] else ""))
    h+='<div id="test"></div>'
    h+=section("2025/26 · RC9, RC10 ve RC11","<p>Ortak liste üç sürümün de seçtiği maçları içerir. Eşit sayıda her model kendi seçimlerini en yüksek olasılığa göre sıralar. Listelerdeki karşılaşmalar farklı olabilir. RC11 listesinde tüm modeller aynı maçlarda ilk tercihleriyle değerlendirilir.</p>"+shared(season))
    h+=section("Kapsam ve isabet","<p>Yatay eksen kapsanan maç oranı, dikey eksen isabettir. Tüm maçlar ilk tercih olasılığına göre sıralanır. Bu eğrilerde seçim filtresi uygulanmaz.</p>"+
        "".join(f'<strong style="color:{c}">● {n}</strong>' for n,c in zip(NAMES,COLORS))+
        '<div class="flex">'+"".join(chart(season["curve"],m) for m in MAIN)+"</div>")
    h+=section("RC11 · Yönler ve seçimler","<p>Net doğru, aynı maçlardaki sabit ve lig bazlı referanslardan daha başarılı olanına göre farktır. Seçim sıfırsa model PAS vermiştir.</p>"+results(season))
    h+=section("Tahmin değişiklikleri",changes(season))
    x=d["x"]
    h+=section("Beraberlik","<p>İlk tercihi X olan maç sayısı "+str(x["first"])+". İki aşamalı X sinyali "+("açık" if x["enabled"] else "kapalı")+
        ". Sinyal, ilk tercihten bağımsız izlenir.</p>"+table("Dönem|Sinyal|Doğru|İsabet|Yakalama",[
        [name,v["signals"],v["hits"],pct(v["precision"]),pct(v["recall"])] for name,v in
        (("Doğrulama",x["confirm"]),("Sezon testi",x["test"]),("Canlı",x["live"])) if v])+
        "<details><summary>X olasılığına göre eşit sayıda maç</summary>"+table("Model|Maç|Doğru|İsabet|Yakalama",
        [[r["model"],r["signals"],r["hits"],pct(r["precision"]),pct(r["recall"])] for r in sorted(season["draw"],key=lambda r:r["signals"])])+"</details>")
    h+='<div id="quality"></div>'
    h+=section("Market bazında doğrulama","<p>Aday ağırlığı sıfır olan marketlerde RC10 temel alınır. İY/MS dağılımı seçilen maç sonu olasılıklarıyla uyumlu tutulur. Seçim eşiği ayrıca doğrulanır.</p>"+
        table("Market|RC10 kaybı|Deneme kaybı|Aday ağırlığı|Seçim eşiği",
        [[k,num(r["reference"]),num(r["candidate"]),pct(r["weight"]),pct(d["rules"][k]["cut"]) if d["rules"][k]["enabled"] else "PAS"] for k,r in model["guards"].items()])+
        "<details><summary>Bileşenlerin sezon sonuçları</summary>"+table("Market|Bileşen|İsabet|Log loss|Brier",[
        [r["market"],r["name"],pct(r["accuracy"]),num(r["logloss"]),num(r["brier"])] for r in model["components"]])+"</details>")
    h+=section("Haftalık yeniden örnekleme","<p>Log loss kazancında pozitif değer RC11 lehinedir. %95 aralığının sıfırı içermesi üstünlüğün doğrulanamadığı anlamına gelir.</p>"+
        table("Dönem|Market|Rakip|Hafta|Kazanç|Alt|Üst",[[t,r["market"],r["against"],r["weeks"],num(r["gain"]),num(r["lo"]),num(r["hi"])]
        for t,b in (("Sezon",season),("Canlı",live)) for r in b["audit"]]))
    h+=section("Kayan eğitim pencereleri","<p>Her sezon öncesinde yeniden eğitilen ham adayın sonuçlarıdır. RC10 ile karışım ve seçim filtresi uygulanmaz.</p>"+
        table("Sezon|Market|Eğitim|Ayar|Test|İsabet|Log loss",[[r["season"],r["market"],r["train"],r["tune"],r["n"],pct(r["accuracy"]),num(r["logloss"])] for r in model["folds"] if r["market"] in MAIN]))
    h+=section("Lig ve market güvenilirliği","<p>Puan, olasılık kalibrasyonu ve örnek sayısından hesaplanır. İsabet yüzdesi olarak yorumlanmamalıdır.</p>"+
        "<details><summary>Sezon ve canlı puanları</summary>"+table("Dönem|Lig|Market|Maç|İsabet|Kalibrasyon hatası|Puan",
        [[t,r["league"],r["market"],r["n"],pct(r["accuracy"]),pct(r["ece"]),r["score"]] for t,b in (("Sezon",season),("Canlı",live)) for r in b["reliability"]])+"</details>")
    h+=section("Kayıt denetimi","<h3>RC11</h3>"+esc(" · ".join(d["alerts"]) or "Güncel uyarı yok.")+"<h3>Önceki arşiv</h3>"+
        "".join("<p>"+esc(x["check"])+" · "+esc(x["detail"])+"</p>" for x in d["legacy"]))
    h+='<div id="files"></div>'+section("Verileri indir","".join(f'<a href="rc11-{k}.csv">{v}</a>' for k,v in
        zip(("picks","scores","shared","diff","curve","reliability","draw","audit","folds","components"),
            ("Tahminler","Yönler","Ortak seçim","Değişimler","Kapsam","Güvenilirlik","Beraberlik","Denetim","Sezonlar","Bileşenler")))+
        '<a href="rc11-status.json">JSON rapor</a>')
    return h+"</main></html>"
