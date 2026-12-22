"""Independent scoreboard comparison. Never publishes external fixtures."""
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from alternate_results import TR, canonical
from result_coverage import atomic
import rc1

LEAGUES = dict(zip("T1 D1 D2 I1 I2 E0 E1 E2 SP1 SP2 F1 F2 P1 N1".split(),
                   "tur.1 ger.1 ger.2 ita.1 ita.2 eng.1 eng.2 eng.3 esp.1 esp.2 fra.1 fra.2 por.1 ned.1".split(), strict=True))


def fetch(slug, day):
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day:%Y%m%d}"
    with urlopen(url, timeout=8) as res:
        return json.load(res)


def collect(code, now, getter):
    slug = LEAGUES[code]
    found = {}
    errors = []
    for day in (now.date()-timedelta(days=1), now.date()):
        try:
            data = getter(slug, day)
            if data["leagues"][0]["slug"] != slug or not isinstance(data["events"],list):
                raise ValueError("league")
            for event in data["events"]:
                stamp = datetime.fromisoformat(event["date"].replace("Z","+00:00"))
                if not stamp.tzinfo:
                    raise ValueError("timezone")
                stamp = stamp.astimezone(TR)
                if stamp.date()!=now.date() or stamp<=now:
                    continue
                status = event["status"]["type"]["name"]
                if status in ("STATUS_POSTPONED","STATUS_CANCELED","STATUS_CANCELLED"):
                    continue
                if status != "STATUS_SCHEDULED":
                    raise ValueError("status")
                teams = {c["homeAway"]:c["team"]["displayName"] for c in event["competitions"][0]["competitors"]}
                item = (code,teams["home"],teams["away"],stamp.strftime("%H:%M"))
                if found.setdefault(event["id"],item) != item:
                    raise ValueError("duplicate")
        except Exception as exc:
            errors.append([code,day.isoformat(),type(exc).__name__])
    return list(found.values()), errors


def compare(local, external, errors):
    groups = defaultdict(lambda: [[],[]])
    for i,rows in enumerate((local,external)):
        for code,h,a,time in rows:
            groups[code,canonical(code,h),canonical(code,a)][i].append((h,a,time))
    details = []
    for (code,h,a),(left,right) in sorted(groups.items()):
        if max(len(left),len(right))>1 or not h or not a or h==a:
            state = "ambiguous"
        elif not left:
            state = "external_only"
        elif not right:
            state = "local_only"
        elif left[0][2]!=right[0][2]:
            state = "time_conflict"
        else:
            state = "matched"
        details.append(dict(league=code,local=left,espn=right,state=state))
    n = sum(d["state"]=="matched" for d in details)
    return dict(matched=n, local=len(local), external=len(external), errors=errors, rows=details,
                all_agree=bool(n and not errors and n==len(details)))


def run(getter=fetch):
    docs = Path("docs")
    meta = json.loads((docs/"fixture-reliability.json").read_text())
    now = datetime.fromisoformat(meta["generated"]).astimezone(TR)
    if set(LEAGUES)!=rc1.CODES or str(now.date())!=meta["date"]:
        raise ValueError("Scope or date mismatch")
    p = Path("production4_archive")/(meta["date"]+".json")
    items = json.loads(p.read_text()) if p.exists() else {}
    local = []
    for item in items.values():
        f = item["fixture"]
        if f["date"]==meta["date"] and f["time"]>now.strftime("%H:%M"):
            local.append((f["league_code"],f["home"],f["away"],f["time"]))
    external,errors = [],[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows,issues in pool.map(lambda code:collect(code,now,getter),sorted(LEAGUES)):
            external.extend(rows)
            errors.extend(issues)
    if meta["warning"] or meta["source_errors"]:
        errors.append(["local",meta["date"],"source_warning"])
    data = compare(local,external,errors)
    data.update(reference=meta["generated"],provider="ESPN",leagues=len(LEAGUES),
                checked=datetime.now(TR).isoformat())
    atomic(docs/"rc3-fixtures.json",data)
    print({k:v for k,v in data.items() if k!="rows"})


if __name__=="__main__":
    run()
