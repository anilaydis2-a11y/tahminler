"""Independent corner decisions for reporting. Never mutate results, training or models."""
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
import markets
import result_lookup as base
from result_lookup import load, events, half_ok, pair
from result_coverage import atomic

# Reviewed events, verified against ESPN's full-time box scores on 2026-12-22.
# league, event id, home/away ids, FT, wonCorners, PitchAPI id
REVIEWS = {
    ("B1","2026-12-12","20:15","RAAL La Louviere","Antwerp"):
        ("bel.1","401878922",["131235","17544"],[2,2],[4,6],"m_2Hy6xo"),
    ("E1","2026-12-12","15:30","Preston","Middlesbrough"):
        ("eng.2","401880094",["394","369"],[1,3],[10,4],"m_0wd3ea"),
    ("D1","2026-12-12","17:30","FC Koln","RB Leipzig"):
        ("ger.1","401884703",["122","11420"],[4,1],[4,13],"m_39cjIA")
}


def key(f):
    return tuple(f[k] for k in ("league_code","date","time","home","away"))


def url(review):
    return f"https://site.api.espn.com/apis/site/v2/sports/soccer/{review[0]}/summary?event={review[1]}"


def verify():
    """Optional online check. Abort on any change instead of accepting it blindly."""
    for k,review in REVIEWS.items():
        slug,eid,ids,ft,corners,_ = review
        with urlopen(url(review),timeout=15) as stream:
            data = json.load(stream)
        h = data["header"]
        c, = h["competitions"]
        kickoff = datetime.fromisoformat(c["date"].replace("Z","+00:00"))
        if (h["league"]["slug"]!=slug or str(h["id"])!=eid or str(c["id"])!=eid or
            c["status"]["type"]["name"]!="STATUS_FULL_TIME" or not kickoff.tzinfo or
            kickoff.astimezone(markets.TR).strftime("%Y-%m-%d %H:%M")!=k[1]+" "+k[2]):
            raise ValueError(k)
        for i,side in enumerate(("home","away")):
            team, = [t for t in c["competitors"] if t["homeAway"]==side]
            stats, = [t for t in data["boxscore"]["teams"] if t["homeAway"]==side]
            count, = [s["displayValue"] for s in stats["statistics"] if s["name"]=="wonCorners"]
            if (str(team["team"]["id"])!=ids[i] or str(stats["team"]["id"])!=ids[i]
                    or int(team["score"])!=ft[i] or int(count)!=corners[i]):
                raise ValueError(k)
        print(eid, "OK", corners)


def local_pair(m):
    # markets.load_history returns floats, while cache fields are integers.
    v = [m.get("hc"),m.get("ac")]
    if all(type(x) in (int,float) and x>=0 and float(x).is_integer() for x in v):
        return [int(x) for x in v]


def decision(k,row,history):
    if not row or row.get("status")!="finished" or not pair(row.get("corners")) or not history:
        return None
    cache = row["corners"]
    local = local_pair(history[0]) if len(history)==1 else None
    if len(history)==1 and (local is None or cache==local):
        return None
    source = row.get("corners_source",row.get("source",""))
    data = dict(key=list(k),source=source,cache=cache,football_data=local,espn=None,
                url=None,chosen=None,state="review",reason="no_confirmed_majority")
    if len(history)!=1:
        return dict(data,reason="duplicate_history")
    review = REVIEWS.get(k)
    if not review:
        return data
    _,_,_,ft,confirmed,mid = review
    old = history[0]
    if (source!="PitchAPI" or row.get("match_id")!=mid or row["score"]!=ft
            or [old["hg"],old["ag"]]!=ft or row["key"]!="|".join([k[0],k[1],k[3],k[4]])):
        return dict(data,reason="identity_or_score")
    data.update(espn=confirmed,url=url(review))
    if confirmed in (cache,local):
        data.update(chosen=confirmed,state="resolved",reason="ESPN + "+("PitchAPI" if cache==confirmed else "Football-Data"))
    return data


def resolve(index,f,ms):
    m = base.resolve(index,f,ms)
    k = key(f)
    d = decision(k,index.get(k),ms)
    if d and m is not None:
        hc,ac = d["chosen"] or [None,None]
        return dict(m,hc=hc,ac=ac)
    return m


def scan():
    index = load()
    groups = defaultdict(list)
    for code in sorted({k[0] for k in index}):
        for m in markets.load_history("data",code):
            groups[code,m["date"],m["home"],m["away"]].append(m)
    out = []
    for k,row in sorted(index.items()):
        day = datetime.fromisoformat(k[1]+"T"+k[2]).replace(tzinfo=markets.TR).astimezone(markets.UK).date()
        d = decision(k,row,groups[k[0],day,k[3],k[4]])
        if d:
            out.append(d)
    atomic(Path("docs/rc4-corners.json"),out)
    return out


if __name__=="__main__":
    verify()
