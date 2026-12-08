"""Iki yarili Poisson modeli (bagimlilik yok). Mac kaydi:
{"date": "2026-11-20", "home": str, "away": str, "ht": (h, a), "ft": (h, a)}"""
import math
from collections import defaultdict, Counter
from datetime import date

COMBOS = ["1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2"]


def sym(a, b):
    return "1" if a > b else ("X" if a == b else "2")


def combo_of(ht, ft):
    return sym(*ht) + "/" + sym(*ft)


def pois(l, mx=8):
    p = [math.exp(-l)]
    for i in range(1, mx + 1):
        p.append(p[-1] * l / i)
    return p


def _w(m, today, half_life):
    if not half_life:
        return 1.0
    d = (today - date.fromisoformat(m["date"])).days
    return 0.5 ** (max(d, 0) / half_life)


def league_means(matches, today=None, half_life=None):
    today = today or date.today()
    tw = h1 = a1 = h2 = a2 = 0.0
    for m in matches:
        w = _w(m, today, half_life)
        tw += w
        h1 += w * m["ht"][0]; a1 += w * m["ht"][1]
        h2 += w * (m["ft"][0] - m["ht"][0]); a2 += w * (m["ft"][1] - m["ht"][1])
    return {"h1": h1 / tw, "a1": a1 / tw, "h2": h2 / tw, "a2": a2 / tw}


def team_table(matches, today=None, half_life=None):
    """Takim -> [n, sc1, ce1, sc2, ce2] (agirlikli, tum sahalar)."""
    today = today or date.today()
    t = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, 0.0])
    for m in matches:
        w = _w(m, today, half_life)
        ht, ft = m["ht"], m["ft"]
        s2 = (ft[0] - ht[0], ft[1] - ht[1])
        for team, i, j in ((m["home"], 0, 1), (m["away"], 1, 0)):
            r = t[team]
            r[0] += w; r[1] += w * ht[i]; r[2] += w * ht[j]
            r[3] += w * s2[i]; r[4] += w * s2[j]
    return t


def predict(home, away, matches, k=6.0, half_life=None, today=None):
    """Tum pazarlari dondurur. Takim verisi yoksa None."""
    tab = team_table(matches, today, half_life)
    if home not in tab or away not in tab:
        return None
    lg = league_means(matches, today, half_life)
    m1 = (lg["h1"] + lg["a1"]) / 2
    m2 = (lg["h2"] + lg["a2"]) / 2

    def st(team):
        n, sc1, ce1, sc2, ce2 = tab[team]
        f = lambda x, m: ((x + k * m) / (n + k)) / m
        return f(sc1, m1), f(ce1, m1), f(sc2, m2), f(ce2, m2)

    ah1, dh1, ah2, dh2 = st(home)
    aa1, da1, aa2, da2 = st(away)
    lam = (lg["h1"] * ah1 * da1, lg["a1"] * aa1 * dh1,
           lg["h2"] * ah2 * da2, lg["a2"] * aa2 * dh2)
    P = [pois(x) for x in lam]
    G = len(P[0])
    htft = defaultdict(float); ou = defaultdict(float)
    ms = defaultdict(float); btts = defaultdict(float)
    for a in range(G):
        for b in range(G):
            p1 = P[0][a] * P[1][b]
            for c in range(G):
                for d in range(G):
                    p = p1 * P[2][c] * P[3][d]
                    fh, fa = a + c, b + d
                    htft[sym(a, b) + "/" + sym(fh, fa)] += p
                    ms[sym(fh, fa)] += p
                    ou["ust" if fh + fa > 2 else "alt"] += p
                    btts["var" if fh > 0 and fa > 0 else "yok"] += p
    tot = sum(htft.values())
    htft = {c: htft[c] / tot for c in COMBOS}
    ms = {s: ms[s] / tot for s in "1X2"}
    ht = {s: sum(v for c, v in htft.items() if c[0] == s) for s in "1X2"}
    return {"htft": htft, "ht": ht, "ms": ms,
            "ou25": {k_: v / tot for k_, v in ou.items()},
            "btts": {k_: v / tot for k_, v in btts.items()},
            "xg": {"ht": (lam[0], lam[1]), "st": (lam[2], lam[3]),
                   "ft": (lam[0] + lam[2], lam[1] + lam[3])}}


def baseline(matches):
    """Lig sikligi (+0.5 duzeltme) - modelin gecmesi gereken cita."""
    n = len(matches)
    c = Counter(combo_of(m["ht"], m["ft"]) for m in matches)
    htft = {x: (c[x] + 0.5) / (n + 4.5) for x in COMBOS}
    cm = Counter(sym(*m["ft"]) for m in matches)
    ms = {s: (cm[s] + 0.5) / (n + 1.5) for s in "1X2"}
    return {"htft": htft, "ms": ms}
