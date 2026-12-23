"""Standalone Turkish report. All plots are inline and usable offline."""
from html import escape
from rc4_daily import LABELS


def esc(v):
    return escape(str(v)) if v is not None else "—"


def pct(v):
    return "—" if v is None else ("%"+format(100*v,".2f")).replace(".",",")


def num(v):
    return "—" if v is None else format(v,".5f").replace(".",",")


def table(head,rows):
    body="".join("<tr>"+"".join(f"<td>{esc(x)}</td>" for x in row)+"</tr>" for row in rows)
    if not body:
        return '<p class="empty">Henüz ortak sonuç yok.</p>'
    return '<div class="scroll"><table><thead><tr>'+"".join(f"<th>{esc(x)}</th>" for x in head.split("|"))+"</tr></thead><tbody>"+body+"</tbody></table></div>"


def bars(rows):
    return "".join(f'<div class="line"><span>{esc(k)}</span><div class="track"><i style="width:{100*v:.3f}%"></i></div><b>{pct(v)}</b></div>'
                   for k,v in rows if v is not None)


def section(title,text):
    return "<section><h2>"+esc(title)+"</h2>"+text+"</section>"


def matrix(rows):
    if rows is None:
        return "<p>Sonuç bekleniyor.</p>"
    head=LABELS["HTFT"]
    return table("Gerçek / Tahmin|"+"|".join(head),[[a,*r] for a,r in zip(head,rows)])


def distribution(d):
    out=""
    for m in ("1X2","HTFT"):
        rows=[x for x in d["classes"] if x["market"]==m and x["mode"]=="top"]
        n=sum(x["picks"] for x in rows)
        if n:
            out+="<h3>"+m+"</h3>"+bars([(x["label"],x["picks"]/n) for x in rows])
    return out


def summary(d):
    return table("Market|Tercih|Maç|Doğru|İsabet|Kapsam|Baskın|Pay|Sabit farkı|Lig farkı",[
        [r["market"],"İlk" if r["mode"]=="top" else "Seçim",r["n"],r["hits"],pct(r["accuracy"]),
         pct(r["coverage"]),r["dominant"],pct(r["share"]),r["net"],r["net_local"]]
        for r in d["scores"] if r["mode"] in ("top","selection")])


def comparison(d):
    return table("Market|Model|Maç|Doğru|İsabet|Log loss",[[x["market"],x["model"],x["n"],x["hits"],
        pct(x["hits"]/x["n"]),num(x["loss"])] for x in d["paired"]])


def audit(d):
    return table("Market|Referans|N|Hafta|Kazanç|Alt %95|Üst %95|Tekrar",[
        [x["market"],x["against"],x["n"],x["weeks"],num(x["gain"]),num(x["lo"]),num(x["hi"]),
         "Eşleşti" if x["verified"] else "Bekliyor"] for x in d["audit"]])


def draws(rows):
    return table("Yöntem|Sinyal|Doğru|Yanlış|İsabet|Yakalama",[
        [k,x["signals"],x["hits"],x["false"],pct(x["precision"]),pct(x["recall"])] for k,x in rows if x])+bars([
        (k+" · "+label,x[col]) for k,x in rows if x and x["signals"] for col,label in
        [("precision","İsabet"),("recall","Yakalama")]])


def render(d):
    s,l,m=d["season"],d["live"],d["model"]
    rule=m["thresholds"]
    status="Açık" if rule["enabled"] else "Kapalı · yalnızca izleme"
    h="""<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RC10 · Günlük futbol analizi</title><style>
*{box-sizing:border-box}body{background:#f1f5f8;color:#122f46;font:15px/1.55 system-ui;margin:0}
main{max-width:1160px;margin:auto;padding:18px}header,section{padding:clamp(15px,3vw,32px);border-radius:16px;margin-bottom:16px}
header{background:#10334a;color:white}small{letter-spacing:2px;color:#84e8cd}h1,h2{margin:0 0 12px;line-height:1.22}
h1{font-size:clamp(24px,4vw,42px);margin-top:14px}h2{font-size:21px}section{background:white;border:1px solid #dbe7ed}
.scroll{overflow:auto}table{border-spacing:0;width:100%;font-size:14px;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #e4edf0;text-align:right;padding:9px}th{background:#ecf5f7;color:#215268}
td:first-child,th:first-child{text-align:left}a{color:#006d65;display:inline-block;padding:7px}
.line{display:grid;gap:10px;align-items:center;grid-template-columns:minmax(80px,25%) 1fr 72px;padding:4px 0;font-size:14px}
.track,i{height:11px;background:#e6f2ef;border-radius:8px;display:block}i{background:#087f72}
.empty{color:#5a7183}nav{margin-top:16px}nav a{color:#9af2de}summary{cursor:pointer;color:#006d65;font-weight:600}
details{margin-top:16px}code{overflow-wrap:anywhere}</style><main><header><small>GÜNLÜK FUTBOL ANALİZİ　/　RC10</small>
<h1>Model karşılaştırması</h1>"""
    h+=esc(d["day"])+" · Aktif model Package3 · Otomatik geçiş kapalı"
    h+=f'<p>{d["counts"]["fixtures"]} arşivlenmiş maç · {d["settled"]} sonuçlanmış market · {d["counts"]["pending"]} bekleyen market · {d["missing"]} eksik kaynak</p>'
    h+='<nav><a href="#live">Canlı</a><a href="#season">Sezon testi</a><a href="#audit">Doğrulama</a></nav></header><div id="live"></div>'
    today=[]
    for r in d["today"]:
        f=r["fixture"]
        title=esc(f["time"]+" · "+f["home"]+" – "+f["away"])
        today.append("<h3>"+title+"</h3><p>Beklenen goller (ev / deplasman) · "+
            " · ".join(k+" "+" / ".join(f"{g:.2f}" for g in pair) for k,pair in zip(("İlk yarı","İkinci yarı"),r["goals"]))+
            " · X sinyali "+("Var" if r["x"] else "Yok")+"</p>"+table("Market|İlk tercih|Olasılık|Seçim|Güven",
            [[k,v["pick"],pct(v["probability"]),v["selection"],v["confidence"]] for k,v in r["choices"].items()]))
    h+=section("Bugünün kayıtları","".join(today) or "<p>Uygun maç kaydı yok.</p>")
    h+=section("Ortak canlı maçlar",comparison(l)+summary(l)+distribution(l)+matrix(l["matrix"])+draws([("Aday",l["candidate"]),("Onaylı",l["draw"])]))
    h+=section("Haftalık takip",table("ISO hafta|Market|Model|Maç|Doğru|İsabet|Log loss",[
        [x["week"],x["market"],x["model"],x["n"],x["hits"],pct(x["hits"]/x["n"]),num(x["loss"])]
        for x in sorted(l["weekly"],key=lambda a:a["week"],reverse=True) if x["market"] in ("1X2","HTFT")]))
    h+='<div id="season"></div>'
    h+=section("2025/26 sezon testi · "+str(m["blocks"][-1])+" maç",
        "<p>İlk tercih en yüksek olasılıktır. Seçimler doğrulama filtresinden geçen ilk tercihlerdir. Fark sütunları aynı maçlarda referanstan fazla doğru sayısını verir. PAS satırlarında seçim yoktur.</p>"+
        summary(s)+"<details><summary>RC9 ile aynı maçlarda karşılaştır</summary>"+comparison(s)+"</details>")
    h+=section("Beraberlik sinyali · "+status,"<p>İzlenen aday X sinyali, maç sonucu ilk tercihinden ayrı ölçülür. Adayın doğrulamada RC9 isabetini aşması ve yanlış sayısını azaltması gerekir.</p>"+
        draws([("RC9",m["previous"]),("RC10 adayı",m["candidate_draw"]),("RC10 onaylı",m["draw"])])+
        "<details><summary>Doğrulama ve lig eşikleri</summary>"+draws([("RC9",rule["previous"]),("Aday",rule["confirm"])])+
        table("Lig|X eşiği|İkinci model alt sınırı",[[k,pct(v),pct(rule["floor"])] for k,v in rule["league"].items()])+"</details>")
    h+=section("İlk tercihlerin dağılımı",distribution(s))
    h+=section("İY/MS hata matrisi","<p>Satırlarda gerçekleşen sonuçlar, sütunlarda ilk tercihler yer alır.</p>"+matrix(s["matrix"]))
    h+='<div id="audit"></div>'
    h+=section("Model doğrulaması",table("Market|Referans kaybı|Aday kaybı|Karar",[[k,num(x["reference"]),num(x["candidate"]),
        "Kabul" if x["accept"] else "Referans korundu"] for k,x in m["guards"].items()])+
        "<p>İY/MS karşılaştırmasında iki dağılım da aynı maç sonucu olasılıklarına uyarlanır. Otomatik geçiş kapalıdır.</p>"+
        "".join("<p>"+k+" · "+esc(" • ".join(v) or "İnsan incelemesine uygun")+"</p>" for k,v in d["gate"]["blockers"].items()))
    h+=section("İstatistiksel kontrol","<p>Pozitif fark RC10 lehine daha düşük log loss anlamına gelir. En az sekiz ISO haftası varsa 2.000 yeniden örnekleme iki ayrı hesapla denetlenir. Aralıklar her karşılaştırma için ayrıdır.</p><h3>Sezon</h3>"+audit(s)+"<h3>Canlı</h3>"+audit(l)+
        "<p>Veri kopyası</p><code>"+esc(d["snapshot"])+"</code>")
    h+=section("Veri dosyaları","".join(f'<a href="rc10-{name}">{label}</a>' for name,label in [
        ("picks.csv","Tahminler"),("directions.csv","Yönler"),("classes.csv","Sınıflar"),("paired.csv","Ortak maçlar"),
        ("weekly.csv","Haftalık"),("audit.csv","İstatistik"),("status.json","JSON rapor")]))
    return h+"</main></html>"
