"""Produce an isolated RC7 report and append only genuine pre-kickoff forecasts."""
from collections import defaultdict
from datetime import datetime
from itertools import groupby
from pathlib import Path
import json
from threadpoolctl import threadpool_limits
from rc3_audit import gap
from rc5_daily import DOC,read,sha,atomic,dump,csvout,fixture_key,upcoming
from rc5_data import TR,read_history
from rc6_daily import digest,kickoff,production
from rc7_model import fit
from rc7_policy import (LABELS,ALL,normalize_ht,result,metric,select,histories,
                        strategy,decide,comparison,weekly)

ARCH = Path("rc7_shadow")
FILES = ("rc7_daily.py","rc7_model.py","rc7_policy.py")
V6 = Path("rc6_shadow")


def legacy():
    rows = []
    for path in sorted(Path("prospective_archive").glob("*.json")):
        if path.name=="protocol.json":
            continue
        item = read(path)
        src = item["challenger"]
        if "1X2" not in src or "HTFT" not in src:
            continue
        fixed = normalize_ht(src["HTFT"],src["1X2"])
        after = gap(dict(HTFT=fixed,**{"1X2":src["1X2"]}))
        if after>1e-7:
            raise ValueError("HTFT projection")
        rows.append(dict(id=path.stem,source_sha=sha(path),day=item["fixture"]["date"],
                         before=gap(src),after=after,**fixed))
    return rows


def package_rows(matches):
    return [result(k[0],k[1],m,y,{"Package3":v["p"]}) for k,v in matches.items()
            for m,y in v["results"].items()]


def replay(rows):
    """Rebuilt filters only. Settle after every day's group, never before."""
    past = defaultdict(list)
    chosen = []
    for _,block in groupby(sorted(rows,key=lambda r:r["day"]),key=lambda r:r["day"]):
        batch = list(block)
        for r in batch:
            m = r["market"]
            # A one-element map suffices for the archived maximum.
            p = r["Package3"]
            pick = select(past[m],r["league"],m,"Package3",{p["pick"]:p["confidence"]})
            chosen.append(dict(r,choices={"Package3":pick}))
        for r in batch:
            past[r["market"]].append(r)
    return chosen


def bands(rows,selector,models):
    out = []
    for band in ("all","selected","high"):
        group = rows if band=="all" else [r for r in rows if
                (r["choices"][selector]["high"] if band=="high" else r["choices"][selector]["pick"]!="PAS")]
        for name in models:
            out.append(dict(selector=selector,model=name,band=band,total=len(rows),
                            coverage=len(group)/len(rows) if rows else None,**metric(group,name)))
    return out


def source(match,rc6_protocol):
    key = match["key"]
    path = V6/(digest(key)+".json")
    if not path.exists():
        return None
    r = read(path)
    if r["protocol"]!=rc6_protocol:
        return None
    if (fixture_key(r["fixture"])!=key or r["cap"]!=match["cap"] or
            r["predictions"]["Package3"]!=match["p"] or not
            datetime.fromisoformat(r["cap"])<=datetime.fromisoformat(r["captured"])<kickoff(key)):
        raise ValueError("RC6 source mismatch")
    return r,sha(path)


def save(row,now):
    key = fixture_key(row["fixture"])
    path = ARCH/(digest(key)+".json")
    kick = kickoff(key)
    if (path.exists() or row.get("example") or now.astimezone(TR).date()!=kick.date()
            or not datetime.fromisoformat(row["rc6_time"])<=now<kick):
        return False
    data = dict(row,captured=now.isoformat())
    text = json.dumps(data,ensure_ascii=False,allow_nan=False)
    with path.open("x",encoding="utf8") as stream:
        stream.write(text)
    return True


def load_archive(matches,protocol,day,rc6_protocol):
    settled,today = [],[]
    counters = dict(fixtures=0,pending=0,other=0)
    for path in sorted(ARCH.glob("*.json")):
        row = read(path)
        if row["protocol"]!=protocol:
            counters["other"]+=1
            continue
        key = fixture_key(row["fixture"])
        match = matches.get(key[:4])
        prev = source(match,rc6_protocol) if match else None
        if (path.stem!=digest(key) or not prev or row["rc6_sha"]!=prev[1] or row.get("example")
                or row["rc6_time"]!=prev[0]["captured"] or row["models"]["Package3"]!=match["p"]
                or row["models"]["RC6"]!=prev[0]["predictions"]["RC6"] or not
                datetime.fromisoformat(row["rc6_time"])<=datetime.fromisoformat(row["captured"])<kickoff(key)):
            raise ValueError("RC7 identity, source or timing mismatch")
        counters["fixtures"]+=1
        counters["pending"]+=len(LABELS)-len(match["results"])
        if key[0]==day:
            today.append(row)
        for m,y in match["results"].items():
            options = {name:sub[m] for name,sub in row["choices"].items()}
            settled.append(result(key[0],key[1],m,y,row["models"],options))
    return settled,today,counters


def execute(example=False):
    import rc7_page
    state = read(DOC/"rc6-status.json")
    day = state["date"]
    now = datetime.now(TR)
    if (not example and str(now.date())!=day or read(DOC/"production4-status.json")["date"]!=day
            or read(DOC/"fixture-publication.json")["date"]!=day):
        raise ValueError("Stale upstream reports")
    history,_,hashes = read_history(day)
    if state["inputs"]!=digest(hashes):
        raise ValueError("RC6 input digest mismatch")
    protocol = digest([state["protocol"],{k:sha(Path(k)) for k in FILES}])
    matches = production(day)
    prod = package_rows(matches)
    baseline = histories(prod,day)
    rows,today,counts = load_archive(matches,protocol,day,state["protocol"])
    live = histories(rows,day)
    policy = strategy(live,day)
    keys = ([k for k in matches if k[0]==day] if example else list(upcoming(day,now)))
    if example:
        today = []
    form,info = fit(history,hashes,keys)
    added,missing = 0,0
    if not example:
        ARCH.mkdir(exist_ok=True)
    for k in keys:
        match = matches[k]
        prev = source(match,state["protocol"])
        if not prev:
            missing+=1
            continue
        ref,h = prev
        models = dict(Package3=match["p"],RC6=ref["predictions"]["RC6"],Form7=form[k]["q"])
        data = decide(models,k[1],baseline,live,policy)
        row = dict(fixture=match["fixture"],protocol=protocol,inputs=state["inputs"],example=example,
                   rc6_time=ref["captured"],rc6_sha=h,draw=form[k]["draw"],signal=form[k]["signal"],
                   history_digest=digest([baseline,live]),**data)
        if example:
            today.append(row)
        else:
            added+=int(save(row,datetime.now(TR)))
    if not example:
        rows,today,counts = load_archive(matches,protocol,day,state["protocol"])
    audit = legacy()
    checks = comparison(rows,policy)
    week = weekly(rows,day)
    old = replay([r for r in prod if r["day"]<day])
    today.sort(key=lambda x:x["fixture"]["time"])
    data = dict(day=day,example=example,active="Package3",promotion=False,protocol=protocol,
                rc6_protocol=state["protocol"],inputs=state["inputs"],form=info,counts=counts,missing=missing,
                settled=len(rows),today=today,comparison=checks,weekly=week,policy=policy,
                replay=bands(old,"Package3",["Package3"]),
                performance=bands(rows,"Package3",ALL)+bands(rows,"RC7",ALL),
                legacy=dict(total=len(audit),before=sum(r["before"]>1e-7 for r in audit),
                            after=sum(r["after"]>1e-7 for r in audit)))
    page = rc7_page.render(data)
    if not example:
        index = (DOC/"index.html").read_text(encoding="utf8")
        marker = '<a href="rc6.html">'
        if 'href="rc7.html"' not in index:
            if marker not in index:
                raise ValueError("RC6 link missing")
            index = index.replace(marker,'<a href="rc7.html">RC7 seçim ve izleme</a> · '+marker,1)
    picks = []
    for row in today:
        key = fixture_key(row["fixture"])
        for method,choices in row["choices"].items():
            for m,t in choices.items():
                picks.append(dict(date=key[0],league=key[1],home=key[2],away=key[3],time=key[4],
                                  method=method,market=m,**t))
    csvout("rc7-picks.csv",picks,"date league home away time method market pick high confidence cut calibrated bin_n reason source conflict")
    csvout("rc7-weekly.csv",week,"start complete model n hits accuracy lo hi loss selected selected_accuracy")
    csvout("rc7-models.csv",checks,"market model n hits accuracy lo hi loss weeks delta delta_lo delta_hi p recommend")
    csvout("rc7-policy.csv",[dict(market=m,**r) for m,r in policy.items()],
           "market leader different support disputes recent prior accuracy_delta loss_delta status")
    csvout("rc7-legacy.csv",audit,"id source_sha day before after "+" ".join(LABELS["HTFT"]))
    dump(DOC/"rc7-status.json",data)
    atomic(DOC/"rc7.html",page)
    if not example:
        atomic(DOC/"index.html",index)
        for m,v in policy.items():
            if v["status"]=="pause":
                print("::warning::RC7 PAS",m)
        for r in checks:
            if r["recommend"]:
                print("::notice::RC7 model review",r["market"],r["model"])
        if missing:
            print("::warning::RC7 missing compatible RC6 source",missing)
    print("RC7 example",example,"added",added,counts,"live",len(rows),"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
