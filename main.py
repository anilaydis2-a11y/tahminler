"""Kullanim: python main.py [--config config.json] [--download] [--data data]
--download: gecmis sezon dosyalarini ve fixtures.csv'yi football-data.co.uk'tan indirir."""
import argparse, json, os, sys, urllib.request
import report
import model as om

BASE = "https://www.football-data.co.uk"


def download(codes, seasons, data_dir):
    os.makedirs(data_dir, exist_ok=True)
    jobs = [("%s/mmz4281/%s/%s.csv" % (BASE, s, c), "%s_%s.csv" % (c, s)) for c in codes for s in seasons]
    jobs.append((BASE + "/fixtures.csv", "fixtures.csv"))
    for url, name in jobs:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
            if len(body) > 500:
                open(os.path.join(data_dir, name), "wb").write(body); print("indi:", name)
            else:
                print("BOS:", name, file=sys.stderr)
        except Exception as e:
            print("INMEDI:", name, e, file=sys.stderr)


def build(cfg, data_dir, today=None):
    sections = []
    for lg in cfg["leagues"]:
        code = lg["code"]; name = lg["name"]
        try:
            df = om.load_history(data_dir, code)
            if df is None or len(df) < 300:
                raise ValueError("Gecmis veri yetersiz (%s mac)" % (0 if df is None else len(df)))
            bt = om.backtest(df); bdg, why = om.badge(bt)
            fx, note = om.upcoming(data_dir, code, lg.get("days", 7), today)
            model = om.Model(df)
            preds = model.predict(fx) if len(fx) else []
            items = []
            for (_, r), p in zip(fx.iterrows(), preds):
                items.append(({"home": r.HomeTeam, "away": r.AwayTeam, "date": r["dt"].strftime("%Y-%m-%d"),
                               "time": r["dt"].strftime("%H:%M")}, p))
            tail = " Egitim: %d mac (%s)." % (len(df), ", ".join(sorted(df.season.unique())))
            if bt:
                tail += (" Geriye donuk test %d mac: Iy/Ms log-kayip model %.3f / taban %.3f (z=%.1f); "
                         "1X2 piyasa %.3f / taban %.3f (z=%.1f)." % (bt["n"], bt["ll_htft"], bt["ll_htft_base"], bt["z_htft"],
                                                                      bt["ll_ms"], bt["ll_ms_base"], bt["z_ms"]))
            if not items:
                tail += " [" + note + "]"
            sections.append(dict(name=name, badge=bdg, why=why + tail, k="-", stats=None, items=items))
        except Exception as e:
            sections.append(dict(name=name, badge="veri-az", why="Hesaplanamadi (%s: %s)." % (type(e).__name__, e),
                                 k="-", stats=None, items=[]))
            print("HATA", name, e, file=sys.stderr)
    return sections


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json"); ap.add_argument("--data", default="data")
    ap.add_argument("--download", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    if a.download:
        download([l["code"] for l in cfg["leagues"]], cfg.get("seasons", ["2223", "2324", "2425", "2526", "2627"]), a.data)
    secs = build(cfg, a.data)
    out = cfg.get("output", "docs/index.html")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    report.render(secs, cfg["markets"], out, cfg.get("ozet_adet", 15))
    print("Yazildi:", out)
