"""Takim performansi tabanli gol, mac sonucu, handikap ve korner olasiliklari.
Bu modül bahis oranlarini zorunlu girdi olarak kullanmaz.
"""
import csv, glob, math, os
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")
UK = ZoneInfo("Europe/London")


def _num(row, key):
    try:
        v = row.get(key, "")
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def load_history(data_dir, code):
    matches = []
    for path in sorted(glob.glob(os.path.join(data_dir, code + "_*.csv"))):
        season = os.path.basename(path)[-8:-4]
        with open(path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                try:
                    dt = datetime.strptime(r.get("Date", ""), "%d/%m/%Y").date()
                    hg, ag = _num(r, "FTHG"), _num(r, "FTAG")
                    hh, ah = _num(r, "HTHG"), _num(r, "HTAG")
                    if None in (hg, ag, hh, ah):
                        continue
                    matches.append({"date": dt, "home": r["HomeTeam"], "away": r["AwayTeam"],
                                    "hg": hg, "ag": ag, "hh": hh, "ah": ah,
                                    "hc": _num(r, "HC"), "ac": _num(r, "AC"), "season": season})
                except (ValueError, KeyError):
                    continue
    return sorted(matches, key=lambda x: x["date"])


def load_fixtures(path, code, days=7, today=None):
    if not os.path.exists(path):
        return []
    today = today or datetime.now(TR).date()
    out = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if (r.get("Div") or "").strip() != code:
                continue
            try:
                d = datetime.strptime(r["Date"], "%d/%m/%Y").date()
                time_s = (r.get("Time") or "12:00").strip()
                hh, mm = [int(x) for x in time_s.split(":")[:2]]
                local = datetime(d.year, d.month, d.day, hh, mm, tzinfo=UK).astimezone(TR)
                # Filtre, Turkiye saatindeki gune gore yapilir (Ingiltere saati ile gun kaymasi olabilir)
                if not (today <= local.date() <= today.fromordinal(today.toordinal() + days)):
                    continue
                out.append({"date": local.strftime("%Y-%m-%d"), "time": local.strftime("%H:%M"),
                            "home": r["HomeTeam"], "away": r["AwayTeam"], "league_code": code})
            except (ValueError, KeyError, TypeError):
                continue
    return sorted(out, key=lambda x: (x["date"], x["time"]))


def _mean(vals, default):
    return sum(vals) / len(vals) if vals else default


def _team_rates(history, team, venue):
    if venue == "home":
        rows = [m for m in history if m["home"] == team]
        gf, ga, cf, ca = "hg", "ag", "hc", "ac"
    else:
        rows = [m for m in history if m["away"] == team]
        gf, ga, cf, ca = "ag", "hg", "ac", "hc"
    rows = rows[-12:]
    return {"n": len(rows), "gf": [m[gf] for m in rows], "ga": [m[ga] for m in rows],
            "cf": [m[cf] for m in rows if m[cf] is not None],
            "ca": [m[ca] for m in rows if m[ca] is not None]}


def _poisson(lam, cap=12):
    p = [math.exp(-max(0.01, lam))]
    for k in range(1, cap + 1):
        p.append(p[-1] * lam / k)
    # Kalan kuyruk olasiligini son kovaya ekle.
    p[-1] += max(0.0, 1.0 - sum(p))
    return p


def _score_grid(lh, la, cap=12):
    ph, pa = _poisson(lh, cap), _poisson(la, cap)
    grid = {}
    for h, hp in enumerate(ph):
        for a, ap in enumerate(pa):
            grid[(h, a)] = hp * ap
    total = sum(grid.values()) or 1.0
    return {k: v / total for k, v in grid.items()}


def _prob_over_total(lam, line, cap=30):
    p = _poisson(lam, cap)
    whole = int(math.floor(line))
    return sum(p[whole + 1:]) if line == whole + 0.5 else sum(p[whole + 1:])


def _team_lambdas(history, home, away):
    if not history:
        return None
    lg_home = _mean([m["hg"] for m in history], 1.35)
    lg_away = _mean([m["ag"] for m in history], 1.10)
    h = _team_rates(history, home, "home")
    a = _team_rates(history, away, "away")
    if h["n"] < 3 or a["n"] < 3:
        return None
    # Kucuk orneklemlerde lig ortalamasina dogru yumusatma.
    h_attack = (sum(h["gf"]) + 4 * lg_home) / (h["n"] + 4)
    a_defence = (sum(a["ga"]) + 4 * lg_home) / (a["n"] + 4)
    a_attack = (sum(a["gf"]) + 4 * lg_away) / (a["n"] + 4)
    h_defence = (sum(h["ga"]) + 4 * lg_away) / (h["n"] + 4)
    lh = max(0.15, min(3.8, (h_attack / max(.2, lg_home)) * (a_defence / max(.2, lg_home)) * lg_home))
    la = max(0.15, min(3.5, (a_attack / max(.2, lg_away)) * (h_defence / max(.2, lg_away)) * lg_away))
    return lh, la, h, a


def predict(history, fixture):
    rates = _team_lambdas(history, fixture["home"], fixture["away"])
    if rates is None:
        return None
    lh, la, h, a = rates
    grid = _score_grid(lh, la)
    p_home = sum(v for (x, y), v in grid.items() if x > y)
    p_draw = sum(v for (x, y), v in grid.items() if x == y)
    p_away = max(0.0, 1 - p_home - p_draw)
    p_over = {str(line): sum(v for (x, y), v in grid.items() if x + y > line)
              for line in (1.5, 2.5, 3.5)}
    p_btts = sum(v for (x, y), v in grid.items() if x > 0 and y > 0)

    # Ilk yari gol beklentisi, tam mac gol ortalamasinin %43'u olarak modellenir.
    hht, aht = _score_grid(lh * .43, la * .43, cap=8), None
    # HTFT ortak skor matrisi: devre ve mac sonu skorlarini bagimsiz degil,
    # ikinci yari gol dagilimi uzerinden kur.
    half_grid = _score_grid(lh * .43, la * .43, cap=8)
    second_grid = _score_grid(lh * .57, la * .57, cap=8)
    combos = {k: 0.0 for k in ("1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2")}
    for (hh, ha), hp in half_grid.items():
        hs = "1" if hh > ha else "X" if hh == ha else "2"
        for (sh, sa), sp in second_grid.items():
            fs = "1" if hh + sh > ha + sa else "X" if hh + sh == ha + sa else "2"
            combos[hs + "/" + fs] += hp * sp

    # Asya handikapi: ev sahibi -0.5 / deplasman +0.5; bu cizgide iade yoktur.
    ah_home = p_home
    ah_away = p_draw + p_away

    # Korner: HC/AC verisi olan takim maclarindan ayni saha rolu icin tahmin.
    corner_available = all(len(x) >= 5 for x in (h["cf"], h["ca"], a["cf"], a["ca"]))
    corners = None
    if corner_available:
        lg_hc = _mean([m["hc"] for m in history if m["hc"] is not None], 5.4)
        lg_ac = _mean([m["ac"] for m in history if m["ac"] is not None], 4.4)
        home_for = _mean(h["cf"], lg_hc)
        away_against = _mean(a["ca"], lg_hc)
        away_for = _mean(a["cf"], lg_ac)
        home_against = _mean(h["ca"], lg_ac)
        lc_h = max(1.0, min(9.0, (home_for + away_against) / 2))
        lc_a = max(1.0, min(8.0, (away_for + home_against) / 2))
        total_c = _poisson(lc_h + lc_a, 30)
        corners = {"expected": [round(lc_h, 2), round(lc_a, 2)],
                   "over_8_5": sum(total_c[9:]), "under_8_5": sum(total_c[:9]),
                   "over_9_5": sum(total_c[10:]), "under_9_5": sum(total_c[:10]),
                   "over_10_5": sum(total_c[11:]), "under_10_5": sum(total_c[:11]),
                   "samples": min(len(h["cf"]), len(a["ca"]))}

    bests = [max(p_home, p_draw, p_away), max(p_over["2.5"], 1-p_over["2.5"]),
             max(p_btts, 1-p_btts), max(combos.values()), max(ah_home, ah_away)]
    if corners:
        bests.append(max(corners["over_9_5"], corners["under_9_5"]))
    sample_factor = min(1.0, min(h["n"], a["n"]) / 10)
    rank_score = (sum(bests) / len(bests) - .5) * sample_factor
    return {"xg": [round(lh, 2), round(la, 2)],
            "1x2": {"1": p_home, "X": p_draw, "2": p_away},
            "ou": {k: {"over": v, "under": 1-v} for k, v in p_over.items()},
            "btts": {"yes": p_btts, "no": 1-p_btts},
            "htft": combos,
            "ah": {"home_minus_0_5": ah_home, "away_plus_0_5": ah_away},
            "corners": corners, "samples": {"home": h["n"], "away": a["n"]},
            "rank_score": rank_score}
