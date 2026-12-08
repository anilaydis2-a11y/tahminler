"""Veri saglayicilari. Hepsi ayni formatta mac listesi dondurur:
finished: [{"date","home","away","ht":(h,a),"ft":(h,a)}]   fixtures: [{"date","time","home","away"}]
Sadece standart kutuphane (urllib) kullanilir."""
import csv, io, json, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TR = ZoneInfo("Europe/Istanbul")


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "kisisel-futbol-app/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _tr(iso_utc):
    d = datetime.fromisoformat(iso_utc.replace("Z", "+00:00")).astimezone(TR)
    return d.strftime("%Y-%m-%d"), d.strftime("%H:%M")


class FootballData:
    """football-data.org v4. Ucretsiz katman: 10 istek/dk, sinirli lig listesi (ikinci ligler genelde yok)."""
    def __init__(self, key, code, season=None, days=7):
        self.h = {"X-Auth-Token": key}; self.code = code; self.season = season; self.days = days
        self.base = "https://api.football-data.org/v4/competitions/%s/matches" % code

    def _matches(self, **q):
        if self.season:
            q["season"] = self.season
        return json.loads(_get(self.base + "?" + urllib.parse.urlencode(q), self.h))["matches"]

    def finished(self):
        out = []
        for m in self._matches(status="FINISHED"):
            s = m["score"]
            if s["halfTime"]["home"] is None or s["fullTime"]["home"] is None:
                continue
            out.append({"date": _tr(m["utcDate"])[0], "home": m["homeTeam"]["name"], "away": m["awayTeam"]["name"],
                        "ht": (s["halfTime"]["home"], s["halfTime"]["away"]),
                        "ft": (s["fullTime"]["home"], s["fullTime"]["away"])})
        return out

    def fixtures(self):
        t0 = datetime.now(timezone.utc).date(); t1 = t0 + timedelta(days=self.days)
        out = []
        for m in self._matches(dateFrom=t0.isoformat(), dateTo=t1.isoformat()):
            if m["status"] in ("SCHEDULED", "TIMED"):
                d, t = _tr(m["utcDate"])
                out.append({"date": d, "time": t, "home": m["homeTeam"]["name"], "away": m["awayTeam"]["name"]})
        return out


class ApiFootball:
    """API-Football v3 (api-sports.io). Ucretsiz: gunluk 100 istek. Lig kimligi: dashboard veya /leagues."""
    def __init__(self, key, league_id, season, days=7):
        self.h = {"x-apisports-key": key}; self.lid = league_id; self.season = season; self.days = days
        self.base = "https://v3.football.api-sports.io/fixtures"

    def _fx(self, **q):
        q.update(league=self.lid, season=self.season, timezone="Europe/Istanbul")
        return json.loads(_get(self.base + "?" + urllib.parse.urlencode(q), self.h))["response"]

    def finished(self):
        out = []
        for m in self._fx(status="FT"):
            ht = m["score"]["halftime"]; ft = m["score"]["fulltime"]
            if ht["home"] is None or ft["home"] is None:
                continue
            out.append({"date": m["fixture"]["date"][:10], "home": m["teams"]["home"]["name"],
                        "away": m["teams"]["away"]["name"],
                        "ht": (ht["home"], ht["away"]), "ft": (ft["home"], ft["away"])})
        return out

    def fixtures(self):
        t0 = datetime.now(TR).date(); t1 = t0 + timedelta(days=self.days)
        out = []
        for m in self._fx(**{"from": t0.isoformat(), "to": t1.isoformat(), "status": "NS"}):
            d = datetime.fromisoformat(m["fixture"]["date"])
            out.append({"date": d.strftime("%Y-%m-%d"), "time": d.strftime("%H:%M"),
                        "home": m["teams"]["home"]["name"], "away": m["teams"]["away"]["name"]})
        return out


class FootballDataCoUk:
    """football-data.co.uk CSV'leri: anahtar gerekmez. Sonuc dosyasi sezon CSV'si (HTHG/HTAG/FTHG/FTAG sutunlari),
    program icin fixtures.csv. Kod: I2 (Serie B), T1 (Super Lig), E0, SP1, D1, I1, F1 ..."""
    def __init__(self, div, season="2627", days=7, base="https://www.football-data.co.uk"):
        self.div = div; self.season = season; self.days = days; self.base = base

    @staticmethod
    def _d(s):
        for f in ("%d/%m/%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(s, f).date()
            except ValueError:
                pass
        return None

    def _rows(self, url):
        txt = _get(url).lstrip("﻿")
        return list(csv.DictReader(io.StringIO(txt)))

    def finished(self):
        out = []
        for r in self._rows("%s/mmz4281/%s/%s.csv" % (self.base, self.season, self.div)):
            try:
                d = self._d(r["Date"])
                if not d or r["HTHG"] == "" or r["FTHG"] == "":
                    continue
                out.append({"date": d.isoformat(), "home": r["HomeTeam"], "away": r["AwayTeam"],
                            "ht": (int(r["HTHG"]), int(r["HTAG"])), "ft": (int(r["FTHG"]), int(r["FTAG"]))})
            except (KeyError, ValueError):
                continue
        return out

    def fixtures(self):
        t0 = datetime.now(TR).date(); t1 = t0 + timedelta(days=self.days)
        out = []; rows = self._rows(self.base + "/fixtures.csv")
        mine = [r for r in rows if (r.get("Div") or "").strip() == self.div]
        dates = sorted(d for d in (self._d(r.get("Date", "")) for r in mine) if d)
        self.note = "[Tanı: fixtures.csv toplam %d satır, bu lig %d satır, tarih aralığı %s – %s, aranan %s – %s]" % (
            len(rows), len(mine), dates[0] if dates else "-", dates[-1] if dates else "-", t0, t1)
        for r in mine:
            d = self._d(r.get("Date", ""))
            if d and t0 <= d <= t1:
                out.append({"date": d.isoformat(), "time": r.get("Time", ""), "home": r["HomeTeam"], "away": r["AwayTeam"]})
        return out


def make(league, keys):
    p = league["provider"]
    days = league.get("days", 7)
    if p == "football-data.org":
        return FootballData(keys["football-data.org"], league["code"], league.get("season"), days)
    if p == "api-football":
        return ApiFootball(keys["api-football"], league["league_id"], league["season"], days)
    if p == "footballdata-couk":
        return FootballDataCoUk(league["code"], league.get("season", "2627"), days)
    raise ValueError("bilinmeyen saglayici: " + p)
