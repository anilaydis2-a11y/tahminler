"""Kullanim:  python main.py [--config config.json] [--demo]
API anahtarlari ortam degiskeninden: FOOTBALL_DATA_KEY, API_FOOTBALL_KEY"""
import argparse, json, os, sys
import backtest, model, providers, report


def build(cfg, keys, source=None):
    sections = []
    for lg in cfg["leagues"]:
        try:
            src = source(lg) if source else providers.make(lg, keys)
            done, fx = src.finished(), src.fixtures()
        except Exception as e:  # tek lig bozulsa digerleri calissin
            sections.append(dict(name=lg["name"], badge="veri-az", k="-", stats=None, items=[],
                                 why="Veri alinamadi (%s: %s)." % (type(e).__name__, e)))
            print("HATA", lg["name"], e, file=sys.stderr)
            continue
        if len(done) < 40:
            sections.append(dict(name=lg["name"], badge="veri-az", k="-", stats=None, items=[],
                                 why="Gecmis mac sayisi az (%d)." % len(done)))
            continue
        best = backtest.choose(done)
        k, hl, st = best if best else (12, None, None)
        badge, why = backtest.verdict(st)
        if not fx and getattr(src, 'note', None):
            why += ' ' + src.note
        items = [(f, model.predict(f["home"], f["away"], done, k, hl)) for f in sorted(fx, key=lambda f: (f["date"], f.get("time", "")))]
        sections.append(dict(name=lg["name"], badge=badge, why=why, k=k, stats=st, items=items))
    return sections


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    keys = {"football-data.org": os.environ.get("FOOTBALL_DATA_KEY", ""), "api-football": os.environ.get("API_FOOTBALL_KEY", "")}
    secs = build(cfg, keys)
    out = cfg.get("output", "docs/index.html")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    report.render(secs, cfg["markets"], out)
    print("Yazildi:", out)
