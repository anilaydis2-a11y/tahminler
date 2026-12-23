"""RC12 remains a separate pre-kickoff experiment."""
import json
from pathlib import Path
from datetime import datetime,date
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS
from rc5_daily import read,sha,DOC,dump,atomic,csvout,encode,upcoming,fixture_key
from rc5_data import TR,read_history
from rc6_daily import production,digest,kickoff
from rc6_engine import shots
import rc11_daily as prev
from rc12_model import BASE,reference,fit_predictions,route
from rc12_metrics import thresholds,signal,decision,rollback,recent,evaluate
import rc12_sources as sources

ARCH=Path("rc12_shadow")
FILES=("rc12_model.py","rc12_metrics.py","rc12_sources.py","rc12_daily.py")


def capture(row,now):
    key=fixture_key(row["fixture"])
    path=ARCH/(digest(key)+".json")
    if (row.get("example") or path.exists() or not datetime.fromisoformat(row["parent_time"])<=now<kickoff(key)
        or str(now.astimezone(TR).date())!=key[0]):
        return False
    prev.integrity(row["q"])
    payload=dict(row,captured=now.isoformat())
    prev.ten.once(path,json.dumps(dict(payload,checksum=digest(payload)),ensure_ascii=False,allow_nan=False).encode())
    return True


def read_parent(key,states):
    path=prev.ARCH/(digest(key)+".json")
    return path,prev.ten.checked(path,states[11]["protocol"],key)


def archive(matches,day,states,protocol):
    events,today=[],[]
    counts=dict(fixtures=0,pending=0,other=0)
    for path in sorted(ARCH.glob("*.json")):
        r=read(path)
        if r["checksum"]!=prev.ten.v8.digest_without_checksum(r):
            raise ValueError("RC12 checksum mismatch")
        if r["protocol"]!=protocol:
            counts["other"]+=1
            continue
        key=fixture_key(r["fixture"])
        parent,eleven=read_parent(key,states)
        match=matches.get(key[:4])
        cap=datetime.fromisoformat(r["captured"])
        if (not match or key!=match["key"] or r.get("example") or path.stem!=digest(key)
            or sha(parent)!=r["parent_sha"] or eleven["captured"]!=r["parent_time"]
            or eleven["snapshot"]!=r["snapshot"] or eleven["inputs"]!=r["inputs"]
            or not datetime.fromisoformat(eleven["captured"])<=cap<kickoff(key)
            or key[0]!=str(cap.astimezone(TR).date())):
            raise ValueError("RC12 capture identity mismatch")
        ten=prev.ten.checked(prev.ten.ARCH/path.name,states[10]["protocol"],key)
        nine=prev.ten.checked(prev.nine.ARCH/path.name,states[9]["protocol"],key)
        prev.integrity(r["q"])
        counts["fixtures"]+=1
        counts["pending"]+=len(LABELS)-len(match["results"])
        if key[0]==day:
            today.append(r)
        for m,y in match["results"].items():
            models={name:max(LABELS[m],key=obj["q"][m].get) for name,obj in
                    (("RC9",nine),("RC10",ten),("RC11",eleven),("RC12",r))}
            events.append(dict(day=key[0],market=m,actual=y,models=models,trial=r["trial"][m],
                               base=models[BASE],pick=r["choices"][m]["pick"]))
    return events,sorted(today,key=lambda r:r["fixture"]["time"]),counts


def daily_list(today,now):
    ranked=[]
    for row in today:
        f=row["fixture"]
        if kickoff(fixture_key(f))<=now:
            continue
        for m,r in row["choices"].items():
            if r["pick"]!="PAS":
                ranked.append(dict(time=f["time"],league=f["league_code"],home=f["home"],away=f["away"],
                            market=m,model=row["models"][m],**r))
    return sorted(ranked,key=lambda r:(-r["rank"],-r["prob"],r["time"],r["home"],r["market"]))


HEADERS={"scores":"market model n logloss brier accuracy auc hits",
    "delta":"market against n changed won lost net",
    "equal":"market model mode n hits accuracy",
    "curve":"market model n hits coverage accuracy",
    "classes":"market label n hits selected actual precision lower",
    "audit":"market against weeks gain lo hi verified","leaders":"market loss models"}


def export(data):
    from rc12_page import render
    html=render(data)
    index=(DOC/"index.html").read_text(encoding="utf8")
    if 'href="rc12.html"' not in index:
        mark='<a href="rc11.html">'
        if mark not in index:
            raise ValueError("Missing RC11 link")
        index=index.replace(mark,'<a href="rc12.html">RC12 günlük seçimler</a> · '+mark,1)
    for k,columns in HEADERS.items():
        csvout("rc12-"+k+".csv",data["test"][k],columns)
    csvout("rc12-recent.csv",data["recent"],"days market model n hits accuracy")
    csvout("rc12-picks.csv",data["ranked"],"time league home away market model pick top prob confidence rank reason")
    checks=[]
    for m,item in data["routes"].items():
        for name,info in item["checks"].items():
            for i,r in enumerate(info["blocks"]):
                checks.append(dict(market=m,candidate=name,block=i+1,accepted=info["ok"],**r))
    csvout("rc12-checks.csv",checks,"market candidate block n net loss brier accepted")
    dump(DOC/"rc12-status.json",data)
    atomic(DOC/"rc12.html",html)
    atomic(DOC/"index.html",index)


def execute():
    now=datetime.now(TR)
    day=str(now.date())
    states={i:read(DOC/f"rc{i}-status.json") for i in (8,9,10,11)}
    if (any(r["day"]!=day or r["promotion"] or r["active"]!="Package3" for r in states.values())
        or any(read(DOC/k)["date"]!=day for k in ("fixture-publication.json","production4-status.json"))):
        raise ValueError("Stale upstream report")
    history,rejected,hashes=read_history(day)
    if any(r["inputs"]!=digest(hashes) for r in states.values()):
        raise ValueError("Input mismatch")
    ten=states[10]
    prev.ten.verify_snapshot(ten["snapshot"],day,ten["inputs"],ten["protocol"],set())
    matches=production(day)
    pending=upcoming(day,now)
    prev.nine.assert_unsettled(matches,pending)
    eleven=states[11]
    _,verified,_=prev.archive(matches,day,eleven["protocol"],states,eleven["rules"])
    if verified!=eleven["today"]:
        raise ValueError("Parent archive mismatch")
    parents={fixture_key(r["fixture"])[:4]:r for r in verified if fixture_key(r["fixture"])[:4] in pending}
    rows,refs=reference(history,hashes,list(parents))
    box=shots(hashes)
    evalrows,days,lg,y,windows,xd,xh,w,x=fit_predictions(rows,refs,box)
    learn,a,b,test,future=windows
    base,decisions,adjust=route(refs,y,(a,b))
    ref=states[9]["reference"]
    rules={m:thresholds(base[m],y[m],learn,a,b,ref[m]) for m in LABELS}
    draw=signal(xd,y["1X2"]==1,learn,a,b,test)
    half=signal(xh,y["HTFT"]//3==1,learn,a,b,test)
    protocol=digest([eleven["protocol"],{f:sha(Path(f)) for f in FILES},rules,
                    {k:r["model"] for k,r in decisions.items()},draw["cut"],half["cut"],w])
    ARCH.mkdir(exist_ok=True)
    previous,_,_=archive(matches,day,states,protocol)
    monitor=rollback(previous,day)
    blocked={k for k,r in monitor.items() if r["blocked"]}
    q,routes,mask=route(refs,y,(a,b),blocked)
    sources_info=read(DOC/"rc1-status.json")
    prices,stamp=sources.price_table()
    lineups=sources.load_optional(Path("rc12_lineups.json"))
    health=sources.history_audit(hashes,day)
    health.update(rejected=rejected,shot_rows=sum(r[:4] in box for r in history),
        history=len(history),csv_count=len(hashes),downloads=sources_info.get("downloads",{}),
        updated=sources_info.get("utc"),price_rows=sum(v is not None for v in prices.values()),
        absence_rows=len(sources.load_optional(Path("player_absences.json"))),lineup_rows=len(lineups))
    if any(sha(Path("data")/k)!=v for k,v in hashes.items()):
        raise ValueError("Data changed during fitting")
    added=0
    for i in np.flatnonzero(future):
        k=evalrows[i][:4]
        f=parents[k]["fixture"]
        key=fixture_key(f)
        src,parent=read_parent(key,states)
        if parent!=parents[k] or matches[k]["key"]!=key:
            raise ValueError("Bad parent")
        seen=datetime.now(TR)
        if seen>=kickoff(key):
            continue
        prob=encode(q,i)
        for tag in (9,10,11):
            old=prev.ten.checked(Path(f"rc{tag}_shadow")/src.name,states[tag]["protocol"],key)
            for m,labels in LABELS.items():
                if not np.allclose(refs["RC"+str(tag)][m][i],[old["q"][m][v] for v in labels],atol=1e-5,rtol=0):
                    raise ValueError("Archived prediction differs from reconstruction")
        models={m:BASE if m in mask and mask[m][i] else routes[m]["model"] for m in LABELS}
        choices=decision(prob,rules,models,blocked)
        context=sources.context(f,prob,seen,prices,stamp,sources_info,lineups)
        row=dict(fixture=f,inputs=parent["inputs"],snapshot=parent["snapshot"],parent_sha=sha(src),
                 parent_time=parent["captured"],protocol=protocol,q=prob,models=models,choices=choices,
                 trial={m:LABELS[m][int(base[m][i].argmax())] for m in LABELS},context=context,
                 draw=bool(draw["enabled"] and xd[i]>=draw["cut"]),half=bool(half["enabled"] and xh[i]>=half["cut"]),
                 draw_p=float(xd[i]),half_p=float(xh[i]),form=x[i].tolist())
        added+=int(capture(row,datetime.now(TR)))
    events,today,counts=archive(matches,day,states,protocol)
    current=datetime.now(TR)
    if str(current.date())!=day:
        raise ValueError("Day changed during RC12")
    active=daily_list(today,current)
    result=evaluate(refs,base,y,days,test,rules)
    blocks=[dict(n=int(k.sum()),start=str(min(days[k])),end=str(max(days[k]))) for k in windows[:4]]
    data=dict(day=day,generated=current.isoformat(),active="Package3",promotion=False,protocol=protocol,
        inputs=eleven["inputs"],snapshot=ten["snapshot"],health=health,counts=counts,settled=len(events),
        missing=sum(not (ARCH/(digest(matches[k]["key"])+".json")).exists() for k in pending),
        today=today,ranked=active,recent=recent(events,day),monitor=monitor,routes=routes,
        rules=rules,blocks=blocks,test=result,draw=draw,half=half,conditional_weight=w,
        adjusted={m:int(v[test].sum()) for m,v in adjust.items()})
    export(data)
    if data["missing"]:
        print("::warning::RC12 missing archive",data["missing"])
    print("RC12 added",added,counts,"settled",len(events),"ranked",len(active),"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
