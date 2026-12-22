"""Daily shadow runner for RC6. No API calls, no promotion."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS,distributions,validate
from rc5_daily import (DOC, read, dump, atomic, csvout, sha, stats, encode, fixture_key, upcoming)
from rc5_data import TRAIN,TUNE,TEST,TR,CODES,read_history,features
from rc5_engine import Engine,actual,binary
from rc6_engine import Candidate,extra,shots,fit_temps,calibrate,thresholds,decision
from rc6_metrics import record,summary,trends,drift

ARCH = Path("rc6_shadow")
MODELS = ("Package3","RC5","RC6")


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()


def kickoff(key):
    return datetime.fromisoformat(key[0]+"T"+key[4]).replace(tzinfo=TR)


def production(day):
    idx = {}
    for r in read(DOC/"live-audit.json")["details"]:
        k = tuple(r[f] for f in ("date","league","home","away","time","captured_at","market"))
        if k in idx:
            raise ValueError("Duplicate result")
        idx[k] = r
    matches = {}
    end = read(Path("package3_archive/protocol.json"))["training_end"]
    for p in sorted(Path("production4_archive").glob("*.json")):
        for item in read(p).values():
            f = item["fixture"]
            key = fixture_key(f)
            d,l,h,a,t = key
            if not end<d<=day or l not in CODES:
                continue
            if (key[:4] in matches or p.stem!=d or datetime.fromisoformat(item["captured_at"])>=kickoff(key)
                    or item["model_version"]!="v4-package3-integrated-production"):
                raise ValueError("Production metadata mismatch")
            dist = distributions(item["prediction"])
            results = {}
            for m in LABELS:
                validate(m,dist[m])
                r = idx.get((d,item["league"],h,a,t,item["captured_at"],m))
                if not r or r["status"] not in ("Doğru","Yanlış"):
                    continue
                pick = r["prediction"]
                if (r["version"]!=item["model_version"] or dist[m][pick]!=max(dist[m].values())
                        or abs(r["probability"]-dist[m][pick])>1e-8 or r["actual"] not in LABELS[m]
                        or (r["actual"]==pick)!=(r["status"]=="Doğru")):
                    raise ValueError("Outcome mismatch")
                results[m] = r["actual"]
            matches[key[:4]] = dict(key=key,fixture=f,cap=item["captured_at"],p=dist,results=results)
    return matches


def save(match,q,rule,protocol,inputs,rc5_protocol,now):
    key = match["key"]
    path = ARCH/(digest(key)+".json")
    if path.exists() or key[0]!=str(now.astimezone(TR).date()) or not datetime.fromisoformat(match["cap"])<=now<kickoff(key):
        return False
    prev = Path("rc5_shadow")/path.name
    if not prev.exists():
        return False
    ref = read(prev)
    if (ref["protocol"]!=rc5_protocol or fixture_key(ref["fixture"])!=key or ref["package3"]!=match["p"]
            or ref["production_capture"]!=match["cap"] or datetime.fromisoformat(ref["kickoff"])!=kickoff(key)
            or not datetime.fromisoformat(match["cap"])<=datetime.fromisoformat(ref["captured"])<=now):
        return False
    choices = {}
    for m in LABELS:
        validate(m,q[m])
        validate(m,ref["rc5"][m])
        choices[m] = list(decision(q[m],rule[m]))
    data = dict(fixture=match["fixture"],protocol=protocol,inputs=inputs,cap=match["cap"],
                captured=now.isoformat(),rc5_sha=sha(prev),choices=choices,
                predictions=dict(Package3=match["p"],RC5=ref["rc5"],RC6=q))
    with path.open("x",encoding="utf8") as stream:
        json.dump(data,stream,ensure_ascii=False,allow_nan=False)
    return True


def live(matches,day,protocol,rule):
    today,rows = [],[]
    counts = Counter()
    for p in sorted(ARCH.glob("*.json")):
        data = read(p)
        if data["protocol"]!=protocol:
            counts["other_protocol"]+=1
            continue
        key = fixture_key(data["fixture"])
        match = matches.get(key[:4])
        pred = data["predictions"]
        if (p.stem!=digest(key) or not match or match["key"]!=key or match["cap"]!=data["cap"]
                or match["p"]!=pred["Package3"] or sha(Path("rc5_shadow")/p.name)!=data["rc5_sha"]
                or not datetime.fromisoformat(data["cap"])<=datetime.fromisoformat(data["captured"])<kickoff(key)):
            raise ValueError("RC6 archive mismatch")
        counts["fixtures"]+=1
        for m in LABELS:
            validate(m,pred["RC6"][m])
            if list(decision(pred["RC6"][m],rule[m]))!=data["choices"][m]:
                raise ValueError("Stored selection mismatch")
            y = match["results"].get(m)
            if y:
                rows.append(record(key[0],m,y,pred,rule))
            else:
                counts["pending"]+=1
        if key[0]==day:
            today.append(data)
    return rows,sorted(today,key=lambda d:fixture_key(d["fixture"])[4]),dict(counts)


def split(seasons,days):
    tune = seasons==TUNE
    return (np.isin(seasons,TRAIN),tune&(days<"2024-12-01"),
            tune&(days>="2024-12-01")&(days<"2025-03-01"),tune&(days>="2025-03-01"),seasons==TEST)


def run():
    import rc6_page
    day = read(DOC/"production4-status.json")["date"]
    now = datetime.now(TR)
    status = read(DOC/"rc5-status.json")
    if day!=str(now.date()) or status["date"]!=day or read(DOC/"fixture-publication.json")["date"]!=day:
        raise ValueError("Stale report")
    history,rejected,hashes = read_history(day)
    if digest(hashes)!=status["input_sha"]:
        raise ValueError("RC5 inputs changed")
    matches = production(day)
    pending = upcoming(day,now)
    existing = {r[:4] for r in history}
    missing = [(*k,"replay",None) for k in matches if k not in existing]
    rows,x,disp = features(history,missing)
    box = shots(hashes)
    z = extra(rows,box)
    season,days,league = [np.array([r[i] for r in rows]) for i in (4,0,1)]
    y = np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,choose,test = split(season,days)
    if any(not mask.any() for mask in (train,tune,cal,choose,test)):
        raise ValueError("Missing season block")
    engine = Candidate().fit(x[train],z[train],y[train])
    def raw(mask):
        return engine.raw(x[mask],z[mask],disp[mask])
    params = engine.tune(raw(tune),y[tune])
    temps = fit_temps(engine.predict(raw(cal)),league[cal],y[cal])
    def predict(mask):
        return calibrate(engine.predict(raw(mask)),league[mask],temps)
    rule = thresholds(predict(choose),y[choose])
    ref = Engine().fit(x[train],y[train])
    old = season==TUNE
    ref.tune(ref.raw(x[old],disp[old]),y[old])
    if ref.params!=status["parameters"]:
        raise ValueError("RC5 replay parameters differ")
    def pair(mask):
        return ref.predict(ref.raw(x[mask],disp[mask])),predict(mask)
    source = {f:sha(Path(f)) for f in ("rc6_engine.py","rc6_daily.py","rc6_metrics.py","rc4_daily.py")}
    protocol = digest([source,status["protocol"]])
    ARCH.mkdir(exist_ok=True)
    replay,added = [],0
    mask = np.array([r[:4] in matches for r in rows])
    if mask.any():
        p5,p6 = pair(mask)
        for i,j in enumerate(np.flatnonzero(mask)):
            k = rows[j][:4]
            match = matches[k]
            preds = dict(Package3=match["p"],RC5=encode(p5,i),RC6=encode(p6,i))
            if k in pending:
                added += int(save(match,preds["RC6"],rule,protocol,digest(hashes),status["protocol"],datetime.now(TR)))
            for m,result in match["results"].items():
                replay.append(record(k[0],m,result,preds,rule))
    current,today,counts = live(matches,day,protocol,rule)
    p5 = ref.predict(ref.raw(x[test],disp[test]))
    raw_test = raw(test)
    raw_market = engine.predict(raw_test)
    p6 = calibrate(raw_market,league[test],temps)
    targets = actual(y[test])
    draw = (targets["1X2"]==1).astype(int)
    checks = {}
    for label,prob in (("RC5",p5["1X2"][:,1]),("RC6",p6["1X2"][:,1]),("Elo ve form",raw_test["draw"])):
        checks[label] = stats(binary(prob),draw)
    for label,prob in (("RC5 İY/MS",p5["HTFT"]),("RC6 İY/MS",p6["HTFT"]),
                       ("Koşullu geçiş",raw_test["transition"].reshape(-1,9))):
        checks[label] = stats(prob,targets["HTFT"])
    diagnostics = dict(checks=checks,observed=int(draw.sum()),
                       draw_first=int((p6["1X2"].argmax(1)==1).sum()),max_draw=float(p6["1X2"][:,1].max()),
                       ht_first=dict(zip(LABELS["HTFT"],np.bincount(p6["HTFT"].argmax(1),minlength=9).tolist())),
                       calibration_gain={m:stats(raw_market[m],v)["logloss"]-stats(p6[m],v)["logloss"]
                                         for m,v in targets.items()})
    bench = []
    for i,d in enumerate(days[test]):
        pred = dict(RC5=encode(p5,i),RC6=encode(p6,i))
        for m,labels in LABELS.items():
            bench.append(record(str(d),m,labels[targets[m][i]],pred,rule))
    tables,agreement,periods = [],[],[]
    for scope,batch,names in (("live",current,MODELS),("replay",replay,MODELS),("season",bench,MODELS[1:])):
        t,a = summary(batch,names)
        tables.extend(dict(scope=scope,**r) for r in t)
        agreement.extend(dict(scope=scope,**r) for r in a)
        periods.extend(dict(scope=scope,**r) for r in trends(batch))
    alert = drift(current,day)
    size = {k:int(v.sum()) for k,v in zip(("train","tune","calibrate","select","test"),(train,tune,cal,choose,test))}
    data = dict(date=day,protocol=protocol,inputs=digest(hashes),rc5_protocol=status["protocol"],source=source,
                promotion=False,model="Package3",diagnostics=diagnostics,sizes=size,excluded=rejected,params=params,temps=temps,
                thresholds=rule,counts=counts,today=today,drift=alert,results=tables,agreement=agreement,
                periods=periods,shot_rows=sum(r[:4] in box for r in history),history=len(history),
                replay_fixtures=sum(bool(v["results"]) for v in matches.values()),
                replay_events=len(replay),live_events=len(current))
    index = (DOC/"index.html").read_text(encoding="utf8")
    marker = '<a href="rc5.html">'
    if 'href="rc6.html"' not in index:
        if marker not in index:
            raise ValueError("RC5 link missing")
        index = index.replace(marker,'<a href="rc6.html">RC6 seçim ve performans</a> · '+marker,1)
    page = rc6_page.render(data)
    csvout("rc6-results.csv",tables,"scope market model band n total coverage accuracy hits logloss brier")
    csvout("rc6-agreement.csv",agreement,"scope market a b same n share accuracy_a accuracy_b")
    csvout("rc6-periods.csv",periods,"scope period start n total coverage accuracy delta coverage_delta")
    csvout("rc6-drift.csv",alert,"market recent prior loss_delta coverage_delta status flags")
    csvout("rc6-thresholds.csv",[dict(market=m,**v) for m,v in rule.items()],"market cut high n support baseline accuracy")
    dump(DOC/"rc6-status.json",data)
    atomic(DOC/"rc6.html",page)
    atomic(DOC/"index.html",index)
    print("RC6",size,"added",added,counts,"replay",len(replay),"live",len(current),"promotion=False")
    for r in alert:
        if r["status"]=="warning":
            print("::warning::RC6",r["market"],"sapma",",".join(r["flags"]))


if __name__=="__main__":
    with threadpool_limits(limits=1):
        run()
