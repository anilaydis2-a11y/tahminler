"""Mobil uyumlu, tek dosyalik gunluk tahmin raporu."""
import html
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")
CSS = r"""
:root{--bg:#f5f7fa;--card:#fff;--tx:#172033;--muted:#657187;--line:#e3e8ef;--accent:#245db2;--soft:#edf3fc}
@media(prefers-color-scheme:dark){:root{--bg:#10151d;--card:#1a2230;--tx:#edf2f8;--muted:#a2aec0;--line:#303b4b;--accent:#8bb8ff;--soft:#202e43}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.5 system-ui,sans-serif;padding:0 14px 38px;max-width:1200px;margin-inline:auto}
header{padding:22px 0 12px}h1{font-size:1.45rem;margin:0}.sub,.muted{color:var(--muted);font-size:.82rem}h2{font-size:1.08rem;margin:22px 0 8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}.match{font-weight:750;font-size:1.04rem}.meta{color:var(--muted);font-size:.82rem;margin:2px 0 10px}
.pills{display:flex;gap:7px;flex-wrap:wrap;margin:8px 0}.pill{background:var(--soft);padding:4px 8px;border-radius:7px;font-size:.78rem}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.market{border:1px solid var(--line);border-radius:10px;padding:10px}.market h3{font-size:.84rem;margin:0 0 6px;color:var(--muted)}
.line{display:flex;justify-content:space-between;gap:8px;padding:2px 0;font-size:.9rem}.line b{font-variant-numeric:tabular-nums}.best{font-weight:750}.bar{height:5px;background:var(--line);border-radius:9px;overflow:hidden;margin:3px 0 6px}.bar i{display:block;height:100%;background:var(--accent)}
.note{background:var(--soft);border-radius:10px;padding:10px;font-size:.82rem;margin-top:9px}.small{font-size:.78rem;color:var(--muted)}table{width:100%;border-collapse:collapse;font-size:.82rem}td,th{text-align:left;padding:7px;border-bottom:1px solid var(--line)}th{color:var(--muted)}footer{margin-top:24px;color:var(--muted);font-size:.78rem}
@media(max-width:540px){.grid{grid-template-columns:1fr}.card{padding:12px}}
"""


def pct(x):
    return f"{100*x:.1f}%"


def line(label, value, best=False):
    cls = "line best" if best else "line"
    return f'<div class="{cls}"><span>{html.escape(str(label))}</span><b>{pct(value)}</b></div><div class="bar"><i style="width:{max(0,min(100,100*value)):.1f}%"></i></div>'


def market_box(title, rows):
    if "Toplam gol" in title or "Toplam korner" in title:
        rows = sorted(rows, key=lambda x: x[1], reverse=True)
    if not rows:
        return ""
    best_key = max(rows, key=lambda x: x[1])
    body = "".join(line(k, v, k == best_key[0]) for k, v in rows)
    return f'<div class="market"><h3>{html.escape(title)}</h3>{body}</div>'


def expectation_panel(p):
    def fmt(v):
        return '-' if v is None else f"{v:.2f}".replace('.', ',')
    def row(label, pair):
        h, a = pair or (None, None)
        total = h+a if h is not None and a is not None else None
        return f'<tr><th scope="row">{label}</th><td>{fmt(h)}</td><td>{fmt(a)}</td><td>{fmt(total)}</td></tr>'
    def table(title, half, full):
        return '<section class="market"><h3>'+title+'</h3><table><thead><tr><th>Dönem</th><th>Ev sahibi</th><th>Deplasman</th><th>Toplam</th></tr></thead><tbody>'+row('İlk yarı',half)+row('Maç geneli',full)+'</tbody></table></section>'
    return table('Beklenen gol sayıları',p.get('half_goal_expected'),p['xg']) + table('Beklenen korner sayıları',p.get('half_corner_expected'),(p.get('corners') or {}).get('expected'))


def simple_markets(p):
    def box(code, title, rows):
        return market_box(title, rows).replace('class="market"', f'class="market" data-market="{code}"', 1)
    names = {'1':'Ev sahibi önde', 'X':'Beraberlik', '2':'Deplasman önde'}
    rows = [(f'İlk yarı: {names[k[0]]} / Maç sonu: {names[k[2]]}', v) for k,v in sorted(p['htft'].items(), key=lambda x:-x[1])]
    out = [box('1X2','Maç sonucu', [('Ev sahibi kazanır',p['1x2']['1']),('Beraberlik',p['1x2']['X']),('Deplasman kazanır',p['1x2']['2'])]),
           box('OU','Toplam gol sayısı', [(label,p['ou'][k][side]) for k in ('1.5','2.5','3.5') for side,label in [('over',k.replace('.', ',')+' Üst' ),('under',k.replace('.', ',')+' Alt' )]]),
           box('BTTS','Karşılıklı gol', [('Evet',p['btts']['yes']),('Hayır',p['btts']['no'])]),
           box('HTFT','İlk yarı ve maç sonucu',rows)]
    c=p.get('corners')
    if c:
        out.append(box('CORNER','Toplam korner sayısı',[(label,c[side+'_'+str(n)+'_5']) for n in (8,9,10) for side,label in [('over',f'{n},5 Üst'),('under',f'{n},5 Alt')]]))
    else:
        out.append('<div class="market" data-market="CORNER"><h3>Toplam korner sayısı</h3><p class="small">Yeterli geçmiş veri yok.</p></div>')
    return ''.join(out)


def fixture_card(item, index, detailed=False):
    f, p = item["fixture"], item["prediction"]
    home, away = html.escape(f["home"]), html.escape(f["away"])
    date = html.escape(f["date"]); time = html.escape(f.get("time", ""))
    xg = p["xg"]
    markets = [
        market_box("1X2 · Maç sonucu", [("1 · Ev sahibi", p["1x2"]["1"]), ("X · Beraberlik", p["1x2"]["X"]), ("2 · Deplasman", p["1x2"]["2"])]),
        market_box("OU · Toplam gol", [(f"1.5 Üst", p["ou"]["1.5"]["over"]), (f"2.5 Üst", p["ou"]["2.5"]["over"]), (f"3.5 Üst", p["ou"]["3.5"]["over"])]),
        market_box("BTTS · Karşılıklı gol", [("Var", p["btts"]["yes"]), ("Yok", p["btts"]["no"])]),
        market_box("HTFT · İlk yarı / maç sonu", sorted(p["htft"].items(), key=lambda x: x[1], reverse=True)),
        market_box("AH · Asya handikapı", [("Ev sahibi -0.5", p["ah"]["home_minus_0_5"]), ("Deplasman +0.5", p["ah"]["away_plus_0_5"])]),
    ]
    c = p.get("corners")
    if c:
        markets.append(market_box("CORNER · Toplam korner", [("8.5 Üst", c["over_8_5"]), ("9.5 Üst", c["over_9_5"]), ("10.5 Üst", c["over_10_5"])]))
        corner_note = f'Beklenen korner: {c["expected"][0]:.1f} – {c["expected"][1]:.1f}; korner örneklemi: {c["samples"]} maç.'
    else:
        markets.append('<div class="market"><h3>CORNER · Toplam korner</h3><div class="small">Yeterli geçmiş HC/AC verisi bulunamadı; korner olasılığı üretilmedi.</div></div>')
        corner_note = "Korner tahmini için yeterli geçmiş veri bulunamadı."
    comparison = ''
    for market,r in item.get('live_selector',{}).items():
        comparison += '<h3>'+html.escape(market+' · '+r['model'])+'</h3><table><tr><th>Sonuç</th><th>Poisson</th><th>V3.3.1</th></tr>'
        for k,v in r['probabilities'].items():
            comparison += '<tr><td>'+html.escape(k)+'</td><td>'+pct(r['baseline'][k])+'</td><td>'+pct(v)+'</td></tr>'
        comparison += '</table><p class="small">Aday: '+html.escape(r['requested'])+'</p>'
    if comparison: comparison='<div class="note"><strong>V3.3.1 Paralel model · deneysel</strong>'+comparison+'</div>'
    for market,r in item.get('shadow_v351',{}).items():
        comparison += '<div class="market"><h3>'+html.escape(market.split()[0]+' · '+market+' / '+r['model'])+'</h3><table><tr><th>Sonuç</th><th>Poisson</th><th>Alternatif</th></tr>'
        for k,v in r['probabilities'].items():
            comparison += '<tr><td>'+html.escape(k)+'</td><td>'+pct(r['baseline'][k])+'</td><td>'+pct(v)+'</td></tr>'
        comparison += '</table></div>'
    comparison += '<p class="small">'+html.escape(' · '.join(item.get('shadow_notes',[])))+'</p>'
    league_attr = html.escape(item["league"], quote=True)
    if not detailed:
        return (f'<article class="card fixture" data-league="{league_attr}" data-time="{time}"><div class="match">{index}. {home} – {away}</div>'
                f'<div class="meta">{date} · {time} · {league_attr}</div><div class="grid">{expectation_panel(p)}</div><div class="grid" style="margin-top:10px">{simple_markets(p)}</div>'
                f'<p><a class="navbutton" href="reports.html#match-{index}">Detaylı maç analizi</a></p></article>')
    return (f'<article id="match-{index}" class="card fixture" data-league="{league_attr}" data-time="{time}"><div class="match">{index}. {home} – {away}</div>'
            f'<div class="meta">{date} · {time} · {html.escape(item["league"])} · {html.escape(f.get("source", "Football-data.co.uk"))}</div>'
            f'<div class="pills"><span class="pill">Beklenen gol: {xg[0]:.2f} – {xg[1]:.2f}</span>'
            f'<span class="pill">Geçmiş maç: {p["samples"]["home"]} / {p["samples"]["away"]}</span>'
            '</div>'
            f'<div class="grid">{"".join(markets)}</div><div class="note">{html.escape(corner_note)}</div>{comparison}</article>')


def _render(selected, diagnostics, path, daily_matches=None, candidate_count=0, detailed=False):
    now = datetime.now(TR).strftime("%d.%m.%Y %H:%M")
    out = [f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Günlük Futbol Analizi</title><style>{CSS}</style></head><body>',
           f'<header><h1>Günlük Futbol Analizi</h1><div class="sub">Son güncelleme: {now} · Kapsam: bugün analiz edilebilen tüm maçlar · Pazar: 1X2, OU, BTTS, HTFT, AH, CORNER</div></header>',
           '<div class="note">Maçlar başlama saatine göre sıralanır. Olasılıklar kalibre edilmiş başarı oranı değildir. <a href="performance.html">Geçmiş performans</a> · <a href="comparison.html">Deneysel model karşılaştırması</a> · <a href="live-audit.html">Gerçekleşen tahminler</a> · <a href="ensemble.html">Hibrit model testi</a> · <a href="adaptive.html">Adaptif model testi</a> · <a href="dynamic.html">Dinamik ağırlıklı model testi</a> · <a href="selector.html">Akıllı model seçimi</a> · <a href="selector-live.html">Canlı model karşılaştırması</a> · <a href="calibration.html">Olasılık kalibrasyonu</a> · <a href="htft.html">HTFT model testi</a> · <a href="corners.html">Korner model testi</a> · <a href="validation.html">Merkezi model doğrulaması</a></div>',
           f'<h2>Günün analiz edilen {len(selected)} karşılaşması</h2>']
    if detailed:
        out[1] = out[1].replace("Günlük Futbol Analizi", "Raporlar ve Analizler") + '<p><a class="navbutton" href="index.html">Ana sayfa</a> · <a class="navbutton" href="performance-live.html">Canlı Performans Takibi</a> · <a class="navbutton" href="daily-picks-performance.html">Günün Önerileri Performansı</a> · <a class="navbutton" href="performance-matrix.html">Lig ve Bahis Performans Matrisi</a> · <a class="navbutton" href="data-quality.html">Veri Kalitesi</a> · <a class="navbutton" href="probability-quality.html">Olasılık Doğruluğu ve Kalibrasyon</a> · <a class="navbutton" href="chronological.html">Kronolojik Model Karşılaştırması</a> · <a class="navbutton" href="dynamic-form.html">Dinamik Takım Formu</a> · <a class="navbutton" href="elo-model.html">Elo Takım Gücü</a> · <a class="navbutton" href="attack-defence.html">Hücum ve Savunma Gücü</a> · <a class="navbutton" href="half-optimization.html">İlk Yarı Optimizasyonu</a> · <a class="navbutton" href="corner-optimization.html">Korner Optimizasyonu</a> · <a class="navbutton" href="dynamic-ensemble.html">Dinamik Hibrit Model</a> · <a class="navbutton" href="independent-validation.html">Bağımsız Doğrulama</a> · <a class="navbutton" href="prospective.html">Champion / Challenger</a> · <a class="navbutton" href="category-audit.html">Kategori Verimliliği</a> · <a class="navbutton" href="reconciliation.html">Olasılık Uyumlaştırma</a> · <a class="navbutton" href="result-coverage.html">Sonuç Veri Kapsamı</a> · <a class="navbutton" href="performance-explorer.html">İnteraktif Performans</a> · <a class="navbutton" href="integrity-audit.html">Arşiv ve İstatistik Denetimi</a></p>'
    else:
        out[1] = f'<header><h1>Günlük Futbol Analizi</h1><div class="sub">Son güncelleme: {now}</div><p><a class="navbutton" href="reports.html">Raporlar ve Analizler</a> <a class="navbutton" href="live-audit.html">Gerçekleşen Tahminler</a> <a class="navbutton" href="daily-picks.html">Günün Önerileri</a></p></header>'
        out[2] = '<div class="note">Olasılıklar istatistiksel model çıktılarıdır; kesin sonuç garantisi değildir. Beklenen gol ve korner sayıları ortalama tahminlerdir, kesin skor değildir.</div>'
    out.append(PANEL if detailed else HOME_PANEL)
    if selected:
        out.extend(fixture_card(x, i, detailed) for i, x in enumerate(selected, 1))
    else:
        out.append('<div class="card">Seçim yapılabilecek yeterli veriyle eşleşen fikstür bulunamadı. Veri indirme iş akışını kontrol edin.</div>')
    if detailed:
        out.append('<h2>Lig ve veri kapsamı kontrolü</h2><div class="card"><table><thead><tr><th>Lig</th><th>Geçmiş</th><th>Fikstür</th><th>Analiz</th><th>Durum</th></tr></thead><tbody>')
        for d in diagnostics:
            out.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                html.escape(d["league"]), d["history"], d["fixtures"], d["usable"], html.escape(d["status"] + (" | " + d["source_notes"] if d.get("source_notes") else ""))))
        out.append('</tbody></table><p class="small">Uygun veriyle analiz edilebilen toplam karşılaşma: %d. Raporda gösterilen benzersiz karşılaşma: %d.</p></div>' % (candidate_count, len(selected)))
    out.append(SCRIPT if detailed else HOME_SCRIPT)
    out.append('<footer>Model, geçmiş maç skorları ve mevcutsa korner istatistiklerinden Poisson tabanlı olasılıklar üretir. OU çizgileri 1.5 / 2.5 / 3.5; AH çizgisi ev sahibi -0.5 / deplasman +0.5; korner çizgileri 8.5 / 9.5 / 10.5 olarak raporlanır. Veri kalitesi ve lig kapsamı kaynak dosyalara bağlıdır. Olasılıklar kesin sonuç değildir.</footer></body></html>')
    if not detailed:
        out[-1] = '<footer>Olasılıklar kesin sonuç değildir.</footer></body></html>'
    with open(path, "w", encoding="utf-8") as f: f.write("".join(out))

PANEL = r"""<style>a{color:var(--accent)}.navbutton{display:inline-block;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);text-decoration:none}article{scroll-margin-top:12px}.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:end}.controls label{display:grid;gap:4px;flex:1;min-width:130px}.controls input,.controls select,.controls button{font:inherit;padding:9px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--tx)}[hidden]{display:none!important}.reportlinks{display:flex;flex-wrap:wrap;gap:12px} .tablewrap{overflow-x:auto}</style><section class="card"><h2>V3.6.3 · Rapor merkezi</h2><div class="controls"><label>Takım ara<input id="q" type="search" placeholder="Takım adı"></label><label>Lig<select id="lg"><option value="">Tüm ligler</option></select></label><label>Pazar<select id="mk"><option value="">Tüm pazarlar</option><option>1X2</option><option>OU</option><option>BTTS</option><option>HTFT</option><option>AH</option><option>CORNER</option></select></label><label>Sıralama<select id="sort"><option value="time">Maç saati</option><option value="league">Lig</option></select></label><button id="export" type="button">Görünen maçlar CSV</button></div><p id="count" role="status"></p><details><summary>Rapor merkezi · deneysel modeller</summary><p><a href="validation.html">V3.6 Merkezi model doğrulaması</a></p><p class="reportlinks"><a href="selector.csv">Model seçimi CSV</a><a href="selector-live.csv">Canlı karşılaştırma CSV</a><a href="calibration.csv">Kalibrasyon CSV</a><a href="htft.csv">HTFT özet</a><a href="htft-matches.csv">HTFT maçlar</a><a href="corners.csv">Korner özet</a><a href="corners-matches.csv">Korner maçlar</a></p><p class="small">HTFT ve korner alternatifleri deneysel maç öncesi tahminlerdir. <a href="shadow-live.html">İleri dönem performansı</a> · <a href="shadow-live.csv">CSV</a></p></details></section>"""
SCRIPT = r"""<script>(()=>{const cards=[...document.querySelectorAll('article.fixture')], $=id=>document.getElementById(id), norm=s=>s.toLocaleLowerCase('tr'); for(const l of [...new Set(cards.map(c=>c.dataset.league))].sort((a,b)=>a.localeCompare(b,'tr'))) $('lg').add(new Option(l,l)); function apply(){let n=0;for(const c of cards){c.hidden=!!(($('lg').value&&c.dataset.league!==$('lg').value)||!norm(c.querySelector('.match').textContent).includes(norm($('q').value.trim())));if(!c.hidden)n++;for(const m of c.querySelectorAll('.market'))m.hidden=!!($('mk').value&&!m.querySelector('h3').textContent.startsWith($('mk').value+' ·'));}const ordered=[...cards].sort((a,b)=>$('sort').value==='league'?a.dataset.league.localeCompare(b.dataset.league,'tr')||a.dataset.time.localeCompare(b.dataset.time):a.dataset.time.localeCompare(b.dataset.time));if(cards.length){const marker=document.createComment('matches');cards[0].parentNode.insertBefore(marker, [...document.querySelectorAll('article.fixture')][0]);for(const c of ordered)marker.parentNode.insertBefore(c,marker);marker.remove();}$('count').textContent=n+' / '+cards.length+' maç gösteriliyor';}for(const id of ['q','lg','mk','sort'])$(id).addEventListener(id==='q'?'input':'change',apply);$('export').addEventListener('click',()=>{const quote=v=>'"'+String(v).replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';const rows=[['Lig','Maç','Saat','Pazar','Sonuç','Olasılık']];for(const c of document.querySelectorAll('article.fixture:not([hidden])'))for(const m of c.querySelectorAll('.market:not([hidden])'))for(const r of m.querySelectorAll('.line'))rows.push([c.dataset.league,c.querySelector('.match').textContent,c.dataset.time,m.querySelector('h3').textContent,r.querySelector('span').textContent,r.querySelector('b').textContent]);const url=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(quote).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='gunluk-analiz.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});apply();})();</script>"""


HOME_PANEL = PANEL.split('<details>')[0].replace('V3.6.3 · Rapor merkezi','Maç filtreleri').replace('<button id="export" type="button">Görünen maçlar CSV</button>','') + '</section>'
HOME_PANEL = HOME_PANEL.replace('<option>AH</option>', '').replace('Pazar<select','Bahisler<select')
HOME_PANEL = HOME_PANEL.replace('Tüm pazarlar','Tüm bahisler')
for code, label in [('1X2','Maç sonucu'),('OU','Toplam gol'),('BTTS','Karşılıklı gol'),('HTFT','İlk yarı ve maç sonucu'),('CORNER','Toplam korner')]:
    HOME_PANEL = HOME_PANEL.replace(f'<option>{code}</option>', f'<option value="{code}">{label}</option>')
HOME_SCRIPT = SCRIPT.replace("$('export').addEventListener", "$('export')?.addEventListener").replace("!m.querySelector('h3').textContent.startsWith($('mk').value+' ·')", "m.dataset.market&&m.dataset.market!==$('mk').value")

def attach_half_expectations(selected, data_dir='data'):
    import markets, htft
    cache = {}
    for item in selected:
        f, p = item['fixture'], item['prediction']
        p['half_goal_expected'] = None
        p['half_corner_expected'] = None
        day = datetime.fromisoformat(f['date']).date()
        key = (f['league_code'], day)
        if key not in cache:
            past = [m for m in markets.load_history(data_dir, key[0]) if m['date'] < day and 0 <= m['hh'] <= m['hg'] and 0 <= m['ah'] <= m['ag']]
            cache[key] = (past, htft.fit(past, day) if len(past) >= 30 else None)
        past, fitted = cache[key]
        if fitted and sum(m['home']==f['home'] for m in past)>=5 and sum(m['away']==f['away'] for m in past)>=5:
            if min(fitted[1].get(('h',f['home']),[0])[-1], fitted[1].get(('a',f['away']),[0])[-1]) >= 5:
                p['half_goal_expected'] = htft.rates(fitted,f)[0]

def render(selected, diagnostics, path, daily_matches=None, candidate_count=0):
    attach_half_expectations(selected)
    _render(selected, diagnostics, Path(path).with_name('reports.html'), daily_matches, candidate_count, detailed=True)
    _render(selected, diagnostics, path, daily_matches, candidate_count, detailed=False)
    render_daily_picks(selected, Path(path).with_name("daily-picks.html"))


def high_probability_options(item):
    p = item["prediction"]
    rows = []
    def add(market, label, value):
        if isinstance(value, (int, float)) and not isinstance(value, bool) and 0.8 < value <= 1:
            rows.append((market, label, value))
    for k, label in [("1", "Ev sahibi"), ("X", "Beraberlik"), ("2", "Deplasman")]:
        add("Maç sonucu", label, p.get("1x2", {}).get(k))
    for threshold in ("1.5", "2.5", "3.5"):
        for k, label in [("over", "Üst"), ("under", "Alt")]:
            add("Toplam gol", threshold.replace(".", ",") + " " + label, p.get("ou", {}).get(threshold, {}).get(k))
    for k, label in [("yes", "Var"), ("no", "Yok")]:
        add("Karşılıklı gol", label, p.get("btts", {}).get(k))
    for k, v in p.get("htft", {}).items():
        add("İlk yarı ve maç sonucu", k, v)
    for threshold in ("8.5", "9.5", "10.5"):
        for k, label in [("over", "Üst"), ("under", "Alt")]:
            add("Toplam korner", threshold.replace(".", ",") + " " + label, (p.get("corners") or {}).get(k + "_" + threshold.replace(".", "_")))
    return sorted(rows, key=lambda r: -r[2])


def render_daily_picks(selected, path, now=None):
    now = now or datetime.now(TR)
    esc = html.escape
    cards = []
    entries = []
    for item in selected:
        f = item["fixture"]
        try:
            kickoff = datetime.fromisoformat(f["date"] + "T" + f["time"]).replace(tzinfo=TR)
        except (ValueError, TypeError, KeyError):
            continue
        if kickoff.date() != now.date() or kickoff <= now:
            continue
        rows = high_probability_options(item)
        if not rows:
            continue
        entries.append((item, kickoff, rows))
        body = "".join(line(m + " · " + label, v) for m, label, v in rows)
        cards.append((rows[0][2], f'<article class="card pick" data-kickoff="{kickoff.isoformat()}" data-count="{len(rows)}"><div class="match">{esc(f["home"])} – {esc(f["away"])}</div><div class="meta">{esc(item["league"])} · {esc(f["time"])} (TSİ)</div>{body}</article>'))
    cards.sort(key=lambda x: -x[0])
    page = f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Günün Önerileri</title><style>{CSS} a{{color:var(--accent)}}[hidden]{{display:none!important}}</style></head><body><header><a href="index.html">← Ana sayfa</a><h1>Günün Önerileri</h1><div class="sub">{now:%d.%m.%Y} · Güncelleme {now:%H:%M} TSİ</div></header><div class="note">Referans modelin %80 üzerindeki olasılıkları. Bunlar kalibre edilmiş isabet oranı veya garanti değildir. Aynı maçtaki seçenekler bağımsız değildir. Deneysel modeller dahil değildir.</div><p id="count" role="status"></p><p id="empty" hidden>Bugün henüz başlamamış uygun karşılaşma bulunamadı veya günlük liste güncellenmedi.</p>' + ''.join(c[1] for c in cards)
    page += """<script>function refresh(){let n=0,k=0;for(const c of document.querySelectorAll('.pick')){c.hidden=Date.parse(c.dataset.kickoff)<=Date.now();if(!c.hidden){n++;k+=Number(c.dataset.count);}}document.getElementById('count').textContent=n+' maç · '+k+' seçenek';document.getElementById('empty').hidden=n!==0;}refresh();setInterval(refresh,1000);</script></body></html>"""
    Path(path).write_text(page, encoding="utf-8")
    from picks_performance import capture
    capture(entries, now)
