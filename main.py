"""Gunluk futbol analiz raporu: 6 pazar; bultende maci olan tum ligler, analiz edilebilen tum maclar."""
import argparse, csv, json, os, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import markets
import report

BASE = "https://www.football-data.co.uk"
TR = ZoneInfo("Europe/Istanbul")
NAMES = {
    "E0": "İngiltere Premier Lig", "E1": "İngiltere Championship", "E2": "İngiltere League One", "E3": "İngiltere League Two",
    "EC": "İngiltere Conference", "SC0": "İskoçya Premiership", "SC1": "İskoçya Championship", "SC2": "İskoçya League One",
    "SC3": "İskoçya League Two", "D1": "Almanya Bundesliga", "D2": "Almanya Bundesliga 2", "SP1": "İspanya La Liga",
    "SP2": "İspanya 2. Lig (Segunda)", "I1": "İtalya Serie A", "I2": "İtalya Serie B", "F1": "Fransa Ligue 1",
    "F2": "Fransa Ligue 2", "N1": "Hollanda Eredivisie", "B1": "Belçika Pro League", "P1": "Portekiz Primeira Liga",
    "T1": "Türkiye Süper Lig", "G1": "Yunanistan Süper Lig"}


def season_codes(n=5, now=None):
    t = now or datetime.now(TR)
    y = t.year if t.month >= 7 else t.year - 1
    return ["%02d%02d" % ((y - i) % 100, (y - i + 1) % 100) for i in range(n - 1, -1, -1)]


def _fetch(url, path):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=40) as r:
            body = r.read()
        if len(body) > 500:
            with open(path, "wb") as f: f.write(body)
            print("indirildi:", os.path.basename(path))
        else:
            print("bos veri:", os.path.basename(path), file=sys.stderr)
    except Exception as e:
        print("indirilemedi:", os.path.basename(path), e, file=sys.stderr)


def download(codes, seasons, data_dir, fixtures=True):
    """Fikstur her seferinde, guncel sezon her seferinde, eski sezonlar yalnizca yoksa indirilir."""
    os.makedirs(data_dir, exist_ok=True)
    if fixtures:
        _fetch(BASE + "/fixtures.csv", os.path.join(data_dir, "fixtures.csv"))
    for c in codes:
        for i, s in enumerate(seasons):
            path = os.path.join(data_dir, f"{c}_{s}.csv")
            if i == len(seasons) - 1 or not os.path.exists(path):
                _fetch(f"{BASE}/mmz4281/{s}/{c}.csv", path)


def auto_leagues(cfg, data_dir, today=None):
    """fixtures.csv'de istenen gun araliginda maci olan ve adi bilinen tum ligler."""
    days = int(cfg.get("fixture_days", 0))
    out = []
    for code, name in NAMES.items():
        if code in cfg.get("exclude", []):
            continue
        if markets.load_fixtures(os.path.join(data_dir, "fixtures.csv"), code, days, today):
            out.append({"name": name, "code": code})
    return out


def build(cfg, data_dir, today=None):
    candidates, diagnostics = [], []
    for lg in cfg["leagues"]:
        code, name = lg["code"], lg["name"]
        try:
            history = markets.load_history(data_dir, code)
            fixtures = markets.load_fixtures(os.path.join(data_dir, "fixtures.csv"), code,
                                             lg.get("days", cfg.get("fixture_days", 0)), today)
            usable = 0
            for fx in fixtures:
                pred = markets.predict(history, fx)
                if pred is not None:
                    usable += 1
                    candidates.append({"league": name, "fixture": fx, "prediction": pred})
            diagnostics.append({"league": name, "history": len(history), "fixtures": len(fixtures),
                                "usable": usable, "status": "ok" if usable else "veri veya fikstur yetersiz"})
        except Exception as e:
            diagnostics.append({"league": name, "history": 0, "fixtures": 0, "usable": 0,
                                "status": f"hata: {type(e).__name__}: {e}"})
    # Maclar baslama saatine gore; ayni mac bir kez. daily_matches > 0 ise ust sinir (varsayilan: hepsi).
    candidates.sort(key=lambda x: (x["fixture"]["date"], x["fixture"]["time"]))
    selected, seen = [], set()
    limit = int(cfg.get("daily_matches", 0))
    for item in candidates:
        f = item["fixture"]
        key = (f["date"], f["home"], f["away"])
        if key in seen: continue
        selected.append(item); seen.add(key)
        if limit and len(selected) >= limit: break
    return selected, diagnostics, len(candidates)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--data", default="data")
    ap.add_argument("--download", action="store_true")
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f: cfg = json.load(f)
    seasons = cfg.get("seasons") or season_codes()
    if cfg.get("auto_leagues"):
        if args.download:
            download([], seasons, args.data, fixtures=True)
        cfg["leagues"] = auto_leagues(cfg, args.data)
        if args.download:
            download([x["code"] for x in cfg["leagues"]], seasons, args.data, fixtures=False)
    elif args.download:
        download([x["code"] for x in cfg["leagues"]], seasons, args.data)
    selected, diagnostics, total = build(cfg, args.data)
    out = cfg.get("output", "docs/index.html")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    report.render(selected, diagnostics, out, cfg.get("daily_matches", 0), total)
    print(f"Rapor yazildi: {out}; ligler: {[x['code'] for x in cfg['leagues']]}; uygun mac: {total}; gosterilen: {len(selected)}")
