"""Supplement missing half-time scores from a matched ESPN summary."""
from collections import Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.request import urlopen
import json
from alternate_results import TR,canonical,norm,pair
from rc3_fixtures import LEAGUES,fetch
from result_coverage import atomic

ALIASES = {"P1":[("Sp Lisbon","Sporting CP","Sporting Lisbon","Sporting Clube de Portugal"),
                 ("Sp Braga","Braga","Sporting Braga","SC Braga"),
                 ("Academico Viseu","Académico de Viseu","Académico de Viseu FC"),
                 ("Estoril","Estoril Praia","GD Estoril Praia")]}


def team(code,name):
    for group in ALIASES.get(code,[]):
        if norm(name) in map(norm,group):
            return norm(group[0])
    return canonical(code,name)


def url(slug,eid):
    return f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/summary?event={eid}"


def summary(slug,eid):
    with urlopen(url(slug,eid),timeout=8) as res:
        return json.load(res)


def identity(c,f):
    stamp = datetime.fromisoformat(c["date"].replace("Z","+00:00"))
    if not stamp.tzinfo or stamp.astimezone(TR).strftime("%Y-%m-%d %H:%M")!=f["date"]+" "+f["time"]:
        return False
    code = f["league_code"]
    sides = {x["homeAway"]:x for x in c["competitors"]}
    return (len(c["competitors"])==2 and set(sides)=={"home","away"} and
            team(code,f["home"])!=team(code,f["away"]) and
            all(team(code,sides[k]["team"]["displayName"])==team(code,f[k]) for k in sides))


def check(row,eid,data):
    f = row["fixture"]
    h = data["header"]
    c, = h["competitions"]
    status = c["status"]["type"]
    if (str(h["id"])!=eid or str(c["id"])!=eid or h["league"]["slug"]!=LEAGUES[f["league_code"]]
            or status["name"]!="STATUS_FULL_TIME" or status["completed"] is not True or not identity(c,f)):
        return "identity_or_status"
    halves = []
    for i,side in enumerate(("home","away")):
        t, = [t for t in c["competitors"] if t["homeAway"]==side]
        if str(t["score"])!=str(row["score"][i]):
            return "score_conflict"
        periods = [str(v["displayValue"]) for v in t.get("linescores",[])]
        if len(periods)!=2 or not all(v.isascii() and v.isdigit() for v in periods):
            return "incomplete"
        if sum(map(int,periods))!=row["score"][i]:
            return "period_conflict"
        halves.append(int(periods[0]))
    if row.get("half") is not None and row["half"]!=[]:
        return "preserved"
    row.update(half=halves,half_source="ESPN",rc8_event=eid)
    return "filled"


def run(root=Path("."),now=None,board=fetch,detail=summary):
    now = now or datetime.now(TR)
    cache,report = {},[]
    calls = 0
    for path in sorted((root/"results").glob("*.json"),reverse=True):
        try:
            day = datetime.fromisoformat(path.stem).date()
        except ValueError:
            continue
        if not now.date()-timedelta(days=30)<=day<=now.date():
            continue
        data = json.loads(path.read_text(encoding="utf8"))
        if data.get("date")!=path.stem:
            continue
        ids = Counter(r["key"] for r in data["rows"])
        dirty = False
        for r in data["rows"]:
            f = r["fixture"]
            code = f["league_code"]
            if (code not in LEAGUES or f["date"]!=path.stem or ids[r["key"]]!=1 or
                    r["key"]!="|".join([code,f["date"],f["home"],f["away"]]) or
                    r["status"]!="finished" or not pair(r.get("score")) or r.get("half") not in (None,[])):
                continue
            kick = datetime.fromisoformat(f["date"]+"T"+f["time"]).replace(tzinfo=TR)
            if now<kick+timedelta(hours=3):
                continue
            slug = LEAGUES[code]
            key = slug,kick.astimezone(timezone.utc).date()
            item = dict(key=r["key"],state="deferred")
            report.append(item)
            try:
                if calls>=16:
                    continue
                if key not in cache:
                    calls+=1
                    cache[key]=board(*key)
                payload=cache[key]
                if payload["leagues"][0]["slug"]!=slug:
                    item["state"]="league_conflict"
                    continue
                events = [x for x in payload["events"] if len(x["competitions"])==1 and identity(x["competitions"][0],f)]
                if len(events)!=1:
                    item["state"]="ambiguous" if events else "unmatched"
                    continue
                eid = str(events[0]["id"])
                if not eid.isascii() or not eid.isdigit() or calls>=16:
                    continue
                calls+=1
                item["url"]=url(slug,eid)
                item["state"]=check(r,eid,detail(slug,eid))
                if item["state"]=="filled":
                    item["half"]=r["half"]
                    dirty=True
            except Exception as exc:
                item.update(state="error",error=type(exc).__name__)
        if dirty:
            atomic(path,data)
    result = dict(day=str(now.date()),requests=calls,rows=report,states=dict(Counter(v["state"] for v in report)))
    (root/"docs").mkdir(exist_ok=True)
    atomic(root/"docs/rc8-sources.json",result)
    print("RC8 ESPN",calls,result["states"])
    return result


if __name__=="__main__":
    run()
