"""Yuruyen-ileri (walk-forward) test: her mac, sadece kendinden once oynananlarla tahmin edilir."""
import math
from model import predict, baseline, combo_of, sym, COMBOS


def run(matches, k, half_life=None, warmup=None, last=None):
    ms = sorted(matches, key=lambda m: m["date"])
    warmup = warmup if warmup is not None else max(40, len(ms) // 3)
    idx = list(range(warmup, len(ms)))
    if last:
        idx = idx[-last:]
    r = dict(n=0, ll_h=0.0, ll_hb=0.0, ll_m=0.0, ll_mb=0.0, top_h=0, top_hb=0, top_m=0, top_mb=0)
    for i in idx:
        past = ms[:i]
        x = ms[i]
        p = predict(x["home"], x["away"], past, k, half_life, today=_d(x["date"]))
        if p is None:
            continue
        b = baseline(past)
        yh = combo_of(x["ht"], x["ft"]); ym = sym(*x["ft"])
        r["n"] += 1
        r["ll_h"] += -math.log(p["htft"][yh]); r["ll_hb"] += -math.log(b["htft"][yh])
        r["ll_m"] += -math.log(p["ms"][ym]); r["ll_mb"] += -math.log(b["ms"][ym])
        r["top_h"] += max(p["htft"], key=p["htft"].get) == yh
        r["top_hb"] += max(b["htft"], key=b["htft"].get) == yh
        r["top_m"] += max(p["ms"], key=p["ms"].get) == ym
        r["top_mb"] += max(b["ms"], key=b["ms"].get) == ym
    n = r["n"]
    if n == 0:
        return None
    out = {k_: (v / n if k_ != "n" else v) for k_, v in r.items()}
    out["uniform_h"] = math.log(9)
    return out


def _d(s):
    from datetime import date
    return date.fromisoformat(s)


def choose(matches, ks=(3, 6, 12, 30, 80), half_lives=(None, 180), last=150):
    """En iyi (k, yari omur) ikilisini ve istatistiklerini dondurur."""
    best = None
    for hl in half_lives:
        for k in ks:
            s = run(matches, k, hl, last=last)
            if s and (best is None or s["ll_h"] < best[2]["ll_h"]):
                best = (k, hl, s)
    return best


def verdict(s):
    """Modelin tabana karsi durumu -> (rozet, aciklama). Bilerek temkinli."""
    if not s or s["n"] < 60:
        return "veri-az", "Test icin yeterli mac yok; olasiliklari kaba tahmin say."
    gain_h = s["ll_hb"] - s["ll_h"]
    gain_m = s["ll_mb"] - s["ll_m"]
    # Esikler kaba: yuzlerce macta bile kucuk farklar gurultu olabilir.
    if gain_h > 0.05 and gain_m > 0.02:
        return "iyi", "Model lig-siklik tabanini hem İY/MS hem 1X2'de net geciyor."
    if gain_h > 0.015:
        return "orta", "Model tabani hafif geciyor; fark gurultu icinde olabilir."
    return "zayif", "Model tabani gecemiyor; takima ozel sinyal yok. Lig ortalamasina yakin oku."
