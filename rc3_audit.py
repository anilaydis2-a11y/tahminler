"""Daily diagnostics. No changes to model parameters or prediction archives."""
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import date, datetime
from itertools import groupby
from pathlib import Path

import rc1
from alternate_results import TR
from result_coverage import atomic

D = Path("docs")


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def rows(p):
    with Path(p).open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def write(p, data, fields):
    with p.open("w",encoding="utf-8-sig",newline="") as stream:
        w = csv.DictWriter(stream,fieldnames=fields.split())
        w.writeheader()
        w.writerows(data)


def majority(c):
    return min(c,key=lambda x:(-c[x],x))


def baseline(batch):
    # Day d outcomes are added only after scoring the entire day.
    past = Counter()
    choices = Counter()
    n = hits = ref = correct = 0
    for _, part in groupby(sorted(batch,key=lambda r:r["date"]),key=lambda r:r["date"]):
        day = list(part)
        fixed = majority(past) if past else None
        for r in day:
            hit = int(r["prediction"]==r["actual"])
            correct += hit
            choices[r["prediction"]] += 1
            if fixed is not None:
                n += 1
                hits += hit
                ref += r["actual"]==fixed
        past.update(r["actual"] for r in day)
    top = majority(choices)
    return dict(n=len(batch),correct=correct,accuracy=correct/len(batch),
                top=top,share=choices[top]/len(batch),selection_counts=json.dumps(dict(choices),sort_keys=True),
                hindsight=max(past.values())/len(batch),paired=n,
                model=hits/n if n else None,reference=ref/n if n else None,
                delta=(hits-ref)/n if n else None)


def metrics():
    data = rows(D/"realized-predictions.csv")
    calibration = {(r["league"],r["market"]):r for r in rows(D/"production4-calibration.csv")}
    groups = defaultdict(list)
    games,seen = set(),set()
    version = read(D/"production4-status.json")["model"]
    for r in data:
        key = tuple(r[k] for k in ("date","league","home","away","market"))
        kickoff = datetime.fromisoformat(r["date"]+"T"+r["time"]).replace(tzinfo=TR)
        if key in seen or r["version"]!=version or datetime.fromisoformat(r["captured_at"])>=kickoff:
            raise ValueError(("Invalid forecast",key))
        seen.add(key)
        if r["status"] not in ("Doğru","Yanlış"):
            continue
        if not r["actual"] or (r["status"]=="Doğru")!=(r["prediction"]==r["actual"]):
            raise ValueError(("Invalid settlement",key))
        games.add(key[:-1])
        for league in ("Tümü",r["league"]):
            groups[league,r["market"]].append(r)
    table = []
    for (league,m),batch in sorted(groups.items()):
        stats = baseline(batch)
        cal = calibration[league,m]
        if int(cal["n"])!=len(batch) or abs(float(cal["accuracy"])-stats["accuracy"])>1e-8:
            raise ValueError("Calibration mismatch "+league+" "+m)
        table.append(dict(league=league,market=m,**stats,**{k:float(cal[k]) for k in ("brier","loss","ece")}))
    write(D/"rc3-markets.csv",table,"league market n correct accuracy top share selection_counts hindsight paired model reference delta brier loss ece")
    return dict(markets=table,version=version,games=len(games),dates=sorted({g[0] for g in games}),
                settled=sum(len(v) for k,v in groups.items() if k[0]=="Tümü"),
                correct=sum(r["status"]=="Doğru" for r in data),total=len(data))


def paired():
    p3,p4 = Path("package3_archive"),Path("package4_archive")
    idx = {}
    for name,digest in read(p4/"manifest.json").items():
        if Path(name).name!=name or rc1.sha(p4/name)!=digest:
            raise ValueError("Package4 digest")
        b = read(p4/name)
        a = read(p3/name)
        if (rc1.sha(p3/name)!=b["parent_sha"] or a["fixture"]!=b["fixture"] or
                not all(datetime.fromisoformat(x["captured"])<datetime.fromisoformat(x["kickoff"]) for x in (a,b))):
            raise ValueError("Package4 parent")
        f = a["fixture"]
        key = (f["league_code"],f["date"],f["home"],f["away"])
        if key in idx:
            raise ValueError("Duplicate pair")
        idx[key] = (a["predictions"]["integrated"],b["predictions"])
    groups = defaultdict(list)
    seen = set()
    for r in rows(D/"package3.csv"):
        key = tuple(r[k] for k in ("league","date","home","away"))
        m,y = r["market"],r["actual"]
        if key not in idx or not y:
            continue
        if (key,m) in seen:
            raise ValueError("Duplicate market")
        seen.add((key,m))
        a,b = [v[m] for v in idx[key]]
        if set(a)!=set(b) or y not in a or any(abs(sum(q.values())-1)>1e-7 or
                not all(0<=z<=1 for z in q.values()) for q in (a,b)):
            raise ValueError("Invalid probabilities")
        groups[m].append(tuple(-math.log(max(q[y],1e-15)) for q in (a,b)))
    out = []
    for m,g in sorted(groups.items()):
        a,b = [math.fsum(x)/len(g) for x in zip(*g)]
        out.append(dict(market=m,n=len(g),package3=a,package4=b,delta=a-b))
    write(D/"rc3-pairs.csv",out,"market n package3 package4 delta")
    return out


def gap(q):
    return max(abs(sum(v for label,v in q["HTFT"].items() if label.endswith("/"+t))-q["1X2"][t]) for t in "1X2")


def marginals():
    groups = defaultdict(list)
    for p in Path("prospective_archive").glob("*.json"):
        if p.name=="protocol.json":
            continue
        d = read(p)
        for name in ("champion","challenger"):
            if {"HTFT","1X2"}<=d[name].keys():
                groups[name].append(gap(d[name]))
    for p in Path("production4_archive").glob("*.json"):
        for item in read(p).values():
            q = item["prediction"]
            groups["production"].append(gap({"HTFT":q["htft"],"1X2":q["1x2"]}))
    return {k:dict(n=len(v),mismatches=sum(x>1e-7 for x in v),max_gap=max(v)) for k,v in groups.items()}


def resample(blocks,delta,reps,rng):
    import numpy as np
    totals = np.array([sum(x) for x in blocks.values()])
    sizes = np.array([len(x) for x in blocks.values()])
    draw = rng.integers(len(sizes),size=(reps,len(sizes)))
    denom = sizes[draw].sum(axis=1)
    ratios = totals[draw].sum(axis=1)/denom
    centered = (totals-delta*sizes)[draw].sum(axis=1)/denom
    return [*np.percentile(ratios,[2.5,97.5]),(1+np.count_nonzero(abs(centered)>=abs(delta)))/(1+reps)]


def bootstrap():
    import numpy as np
    rng = np.random.default_rng(389)
    groups = defaultdict(lambda:defaultdict(list))
    reps = read("prospective_archive/protocol.json")["original"]["bootstrap"]
    for r in rows(D/"prospective.csv"):
        if r["status"]=="paired":
            for lg in ("ALL",r["league"]):
                key = (lg,r["market"])
                groups[key][date.fromisoformat(r["date"]).isocalendar()[:2]].append(float(r["champion_ll"])-float(r["challenger_ll"]))
    out = []
    for r in sorted(rows(D/"prospective-summary.csv"),key=lambda x:(x["league"],x["market"])):
        if not r["p"]:
            continue
        key = (r["league"],r["market"])
        actual = resample(groups[key],float(r["delta"]),reps,rng)
        expected = [float(r[k]) for k in ("ci_low","ci_high","p")]
        out.append(dict(group=key,matched=bool(np.allclose(expected,actual,atol=1e-7,rtol=0))))
    return out


def run():
    import rc3_page
    data = dict(**metrics(),pairs=paired(),checks=rc1.audit(),promotion=False,
                gaps=marginals(),bootstrap=bootstrap(),fixtures=read(D/"rc3-fixtures.json"),
                results=read(D/"rc3-results.json"),cache=read(D/"result-consistency424.json")["cache_incomplete_rows"],
                alerts=[r for r in rows(D/"integrity-audit.csv") if r["status"]!="PASS"])
    if any(not x["matched"] for x in data["bootstrap"]):
        data["alerts"].append(dict(check="RC3 weekly bootstrap",status="WARN",detail="Numerical difference"))
    atomic(D/"rc3-status.json",data)
    rc3_page.render(data)
    print("RC3",data["settled"],data["correct"],data["gaps"],len(data["pairs"]))


if __name__=="__main__":
    run()
