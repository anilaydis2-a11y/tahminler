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
        d = json.loads(_get(self.base + "?" + urllib.parse.urlencode(q), self.h))
        self.errors = d.get("errors") or None  # API hatalari 200 kodu ile "errors" icinde gelir
        self.results = d.get("results")
        return d["response"]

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
                date_s, time_s = d.isoformat(), r.get("Time", "")
                try:  # football-data.co.uk saatleri Ingiltere saatidir -> Istanbul'a cevir
                    hh, mm = time_s.split(":")
                    dt = datetime(d.year, d.month, d.day, int(hh), int(mm), tzinfo=ZoneInfo("Europe/London")).astimezone(TR)
                    date_s, time_s = dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
                except ValueError:
                    pass
                out.append({"date": date_s, "time": time_s, "home": r["HomeTeam"], "away": r["AwayTeam"]})
        return out


def _norm(n):
    import unicodedata, re
    n = n.replace("ı", "i").replace("İ", "I")
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"[^a-z0-9 ]", " ", n)
    stop = {"fc", "ac", "as", "us", "ssc", "sc", "afc", "cf", "calcio", "spor", "sk", "ss", "fk", "a", "s", "1", "sv"}
    return " ".join(w for w in n.split() if w not in stop)


class Hybrid(FootballDataCoUk):
    """Gecmis skorlar football-data.co.uk'tan, program (fikstur) API-Football'dan.
    Takim adlari iki kaynakta farkli yazildigi icin benzerlikle eslestirilir."""
    def __init__(self, div, season, league_id, api_season, api_key, days=7):
        super().__init__(div, season, days)
        self.api = ApiFootball(api_key, league_id, api_season, days)
        self._done = None

    def finished(self):
        self._done = super().finished()
        return self._done

    def fixtures(self):
        import difflib
        names = sorted({m["home"] for m in (self._done or [])} | {m["away"] for m in (self._done or [])})
        key = {_norm(n): n for n in names}
        def match(n):
            k = _norm(n)
            if k in key:
                return key[k], True
            c = difflib.get_close_matches(k, list(key), n=1, cutoff=0.6)
            return (key[c[0]], True) if c else (n, False)
        out, bad = [], []
        for f in self.api.fixtures():
            h, ok1 = match(f["home"]); a, ok2 = match(f["away"])
            if not ok1: bad.append(f["home"])
            if not ok2: bad.append(f["away"])
            out.append(dict(f, home=h, away=a))
        self.note = "[Program API-Football'dan: %d mac%s%s]" % (
            len(out), "; eslesmeyen takim: " + ", ".join(sorted(set(bad))) if bad else "",
            "; API HATASI: %s" % json.dumps(self.api.errors, ensure_ascii=False) if getattr(self.api, "errors", None) else "")
        return out


def sportsdb_fixtures(league_id, days=7, key="3"):
    """TheSportsDB ucretsiz anahtar ("3"): ligin siradaki maclari. Donus: (liste, hata_notu)."""
    url = "https://www.thesportsdb.com/api/v1/json/%s/eventsnextleague.php?id=%s" % (key, league_id)
    try:
        ev = json.loads(_get(url)).get("events") or []
    except Exception as e:
        return [], "TheSportsDB hatasi: %s: %s" % (type(e).__name__, e)
    t0 = datetime.now(TR).date(); t1 = t0 + timedelta(days=days)
    out = []
    for e in ev:
        try:
            ts = e.get("strTimestamp") or (e["dateEvent"] + "T" + (e.get("strTime") or "00:00:00"))
            d = datetime.fromisoformat(ts.replace("Z", "")).replace(tzinfo=timezone.utc).astimezone(TR)
            if t0 <= d.date() <= t1:
                out.append((d.strftime("%Y-%m-%d"), d.strftime("%H:%M"), e["strHomeTeam"], e["strAwayTeam"]))
        except (KeyError, ValueError):
            continue
    return out, "TheSportsDB: %d mac geldi, %d tanesi aranan tarihte" % (len(ev), len(out))


class WithManual:
    """Otomatik programa ek olarak config.json'daki elle yazilmis maclari ekler.
    Takim adlari gecmis verideki adlara benzerlikle eslestirilir (Sudtirol = Sud Tirol)."""
    def __init__(self, src, manual, sportsdb_id=None, days=7):
        self.src = src; self.manual = list(manual or []); self.note = ""
        self.sdb = sportsdb_id; self.days = days

    def finished(self):
        self._done = self.src.finished()
        if hasattr(self.src, "_done"):
            self.src._done = self._done
        return self._done

    def fixtures(self):
        import difflib
        auto = self.src.fixtures()
        sdb_note = ""
        if self.sdb:
            extra, sdb_note = sportsdb_fixtures(self.sdb, self.days)
            have = {(f["date"], _norm(f["home"])) for f in auto}
            self.manual += [x for x in extra if (x[0], _norm(x[2])) not in have]
        names = sorted({m["home"] for m in self._done} | {m["away"] for m in self._done})
        key = {_norm(n): n for n in names}
        def match(n):
            k = _norm(n)
            if k in key:
                return key[k], True
            c = difflib.get_close_matches(k, list(key), n=1, cutoff=0.6)
            return (key[c[0]], True) if c else (n, False)
        out, bad = list(auto), []
        for d, t, h, a in self.manual:
            h2, o1 = match(h); a2, o2 = match(a)
            if not o1: bad.append(h)
            if not o2: bad.append(a)
            out.append({"date": d, "time": t, "home": h2, "away": a2})
        self.note = "[co.uk program: %d mac; %s; toplam eklenen: %d%s]" % (
            len(auto), sdb_note or "TheSportsDB kapali", len(self.manual),
            "; eslesmeyen takim: " + ", ".join(sorted(set(bad))) if bad else "")
        return out


def make(league, keys):
    src = _make(league, keys)
    if league.get("manual") or league.get("sportsdb_id"):
        return WithManual(src, league.get("manual"), league.get("sportsdb_id"), league.get("days", 7))
    return src


def _make(league, keys):
    p = league["provider"]
    days = league.get("days", 7)
    if p == "football-data.org":
        return FootballData(keys["football-data.org"], league["code"], league.get("season"), days)
    if p == "api-football":
        return ApiFootball(keys["api-football"], league["league_id"], league["season"], days)
    if p == "footballdata-couk":
        return FootballDataCoUk(league["code"], league.get("season", "2627"), days)
    if p == "hybrid":
        return Hybrid(league["code"], league.get("season", "2627"), league["league_id"], league["api_season"],
                      keys["api-football"], days)
    raise ValueError("bilinmeyen saglayici: " + p)
