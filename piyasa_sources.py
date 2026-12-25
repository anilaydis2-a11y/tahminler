"""Read-only adapters for publicly displayed football popularity lists."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import csv, json, os, re
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from urllib.error import HTTPError

TR = ZoneInfo("Europe/Istanbul")
URLS = {
    "Bilyoner": "https://apingw.bilyoner.com/v3/mobile/aggregator/gamelist/events/selections/popular?bulletinType=2&mainPage=false&tabType=1",
    "Misli": "https://apivx.misli.com/api/web/v1/statistics/iddaa/most-played?type=SOCCER&limit=20",
    "Nesine": "https://kapi.nesine.com/api/v1/KStreamsAll/PreBetAll?orderType=1",
    "İddaa": "https://sportsbookv2.iddaa.com/sportsbook/get-populer-bet-list?sportId=1&limit=20",
}
PAGES = {
    "Bilyoner":"https://www.bilyoner.com/iddaa/populer-bahisler",
    "Misli":"https://www.misli.com/iddaa/en-cok-oynanan-tum-maclar",
    "Nesine":"https://www.nesine.com/iddaa/dakika-bahis/futbol",
    "İddaa":"https://www.iddaa.com/populer-bahisler/futbol",
    "Oley":"https://www.oley.com/",
}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def fetch(url):
    req=Request(url,headers={"Accept":"application/json","User-Agent":"FutbolAnaliz/13.1"})
    with build_opener(NoRedirect).open(req,timeout=10) as f:
        data=f.read(2_000_001)
        if len(data)>2_000_000 or int(f.headers.get("Age","0"))>1800:
            raise ValueError("size or cache")
        return json.loads(data.decode("utf-8-sig"))

def clean(x):
    if not isinstance(x,str) or not 0<len(x.strip())<=160:
        raise ValueError("invalid text")
    return " ".join(x.split())

def number(x):
    if type(x) is not int or not 0<x<10**12:
        raise ValueError("invalid number")
    return x

def row(eid,teams,kick,market,option,unit,value):
    if isinstance(teams,str):
        teams=teams.split(" - ")
    home,away=map(clean,teams)
    if kick and (kick.second or kick.microsecond):
        raise ValueError("kickoff")
    return dict(eid=number(eid) if eid is not None else None,home=home,away=away,
                kick=kick,market=clean(market),option=clean(option),unit=unit,value=number(value))

def parse_one(site,x,rank):
    if site=="Bilyoner":
        if x["et"]!=1:
            return
        m=x["market"]
        kick=datetime.strptime(x["esd"],"%Y-%m-%d %H:%M:%S").replace(tzinfo=TR)
        return row(x["id"],x["en"],kick,m["mrn"],m["n"],"adet",m["count"])
    if site=="Misli":
        if x["sportType"]!="SOCCER":
            return
        kind=x["marketType"],x["marketSubType"]
        name="Maç Sonucu" if kind==(1,1) else None
        if kind==(2,101):
            line=float(x["specialOddsValue"])
            if line in {i+.5 for i in range(12)}:
                name=f"Alt/Üst {line}"
        if not name:
            return
        # Ordering is the only displayed metric. The denominator is undocumented.
        kick=datetime.fromtimestamp(number_ms(x["dateTime"])/1000,TR)
        return row(x["eventId"],(x["homeTeam"],x["awayTeam"]),kick,name,x["mostPlayedOutcome"],"sıra",rank)
    if site=="İddaa":
        if x["sportId"]!=1:
            return
        val=str(x["totalPlayedRoundStr"]).strip()
        if not re.fullmatch(r"[0-9]{1,11}\+?",val):
            return
        kick=datetime.fromtimestamp(number(x["eventDate"]),TR)
        return row(x["eventId"],x["eventName"],kick,x["marketName"],x["outcomeName"],
                   "alt sınır" if val.endswith("+") else "adet",int(val.rstrip("+")))
    if site=="Nesine":
        if x["SI"]==1:
            return row(x["EID"],x["EN"],None,x["MN"],x["ONA"],"adet",x["C"])

def number_ms(x):
    if type(x) is not int or not 10**12<=x<10**13:
        raise ValueError("epoch ms")
    return x

def parse(site,body):
    if site=="Nesine":
        if body["sc"]!=200:
            raise ValueError("Nesine")
        items=body["d"]["data"]
    elif site=="İddaa":
        if body["isSuccess"] is not True:
            raise ValueError("İddaa")
        groups=body["data"]
        if not isinstance(groups,dict) or not all(isinstance(g,list) for g in groups.values()):
            raise ValueError("groups")
        items=[item for g in groups.values() for item in g]
    else:
        if body.get("success") is False:
            raise ValueError("unsuccessful")
        items=body["data"]
    if not isinstance(items,list) or len(items)>2000:
        raise ValueError("items")
    out=[]
    for rank,item in enumerate(items,1):
        try:
            r=parse_one(site,item,rank)
            if r:
                out.append(r)
        except (KeyError,TypeError,AttributeError,ValueError,OverflowError,OSError):
            continue
    return out,len(items)-len(out)

def oley(items,now):
    if not isinstance(items,list) or len(items)>2000:
        raise ValueError("schema")
    out=[]
    for v in items:
        try:
            stamp=datetime.fromisoformat(v["observed_at"])
            start=datetime.fromisoformat(v["kickoff"])
            if not stamp.tzinfo or not start.tzinfo or not now-timedelta(hours=6)<=stamp<=now<start:
                continue
            if v["unit"] not in ("adet","alt sınır","sıra") or not re.fullmatch(r"\d{1,11}",str(v["value"])):
                continue
            item=row(None,(v["home"],v["away"]),start.astimezone(TR),v["market"],v["option"],v["unit"],int(v["value"]))
            out.append(dict(item,observed=stamp.astimezone(TR).isoformat(timespec="seconds")))
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    return out,len(items)-len(out)

def collect(site,now,getter=fetch):
    mode="Otomatik"
    try:
        if site!="Oley":
            rows,rejected=parse(site,getter(URLS[site]))
        else:
            url=os.environ.get("PIYASA_OLEY_URL","")
            path=Path("piyasa_oley.csv")
            if url:
                mode="Harici JSON"
                loc=urlsplit(url)
                if loc.scheme!="https" or not loc.hostname or loc.username or loc.password:
                    raise ValueError("address")
                items=getter(url)
            elif path.is_file():
                mode="CSV"
                with path.open(encoding="utf-8-sig",newline="") as stream:
                    items=list(csv.DictReader(stream))
            else:
                return [],dict(mode="İsteğe bağlı",status="JSON veya CSV bekleniyor",rejected=0)
            rows,rejected=oley(items,now)
        status="Alındı" if rows else ("Kullanılabilir satır yok" if rejected else "Liste boş")
        return rows,dict(mode=mode,status=status,rejected=rejected)
    except HTTPError as e:
        status="HTTP "+str(e.code)
    except (OSError,TimeoutError):
        status="Bağlantı kurulamadı"
    except Exception:
        status="Veri doğrulanamadı"
    return [],dict(mode=mode,status=status,rejected=0)
