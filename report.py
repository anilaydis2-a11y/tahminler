"""Mobil uyumlu, tek dosyalik gunluk tahmin raporu."""
import html
from datetime import datetime
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")
CSS = r"""
:root{--bg:#f5f7fa;--card:#fff;--tx:#172033;--muted:#657187;--line:#e3e8ef;--accent:#245db2;--soft:#edf3fc}
@media(prefers-color-scheme:dark){:root{--bg:#10151d;--card:#1a2230;--tx:#edf2f8;--muted:#a2aec0;--line:#303b4b;--accent:#8bb8ff;--soft:#202e43}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,sans-serif;padding:0 14px 38px;max-width:920px;margin-inline:auto}
header{padding:22px 0 12px}h1{font-size:1.45rem;margin:0}.sub,.muted{color:var(--muted);font-size:.82rem}h2{font-size:1.08rem;margin:22px 0 8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}.match{font-weight:750;font-size:1.04rem}.meta{color:var(--muted);font-size:.82rem;margin:2px 0 10px}
.pills{display:flex;gap:7px;flex-wrap:wrap;margin:8px 0}.pill{background:var(--soft);padding:4px 8px;border-radius:7px;font-size:.78rem}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.market{border:1px solid var(--line);border-radius:10px;padding:10px}.market h3{font-size:.84rem;margin:0 0 6px;color:var(--muted)}
.line{display:flex;justify-content:space-between;gap:8px;padding:2px 0;font-size:.9rem}.line b{font-variant-numeric:tabular-nums}.best{font-weight:750}.bar{height:5px;background:var(--line);border-radius:9px;overflow:hidden;margin:3px 0 6px}.bar i{display:block;height:100%;background:var(--accent)}
.note{background:var(--soft);border-radius:10px;padding:10px;font-size:.82rem;margin-top:9px}.small{font-size:.78rem;color:var(--muted)}table{width:100%;border-collapse:collapse;font-size:.82rem}td,th{text-align:left;padding:7px;border-bottom:1px solid var(--line)}th{color:var(--muted)}footer{margin-top:24px;color:var(--muted);font-size:.78rem}
a{color:var(--accent);text-decoration:none}table.liste td.o{font-variant-numeric:tabular-nums;white-space:nowrap}
@media(max-width:540px){.grid{grid-template-columns:1fr}.card{padding:12px}}
"""


def pct(x):
    return f"{100*x:.1f}%"


def line(label, value, best=False):
    cls = "line best" if best else "line"
    return f'<div class="{cls}"><span>{html.escape(str(label))}</span><b>{pct(value)}</b></div><div class="bar"><i style="width:{max(0,min(100,100*value)):.1f}%"></i></div>'


def market_box(title, rows):
    if not rows:
        return ""
    best_key = max(rows, key=lambda x: x[1])
    body = "".join(line(k, v, k == best_key[0]) for k, v in rows)
    return f'<div class="market"><h3>{html.escape(title)}</h3>{body}</div>'


def fixture_card(item, index):
    f, p = item["fixture"], item["prediction"]
    home, away = html.escape(f["home"]), html.escape(f["away"])
    date = html.escape(f["date"]); time = html.escape(f.get("time", ""))
    xg = p["xg"]
    markets = [
        market_box("1X2 · Maç sonucu", [("1 · Ev sahibi", p["1x2"]["1"]), ("X · Beraberlik", p["1x2"]["X"]), ("2 · Deplasman", p["1x2"]["2"])]),
        market_box("OU · Toplam gol", [(f"1.5 Üst", p["ou"]["1.5"]["over"]), (f"2.5 Üst", p["ou"]["2.5"]["over"]), (f"3.5 Üst", p["ou"]["3.5"]["over"])]),
        market_box("BTTS · Karşılıklı gol", [("Var", p["btts"]["yes"]), ("Yok", p["btts"]["no"])]),
        market_box("HTFT · İlk yarı / maç sonu", sorted(p["htft"].items(), key=lambda x: x[1], reverse=True)[:4]),
        market_box("AH · Asya handikapı", [("Ev sahibi -0.5", p["ah"]["home_minus_0_5"]), ("Deplasman +0.5", p["ah"]["away_plus_0_5"])]),
    ]
    c = p.get("corners")
    if c:
        markets.append(market_box("CORNER · Toplam korner", [("8.5 Üst", c["over_8_5"]), ("9.5 Üst", c["over_9_5"]), ("10.5 Üst", c["over_10_5"])]))
        corner_note = f'Beklenen korner: {c["expected"][0]:.1f} – {c["expected"][1]:.1f}; korner örneklemi: {c["samples"]} maç.'
    else:
        markets.append('<div class="market"><h3>CORNER · Toplam korner</h3><div class="small">Yeterli geçmiş HC/AC verisi bulunamadı; korner olasılığı üretilmedi.</div></div>')
        corner_note = "Korner tahmini için yeterli geçmiş veri bulunamadı."
    return (f'<article class="card" id="m{index}"><div class="match">{index}. {home} – {away}</div>'
            f'<div class="meta">{date} · {time} · {html.escape(item["league"])}</div>'
            f'<div class="pills"><span class="pill">Beklenen gol: {xg[0]:.2f} – {xg[1]:.2f}</span>'
            f'<span class="pill">Geçmiş maç: {p["samples"]["home"]} / {p["samples"]["away"]}</span>'
            f'<span class="pill">Sıralama puanı: {p["rank_score"]:.3f}</span></div>'
            f'<div class="grid">{"".join(markets)}</div><div class="note">{html.escape(corner_note)}</div></article>')


def summary_table(selected):
    if not selected:
        return ""
    rows = []
    for i, x in enumerate(selected, 1):
        f, p = x["fixture"], x["prediction"]
        ms = max(p["1x2"].items(), key=lambda kv: kv[1])
        hf = max(p["htft"].items(), key=lambda kv: kv[1])
        rows.append('<tr><td>%s</td><td><a href="#m%d">%s – %s</a><div class="small">%s</div></td><td class="o">%s %s</td><td class="o">%s %s</td></tr>' % (
            html.escape(f["time"]), i, html.escape(f["home"]), html.escape(f["away"]), html.escape(x["league"]),
            ms[0], pct(ms[1]), hf[0], pct(hf[1])))
    return ('<div class="card"><table class="liste"><thead><tr><th>Saat</th><th>Maç</th><th>En olası MS</th><th>En olası İY/MS</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div>')


def render(selected, diagnostics, path, daily_matches=0, candidate_count=0):
    now = datetime.now(TR).strftime("%d.%m.%Y %H:%M")
    leagues = sorted({x["league"] for x in selected})
    title = f"Analiz edilen {len(selected)} karşılaşma" if not daily_matches else f"Günün öne çıkan {len(selected)} karşılaşması"
    out = [f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Günlük Futbol Analizi</title><style>{CSS}</style></head><body>',
           f'<header><h1>Günlük Futbol Analizi</h1><div class="sub">Son güncelleme: {now} · {len(leagues)} lig · Pazar: 1X2, OU, BTTS, HTFT, AH, CORNER</div></header>',
           '<div class="note">Bültende maçı olan ve geçmiş verisi yeterli olan tüm karşılaşmalar başlama saatine göre listelenir. Olasılıklar bir kazanç garantisi veya bahis tavsiyesi değildir.</div>',
           f'<h2>{title}</h2>']
    if selected:
        out.append(summary_table(selected))
        out.extend(fixture_card(x, i) for i, x in enumerate(selected, 1))
    else:
        out.append('<div class="card">Seçilen gün aralığında, yeterli veriyle eşleşen fikstür bulunamadı. Aşağıdaki kontrol tablosuna bakın.</div>')
    out.append('<h2>Lig ve veri kapsamı kontrolü</h2><div class="card"><table><thead><tr><th>Lig</th><th>Geçmiş</th><th>Fikstür</th><th>Analiz</th><th>Durum</th></tr></thead><tbody>')
    for d in diagnostics:
        out.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            html.escape(d["league"]), d["history"], d["fixtures"], d["usable"], html.escape(d["status"])))
    out.append('</tbody></table><p class="small">Uygun veriyle analiz edilebilen toplam karşılaşma: %d. "Fikstür" ile "Analiz" arasındaki fark, en az 3 geçmiş maçı olmayan takımlardan kaynaklanır.</p></div>' % candidate_count)
    out.append('<footer>Model, geçmiş maç skorları ve mevcutsa korner istatistiklerinden Poisson tabanlı olasılıklar üretir. OU çizgileri 1.5 / 2.5 / 3.5; AH çizgisi ev sahibi -0.5 / deplasman +0.5; korner çizgileri 8.5 / 9.5 / 10.5 olarak raporlanır. Veri kalitesi ve lig kapsamı kaynak dosyalara bağlıdır. Olasılıklar kesin sonuç değildir.</footer></body></html>')
    with open(path, "w", encoding="utf-8") as f: f.write("".join(out))
