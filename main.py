"""Gunluk futbol analiz raporu: 6 pazar, tum desteklenen ligler, tum uygun gunluk maclar."""
import argparse, csv, json, os, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
import markets
import report
import fixture_engine
import live_selector
import live_halves_corners

BASE = "https://www.football-data.co.uk"
TR = ZoneInfo("Europe/Istanbul")


def download(codes, seasons, data_dir):
    os.makedirs(data_dir, exist_ok=True)
    jobs = [(f"{BASE}/mmz4281/{s}/{c}.csv", f"{c}_{s}.csv") for c in codes for s in seasons]
    jobs.append((BASE + "/fixtures.csv", "fixtures.csv"))
    for url, name in jobs:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
            if len(body) > 500:
                with open(os.path.join(data_dir, name), "wb") as f: f.write(body)
                print("indirildi:", name)
            else:
                print("bos veri:", name, file=sys.stderr)
        except Exception as e:
            print("indirilemedi:", name, e, file=sys.stderr)


def build(cfg, data_dir, today=None, api_rows=None):
    today = today or datetime.now(TR).date()
    candidates, diagnostics = [], []
    if api_rows is None:
        api_rows, notes = fixture_engine.fetch(today)
    else:
        notes = ["Kayitli API testi"]
    print("; ".join(notes))
    for lg in cfg["leagues"]:
        code, name = lg["code"], lg["name"]
        try:
            history = markets.load_history(data_dir, code)
            fixtures = markets.load_fixtures(os.path.join(data_dir, "fixtures.csv"), code,
                                             1, today)
            fixtures = [f for f in fixtures if f["date"] == today.isoformat()]
            history = [m for m in history if m["date"] < today]
            fixtures, issues = fixture_engine.merge(code, history, fixtures, api_rows, today)
            print(code, *issues, sep=" | ")
            usable = 0
            for fx in fixtures:
                if today == datetime.now(TR).date() and fx["time"] <= datetime.now(TR).strftime("%H:%M"):
                    continue
                pred = markets.predict(history, fx)
                if pred is not None:
                    usable += 1
                    candidates.append({"league": name, "fixture": fx, "prediction": pred})
            diagnostics.append({"league": name, "history": len(history), "fixtures": len(fixtures),
                                "usable": usable, "source_notes": "; ".join(notes + issues), "status": "ok" if usable else ("gecmis veri yok" if not history else "gunluk fikstur yok" if not fixtures else "baslamis veya gecmis veri yetersiz")})
        except Exception as e:
            diagnostics.append({"league": name, "history": 0, "fixtures": 0, "usable": 0,
                                "status": f"hata: {type(e).__name__}: {e}"})
    candidates.sort(key=lambda x: (x["fixture"]["time"], x["league"]))
    # Ayni macin tekrarlanmasini engelle.
    selected, seen = [], set()
    for item in candidates:
        f = item["fixture"]
        key = (f["league_code"], f["date"], f["home"], f["away"])
        if key in seen: continue
        selected.append(item); seen.add(key)

    return selected, diagnostics, len(candidates)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--data", default="data")
    ap.add_argument("--download", action="store_true")
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f: cfg = json.load(f)
    if args.download:
        download([x["code"] for x in cfg["leagues"]], cfg.get("seasons", []), args.data)
    selected, diagnostics, total = build(cfg, args.data)
    out = cfg.get("output", "docs/index.html")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    live_selector.attach(selected, args.data, datetime.now(TR).date())
    live_halves_corners.attach(selected, args.data, datetime.now(TR).date())
    live_halves_corners.archive(selected, datetime.now(TR))
    report.render(selected, diagnostics, out, None, total)
    # First pre-match snapshot per fixture; repeated runs never overwrite it.
    archive = os.path.join("predictions", datetime.now(TR).date().isoformat()+".json")
    os.makedirs("predictions", exist_ok=True)
    saved = json.load(open(archive, encoding="utf-8")) if os.path.exists(archive) else {}
    for item in selected:
        f=item["fixture"]
        key="|".join([f["league_code"],f["date"],f["home"],f["away"]])
        saved.setdefault(key, dict(item, captured_at=datetime.now(TR).isoformat(), model_version="poisson-baseline-v3.0"))
    with open(archive,"w",encoding="utf-8") as f: json.dump(saved,f,ensure_ascii=False,indent=2)
    os.makedirs('selector_predictions', exist_ok=True)
    live_path=os.path.join('selector_predictions',datetime.now(TR).date().isoformat()+'.json')
    live_saved=json.load(open(live_path,encoding='utf-8')) if os.path.exists(live_path) else {}
    for item in selected:
        f=item['fixture']; now=datetime.now(TR)
        if now>=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR): continue
        key='|'.join([f['league_code'],f['date'],f['home'],f['away']])
        live_saved.setdefault(key,dict(item,captured_at=now.isoformat(),model_version='selector-shadow-v3.3.1'))
    with open(live_path,'w',encoding='utf-8') as f: json.dump(live_saved,f,ensure_ascii=False,indent=2)
    import prospective
    prospective.capture(selected)
    print(f"Rapor yazildi: {out}; uygun mac: {total}; secilen: {len(selected)}")
