"""RC9 shadow archive, historical diagnostics and common-fixture live comparisons."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import json
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS,validate
from rc5_data import TR,read_history
from rc5_daily import read,dump,atomic,DOC,csvout,fixture_key,upcoming,sha
from rc6_daily import production,digest,kickoff
from rc9_model import probabilities
from rc9_directions import references,direction_rules,choose,analyze,evaluate
import rc8_daily as v8

ARCH=Path("rc9_shadow")
FILES=("rc9_model.py","rc9_directions.py","rc9_daily.py")


def capture(row,now):
    key=fixture_key(row["fixture"])
    path=ARCH/(digest(key)+".json")
    if (path.exists() or row.get("example") or now.astimezone(TR).date()!=kickoff(key).date() or
        not datetime.fromisoformat(row["rc8_time"])<=now<kickoff(key)):
        return False
    payload=dict(row,captured=now.isoformat())
    text=json.dumps(dict(payload,checksum=digest(payload)),allow_nan=False,ensure_ascii=False)
    with path.open("x",encoding="utf8") as stream:
        stream.write(text)
    return True


def archive(matches,day,protocol,prev_protocol,ref,rules):
    events,today=[],[]
    counts=dict(fixtures=0,pending=0,other=0)
    for p in sorted(ARCH.glob("*.json")):
        r=read(p)
        if v8.digest_without_checksum(r)!=r["checksum"]:
            raise ValueError("RC9 archive changed")
        if r["protocol"]!=protocol:
            counts["other"]+=1
            continue
        key=fixture_key(r["fixture"])
        src=v8.ARCH/p.name
        old=read(src)
        match=matches.get(key[:4])
        if (r.get("example") or p.stem!=digest(key) or not match or match["key"]!=key or
                old["protocol"]!=prev_protocol or old["checksum"]!=v8.digest_without_checksum(old) or
                old["models"]["Package3"]!=match["p"] or fixture_key(old["fixture"])!=key or
                sha(src)!=r["rc8_sha"] or old["captured"]!=r["rc8_time"] or
                not datetime.fromisoformat(match["cap"])<=datetime.fromisoformat(old["captured"])
                <=datetime.fromisoformat(r["captured"])<kickoff(key)):
            raise ValueError("RC9 identity, source or timing mismatch")
        if r["choices"]!=choose(r["q"],key[1],ref,rules):
            raise ValueError("RC9 choices changed")
        counts["fixtures"]+=1
        counts["pending"]+=len(LABELS)-len(match["results"])
        if key[0]==day:
            today.append(r)
        for m,y in match["results"].items():
            models=dict(Package3=match["p"][m],RC8=old["final"][m],RC9=r["q"][m])
            for v in models.values():
                validate(m,v)
            events.append(dict(league=key[1],market=m,y=y,models=models,signal=r["x"]))
    today.sort(key=lambda r:r["fixture"]["time"])
    return events,today,counts


def tables(batch,ref,rules):
    summary,detail,paired=[],[],[]
    for m,labels in LABELS.items():
        part=[r for r in batch if r["market"]==m]
        if not part:
            continue
        def probs(name):
            return np.array([[r["models"][name][k] for k in labels] for r in part])
        leagues=[r["league"] for r in part]
        y=np.array([labels.index(r["y"]) for r in part])
        a,b=evaluate("live",m,leagues,y,probs("RC9"),ref,rules)
        summary.extend(a)
        detail.extend(b)
        for name in ("Package3","RC8","RC9"):
            scores=probs(name)
            hits=scores.argmax(1)==y
            paired.append(dict(market=m,model=name,n=len(hits),hits=int(hits.sum()),
                               accuracy=float(hits.mean()),
                               loss=float(-np.log(np.maximum(1e-12,scores[np.arange(len(y)),y])).mean())))
    return summary,detail,paired


def production_audit(matches,ref,rules):
    out=[]
    for m,labels in LABELS.items():
        group=[(k[1],v["results"][m],v["p"][m]) for k,v in matches.items() if m in v["results"]]
        if not group:
            continue
        y=np.array([labels.index(x[1]) for x in group])
        p=np.array([[x[2][k] for k in labels] for x in group])
        a,_=evaluate("Package3",m,[x[0] for x in group],y,p,ref,rules)
        out.append(a[0])
    return out


def assert_unsettled(matches,pending):
    for key in pending:
        if key not in matches or matches[key]["results"]:
            raise ValueError("Upcoming fixture missing or already scored")


def execute():
    import rc9_page
    state=read(DOC/"rc8-status.json")
    now=datetime.now(TR)
    day=state["day"]
    if (str(now.date())!=day or state["active"]!="Package3" or state["promotion"] or
        any(read(DOC/f)["date"]!=day for f in ("fixture-publication.json","production4-status.json"))):
        raise ValueError("Stale upstream report")
    history,_,hashes=read_history(day)
    if state["inputs"]!=digest(hashes):
        raise ValueError("RC8 inputs changed")
    matches=production(day)
    pending=upcoming(day,now)
    assert_unsettled(matches,pending)
    parents={fixture_key(r["fixture"])[:4]:r for r in state["today"] if fixture_key(r["fixture"])[:4] in pending}
    sets,future,model=probabilities(history,hashes,list(parents))
    ref=references(sets["train"])
    rules=direction_rules(sets,ref)
    # Inputs and decisions are stored at first capture. Round numeric rule fingerprints
    # to avoid splitting the series over harmless BLAS roundoff across runners.
    protocol=digest([state["protocol"],{p:sha(Path(p)) for p in FILES},
                     {m:{k:[r["cut"],r["enabled"],r["approved"]] for k,r in v.items()} for m,v in rules.items()},
                     round(model["cut"],7) if model["cut"] is not None else None,model["enabled"]])
    ARCH.mkdir(exist_ok=True)
    added=0
    for k,parent in parents.items():
        key=fixture_key(parent["fixture"])
        source=v8.ARCH/(digest(key)+".json")
        if (parent!=read(source) or parent["checksum"]!=v8.digest_without_checksum(parent) or
                parent["protocol"]!=state["protocol"] or parent["models"]["Package3"]!=matches[k]["p"] or
                key!=matches[k]["key"] or parent.get("example")):
            raise ValueError("RC8 reference mismatch")
        q=future[k]
        row=dict(fixture=parent["fixture"],protocol=protocol,inputs=state["inputs"],rc8_time=parent["captured"],
                 rc8_sha=sha(source),q=q,choices=choose(q,k[1],ref,rules),
                 x=bool(model["enabled"] and q["1X2"]["X"]>=model["cut"]))
        added+=int(capture(row,datetime.now(TR)))
    events,today,counts=archive(matches,day,protocol,state["protocol"],ref,rules)
    scores,classes=analyze("season",sets["test"],ref,rules)
    more,items,paired=tables(events,ref,rules)
    observed=production_audit(matches,ref,rules)
    picks=[]
    for row in today:
        f=row["fixture"]
        for m,v in row["choices"].items():
            picks.append(dict(home=f["home"],away=f["away"],time=f["time"],market=m,
                              x=row["x"] if m=="1X2" else None,**v))
    x=[r for r in events if r["market"]=="1X2"]
    live_draw=dict(n=len(x),signals=sum(r["signal"] for r in x),observed=sum(r["y"]=="X" for r in x),
                   hits=sum(r["y"]=="X" and r["signal"] for r in x))
    data=dict(day=day,active="Package3",promotion=False,protocol=protocol,inputs=state["inputs"],
              counts=counts,today=today,settled=len(events),missing=len(pending)-len(parents),live_draw=live_draw,
              scores=scores+more+observed,classes=classes+items,paired=paired,model=model,rules=rules,reference=ref)
    page=rc9_page.render(data)
    marker='<a href="rc8.html">'
    index=(DOC/"index.html").read_text(encoding="utf8")
    if 'href="rc9.html"' not in index:
        if marker not in index:
            raise ValueError("Missing RC8 link")
        index=index.replace(marker,'<a href="rc9.html">RC9 yön, beraberlik ve İY/MS</a> · '+marker,1)
    csvout("rc9-directions.csv",data["scores"],"scope market mode total n coverage hits accuracy constant fixed_hits local_hits net net_local macro_recall distinct dominant share entropy warning logloss base_loss")
    csvout("rc9-classes.csv",data["classes"],"scope market mode label observed expected picks hits precision recall brier mean_p")
    csvout("rc9-picks.csv",picks,"time home away market pick probability relative relative_p base signal selection constant local x")
    csvout("rc9-paired.csv",paired,"market model n hits accuracy loss")
    csvout("rc9-rules.csv",[dict(market=m,label=k,**v) for m,t in rules.items() for k,v in t.items()],
           "market label cut enabled n hits gain approved selected net market_edge")
    dump(DOC/"rc9-status.json",data)
    atomic(DOC/"rc9.html",page)
    atomic(DOC/"index.html",index)
    if data["missing"]:
        print("::warning::RC9 missing RC8 source",data["missing"])
    for r in more:
        if r["mode"]=="top" and r["warning"]:
            print("::warning::RC9 direction concentration",r["market"],r["dominant"])
    print("RC9 added",added,counts,"settled",len(events),"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
