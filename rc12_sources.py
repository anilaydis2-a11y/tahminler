"""Read-only auxiliary data. Untimed historical prices cannot enter the predictors."""
from pathlib import Path
from datetime import datetime,timedelta
from urllib.parse import urlparse
import csv,json,hashlib,math
from rc5_data import UK,TR
from rc5_daily import fixture_key
from rc6_daily import kickoff
import player_absence


def fair(values):
    if len(values)!=3 or any(not math.isfinite(v) or v<=1 for v in values):
        raise ValueError("Invalid decimal prices")
    raw=[1/v for v in values]
    return [p/sum(raw) for p in raw],sum(raw)-1


def price(row):
    for prefix in ("Avg","B365","PS"):
        try:
            value=[float(row[prefix+k]) for k in "HDA"]
            p,margin=fair(value)
            return dict(source=prefix,price=value,rate=p,margin=margin)
        except (ValueError,KeyError,TypeError):
            continue


def history_audit(files,day):
    count=covered=0
    latest={}
    for name in sorted(files):
        with (Path("data")/name).open(encoding="utf-8-sig",newline="") as f:
            for r in csv.DictReader(f):
                try:
                    date=str(datetime.strptime(r["Date"],"%d/%m/%Y").date())
                    if date>=day or not r.get("FTHG","").isdigit():
                        continue
                    league=r["Div"]
                    latest[league]=max(latest.get(league,""),date)
                except (KeyError,TypeError,ValueError,AttributeError):
                    continue
                count+=1
                covered+=int(price(r) is not None)
    return dict(rows=count,priced=covered,used_in_training=0,latest=latest)


def price_table(path=Path("data/fixtures.csv")):
    table={}
    if not path.exists():
        return table,None
    raw=path.read_bytes()
    for r in csv.DictReader(raw.decode("utf-8-sig").splitlines()):
        try:
            time=datetime.strptime(r["Date"]+" "+r["Time"],"%d/%m/%Y %H:%M").replace(tzinfo=UK).astimezone(TR)
            k=(str(time.date()),r["Div"],r["HomeTeam"].strip(),r["AwayTeam"].strip(),time.strftime("%H:%M"))
            if k in table or any(r.get(c) for c in ("FTHG","FTAG","HTHG","HTAG")):
                table[k]=None
            else:
                table[k]=price(r)
        except (ValueError,KeyError,TypeError,AttributeError):
            continue
    return table,hashlib.sha256(raw).hexdigest()


def load_optional(path):
    try:
        x=json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(x,list):
            return [v for v in x if isinstance(v,dict)]
    except (ValueError,OSError):
        pass
    return []


def lineups(f,now,rows):
    teams=set()
    for row in rows:
        try:
            if (fixture_key(row)!=fixture_key(f) or row["confirmed"] is not True or
                row["team"] not in (f["home"],f["away"])):
                continue
            when=datetime.fromisoformat(row["observed_at"])
            url=urlparse(row["source"])
            names=row["players"]
            if (url.scheme=="https" and url.hostname and isinstance(names,list) and len(names)==11 and
                len({name.strip().casefold() for name in names if isinstance(name,str) and name.strip()})==11
                and now-timedelta(hours=6)<=when<=now<kickoff(fixture_key(f))):
                teams.add(row["team"])
        except (ValueError,KeyError,TypeError,AttributeError):
            continue
    return len(teams)


def context(f,q,now,prices,stamp,source,rows):
    key=fixture_key(f)
    if not now<kickoff(key):
        raise ValueError("Late observation")
    market=None
    try:
        published=datetime.fromisoformat(source["utc"])
        if (source["downloads"]["fixtures"]=="updated" and published.tzinfo and
            now-timedelta(hours=6)<=published<=now and prices.get(key)):
            v=prices[key]
            market=dict(v,sha=stamp,observed=now.isoformat(),
                        difference=[q["1X2"][k]-p for k,p in zip("1X2",v["rate"],strict=True)])
    except (KeyError,TypeError,ValueError):
        pass
    try:
        absent=len(player_absence.load(f,now,kickoff(key)))
    except (AttributeError,ValueError,TypeError):
        absent=0
    return dict(odds=market,absences=absent,lineups=lineups(f,now,rows),adjusted=False)
