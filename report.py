"""Telefona uygun tek dosyalik HTML rapor."""
import html
from datetime import datetime
from zoneinfo import ZoneInfo
COMBOS = ["1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2"]

BADGE = {"iyi": ("Güvenilir", "#1a7f4b"), "orta": ("Orta", "#b7791f"),
         "zayif": ("Zayıf sinyal", "#c53030"), "veri-az": ("Veri az", "#718096")}
CSS = """
:root{--bg:#f6f7f9;--card:#fff;--tx:#1a202c;--mu:#64748b;--bar:#2b6cb0;--bd:#e2e8f0;--hl:#fff7e0}
@media(prefers-color-scheme:dark){:root{--bg:#0f1318;--card:#181e26;--tx:#e8edf3;--mu:#94a3b8;--bar:#63a4ff;--bd:#2a3340;--hl:#2b2612}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.45 system-ui,sans-serif;padding:0 16px 40px}
header{padding:20px 0 8px}h1{font-size:1.3rem;margin:0}.sub{color:var(--mu);font-size:.85rem}
h2{font-size:1.05rem;margin:22px 0 4px}.note{font-size:.82rem;color:var(--mu);margin:0 0 8px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px 14px;margin:10px 0}
.t{font-weight:600}.tm{color:var(--mu);font-size:.8rem}
.row{display:flex;justify-content:space-between;font-size:.95rem;padding:3px 0;border-bottom:1px solid var(--bd)}
.row .l{color:var(--mu)}.row .v{font-variant-numeric:tabular-nums}
.row.top .l,.row.top .v{font-weight:700;color:var(--tx)}
.mk{margin-top:8px;font-size:.78rem;color:var(--mu);text-transform:uppercase;letter-spacing:.04em}
.pill{display:inline-block;color:#fff;border-radius:99px;padding:2px 10px;font-size:.75rem;margin-left:6px;vertical-align:middle}
.box{background:var(--hl);border-radius:10px;padding:8px 12px;font-size:.82rem;margin:6px 0}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:4px 10px}
table.ozet{width:100%;border-collapse:collapse;font-size:.9rem;background:var(--card);border:1px solid var(--bd);border-radius:12px;overflow:hidden}
table.ozet th{font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;color:var(--mu);text-align:left;padding:8px 10px;border-bottom:1px solid var(--bd)}
table.ozet td{padding:8px 10px;border-bottom:1px solid var(--bd);vertical-align:top}
table.ozet tr:last-child td{border-bottom:0}table.ozet td.s{white-space:nowrap;font-weight:600}table.ozet td.o{text-align:right;font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
table.ozet .tm{display:block;font-size:.75rem}
footer{color:var(--mu);font-size:.78rem;margin-top:24px}
"""


def pct(x):
    return "%.0f%%" % (100 * x) if x >= .095 else "%.1f%%" % (100 * x)


def bar(label, p, top=False):
    return '<div class="row%s"><span class="l">%s</span><span class="v">%s</span></div>' % (
        " top" if top else "", html.escape(label), pct(p))


def group(title, d, order, labels=None):
    mx = max(d.values())
    rows = "".join(bar((labels or {}).get(k, k), d[k], d[k] == mx) for k in sorted(order, key=lambda k: -d[k]))
    return '<div class="mk">%s</div>%s' % (title, rows)


def card(f, p, mk):
    e = html.escape
    s = '<div class="card"><div class="t">%s – %s</div><div class="tm">%s %s' % (e(f["home"]), e(f["away"]), e(f["date"]), e(f.get("time", "")))
    if p is None:
        return s + '</div><div class="box">Bu takımlardan biri için yeterli geçmiş veri yok.</div></div>'
    if p.get("xg"):
        s += ' · beklenen gol %.2f–%.2f</div>' % p["xg"]["ft"]
    else:
        s += ' · piyasa oranlarına dayalı</div>'
    if "htft" in mk:
        top = sorted(p["htft"].items(), key=lambda x: -x[1])
        s += '<div class="mk">İY/MS · en olası 3</div>' + "".join(bar(c, v, i == 0) for i, (c, v) in enumerate(top[:3]))
        s += '<details><summary class="tm">9 kombinasyonun hepsi</summary><div class="grid">' + "".join(
            '<span class="tm">%s <b>%s</b></span>' % (c, pct(p["htft"][c])) for c in COMBOS) + '</div></details>'
    if "ms" in mk:
        s += group("Maç sonucu", p["ms"], "1X2")
    if "ht" in mk:
        s += group("İlk yarı sonucu", p["ht"], "1X2")
    if "ou25" in mk:
        s += group("Toplam gol 2,5", p["ou25"], ["alt", "ust"], {"alt": "Alt", "ust": "Üst"})
    if "btts" in mk:
        s += group("Karşılıklı gol", p["btts"], ["var", "yok"], {"var": "Var", "yok": "Yok"})
    return s + "</div>"


OZET_SECENEKLER = ("1/X", "2/X")


def summary(sections, top_n):
    rows = []
    for s in sections:
        for f, p in s["items"]:
            if p is None:
                continue
            c = max(OZET_SECENEKLER, key=lambda k: p["htft"][k])  # maç başına yalnızca en yüksek olan
            rows.append((p["htft"][c], f, c, s["name"]))
    rows.sort(key=lambda r: -r[0])
    if not rows:
        return ""
    rows = rows[:top_n]
    e = html.escape
    out = ['<h2>En yüksek 1/X ve 2/X olasılıkları</h2><p class="note">Her maç için 1/X (ilk yarı ev sahibi önde, maç sonu beraberlik) ve 2/X (ilk yarı deplasman önde, maç sonu beraberlik) seçeneklerinden olasılığı yüksek olan; olasılığa göre sıralı (ilk %d maç).</p>' % len(rows),
           '<table class="ozet"><tr><th>Maç</th><th>Seçenek</th><th style="text-align:right">Olasılık</th></tr>']
    for v, f, c, lg in rows:
        out.append('<tr><td>%s – %s<span class="tm">%s · %s %s</span></td><td class="s">%s</td><td class="o">%s</td></tr>' % (
            e(f["home"]), e(f["away"]), e(lg), e(f["date"][5:].replace("-", ".")), e(f.get("time", "")), e(c), pct(v)))
    out.append("</table>")
    return "".join(out)


def render(sections, markets, path, top_n=15):
    """sections: [{name, k, half_life, stats, badge, why, n_matches, items:[(fixture, pred)]}]"""
    now = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")
    out = ['<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>Haftalık Olasılıklar</title><style>%s</style></head><body><header><h1>Haftalık olasılıklar</h1>'
           '<div class="sub">Güncellendi: %s</div></header>' % (CSS, now)]
    for s in sections:
        name, color = BADGE[s["badge"]]
        out.append('<h2>%s<span class="pill" style="background:%s">%s</span></h2>' % (html.escape(s["name"]), color, name))
        st = s.get("stats")
        if st:
            out.append('<p class="note">%s Geriye dönük test: %d maç; İY/MS log-kayıp model %.3f / taban %.3f (rastgele %.3f); 1X2 isabet %.0f%% / taban %.0f%%. Ayar: k=%s.</p>' % (
                html.escape(s["why"]), st["n"], st["ll_h"], st["ll_hb"], st["uniform_h"], 100 * st["top_m"], 100 * st["top_mb"], s["k"]))
        else:
            out.append('<p class="note">%s</p>' % html.escape(s["why"]))
        if not s["items"]:
            out.append('<div class="box">Önümüzdeki günlerde program bulunamadı.</div>')
        for f, p in s["items"]:
            out.append(card(f, p, markets))
    out.append(summary(sections, top_n))
    out.append('<footer>Olasılıklar geçmiş skorlardan hesaplanan istatistiksel tahmindir; sonucu garanti etmez. '
               'Rozet, modelin lig-sıklığı tabanına karşı geçmiş performansını gösterir.</footer></body></html>')
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(out))
