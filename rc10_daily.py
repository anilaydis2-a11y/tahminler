"""Prospective RC10, with immutable sources and no production writes."""
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
import rc8_daily as v8
import rc9_daily as v9
from rc4_daily import LABELS,validate
from rc5_daily import read,sha,DOC,dump,csvout,atomic,upcoming,fixture_key
from rc5_data import TR,read_history
from rc6_daily import production,digest,kickoff
from rc6_engine import shots
from rc10_model import run
from rc10_metrics import history,live,choices,eligibility,policy

ARCH=Path("rc10_shadow")
SNAP=Path("rc10_inputs")
FILES=("rc10_daily.py","rc10_metrics.py","rc10_model.py")


def once(path,data):
    if path.exists():
        if path.read_bytes()!=data:
            raise ValueError("Existing RC10 file changed "+path.name)
    else:
        with path.open("xb") as f:
            f.write(data)


def snapshot(day,rows,hashes,protocol):
    # Only the six outcomes and four shot counts used for training are retained.
    SNAP.mkdir(exist_ok=True)
    box=shots(hashes)
    groups={}
    for r in rows:
        if r[0]>=day:
            raise ValueError("Snapshot contains future outcomes")
        groups.setdefault(r[4],[]).append([*r,box.get(r[:4])])
    bodies={}
    for k,v in groups.items():
        raw=json.dumps(v,ensure_ascii=False,separators=(",",":")).encode()
        token=hashlib.sha256(raw).hexdigest()
        path=SNAP/(token+".json.gz")
        if not path.exists():
            once(path,gzip.compress(raw,mtime=0))
        if gzip.decompress(path.read_bytes())!=raw:
            raise ValueError("Training snapshot mismatch")
        bodies[k]=token
    if any(sha(Path("data")/n)!=h for n,h in hashes.items()):
        raise ValueError("Upstream inputs changed during training")
    info=dict(before=day,files=hashes,protocol=protocol,objects=bodies,rows=len(rows))
    key=digest(info)
    once(SNAP/(key+".json"),json.dumps(info,sort_keys=True).encode())
    return key


def verify_snapshot(key,day,identity,protocol,cache):
    if not isinstance(key,str) or len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("Invalid snapshot id")
    info=read(SNAP/(key+".json"))
    if (digest(info)!=key or info["before"]!=day or info["protocol"]!=protocol or
            digest(info["files"])!=identity):
        raise ValueError("Snapshot identity mismatch")
    for obj in info["objects"].values():
        if obj not in cache:
            if hashlib.sha256(gzip.decompress((SNAP/(obj+".json.gz")).read_bytes())).hexdigest()!=obj:
                raise ValueError("Snapshot body mismatch")
            cache.add(obj)


def consistent(q):
    for m in LABELS:
        validate(m,q[m])
    gap=max(abs(sum(q["HTFT"][h+"/"+s] for h in "1X2")-q["1X2"][s]) for s in "1X2")
    if gap>1e-8:
        raise ValueError("HTFT and FT differ")
    return gap


def capture(row,now):
    key=fixture_key(row["fixture"])
    path=ARCH/(digest(key)+".json")
    if (path.exists() or row.get("example") or str(now.astimezone(TR).date())!=key[0] or
        not datetime.fromisoformat(row["rc9_time"])<=now<kickoff(key)):
        return False
    consistent(row["q"])
    payload=dict(row,captured=now.isoformat())
    once(path,json.dumps(dict(payload,checksum=digest(payload)),allow_nan=False,ensure_ascii=False).encode())
    return True


def checked(path,protocol,key):
    record=read(path)
    if (record.get("example") or v8.digest_without_checksum(record)!=record["checksum"] or
            fixture_key(record["fixture"])!=key or record["protocol"]!=protocol):
        raise ValueError("Invalid upstream archive")
    return record


def archive(matches,day,protocol,prev,older,ref,rules):
    events,today,cache=[],[],set()
    counts=dict(fixtures=0,pending=0,other=0,gap=0.)
    for path in sorted(ARCH.glob("*.json")):
        r=read(path)
        if r["checksum"]!=v8.digest_without_checksum(r):
            raise ValueError("RC10 checksum mismatch")
        if r["protocol"]!=protocol:
            counts["other"]+=1
            continue
        key=fixture_key(r["fixture"])
        match=matches.get(key[:4])
        if r.get("example") or path.stem!=digest(key) or not match or match["key"]!=key:
            raise ValueError("RC10 fixture mismatch")
        src=v9.ARCH/path.name
        parent=checked(src,prev,key)
        old=v8.ARCH/path.name
        base=checked(old,older,key)
        clock=list(map(datetime.fromisoformat,[match["cap"],base["captured"],parent["captured"],r["captured"]]))
        if (sha(src)!=r["rc9_sha"] or sha(old)!=parent["rc8_sha"] or base["models"]["Package3"]!=match["p"]
            or r["rc9_time"]!=parent["captured"] or parent["rc8_time"]!=base["captured"]
            or r["inputs"]!=parent["inputs"] or clock!=sorted(clock) or clock[-1]>=kickoff(key)
            or str(clock[-1].astimezone(TR).date())!=key[0] or r["choices"]!=choices(r["q"],key[1],ref,rules)):
            raise ValueError("RC10 capture mismatch")
        verify_snapshot(r["snapshot"],key[0],r["inputs"],protocol,cache)
        counts["fixtures"]+=1
        counts["gap"]=max(counts["gap"],consistent(r["q"]))
        counts["pending"]+=len(LABELS)-len(match["results"])
        if key[0]==day:
            today.append(r)
        for m,y in match["results"].items():
            models=dict(Package3=match["p"][m],RC8=base["final"][m],RC9=parent["q"][m],RC10=r["q"][m])
            for dist in models.values():
                validate(m,dist)
            events.append(dict(day=key[0],league=key[1],market=m,y=y,models=models,x=r["x"],watch=r["watch"]))
    return events,sorted(today,key=lambda x:x["fixture"]["time"]),counts


def export(data):
    from rc10_page import render
    html=render(data)
    index=(DOC/"index.html").read_text(encoding="utf8")
    marker='<a href="rc9.html">'
    if 'href="rc10.html"' not in index:
        if marker not in index:
            raise ValueError("Missing RC9 index")
        index=index.replace(marker,'<a href="rc10.html">RC10 model karşılaştırması</a> · '+marker,1)
    def both(k):
        return [dict(r,scope=s) for s in ("season","live") for r in data[s][k]]
    csvout("rc10-paired.csv",both("paired"),"scope market model n hits loss")
    csvout("rc10-weekly.csv",data["live"]["weekly"],"week market model n hits loss")
    csvout("rc10-directions.csv",both("scores"),"scope market mode total n coverage hits accuracy constant fixed_hits local_hits net net_local macro_recall distinct dominant share entropy warning logloss base_loss")
    csvout("rc10-classes.csv",both("classes"),"scope market mode label observed expected picks hits precision recall brier mean_p")
    csvout("rc10-audit.csv",both("audit"),"scope market against n weeks gain lo hi verified")
    picks=[]
    for row in data["today"]:
        f=row["fixture"]
        for m,v in row["choices"].items():
            picks.append(dict(time=f["time"],home=f["home"],away=f["away"],market=m,
                x=row["x"] if m=="1X2" else None,watch=row["watch"] if m=="1X2" else None,**v))
    csvout("rc10-picks.csv",picks,"time home away market pick probability relative relative_p base signal selection confidence constant local x watch")
    dump(DOC/"rc10-status.json",data)
    atomic(DOC/"rc10.html",html)
    atomic(DOC/"index.html",index)


def execute():
    prev,older=[read(DOC/f"rc{i}-status.json") for i in (9,8)]
    now=datetime.now(TR)
    day=str(now.date())
    if (any(x["day"]!=day or x["active"]!="Package3" or x["promotion"] for x in (prev,older)) or
        any(read(DOC/f)["date"]!=day for f in ("fixture-publication.json","production4-status.json"))):
        raise ValueError("Stale upstream report")
    rows,_,hashes=read_history(day)
    if digest(hashes)!=prev["inputs"] or prev["inputs"]!=older["inputs"]:
        raise ValueError("Training sources changed")
    matches=production(day)
    pending=upcoming(day,now)
    v9.assert_unsettled(matches,pending)
    parents={fixture_key(r["fixture"])[:4]:r for r in prev["today"] if fixture_key(r["fixture"])[:4] in pending}
    sets,future,model,extra,_=run(rows,hashes,list(parents))
    ref,rules=policy(sets)
    protocol=digest([prev["protocol"],{f:sha(Path(f)) for f in FILES},rules,model["thresholds"]["enabled"],
                     [v["accept"] for v in model["guards"].values()]])
    snap=snapshot(day,rows,hashes,protocol)
    ARCH.mkdir(exist_ok=True)
    added=0
    for k,parent in parents.items():
        key=fixture_key(parent["fixture"])
        src=v9.ARCH/(digest(key)+".json")
        if (checked(src,prev["protocol"],key)!=parent or key!=matches[k]["key"] or
                parent["inputs"]!=prev["inputs"]):
            raise ValueError("RC9 reference mismatch")
        info=future[k]
        rule=model["thresholds"]
        cut=rule["league"].get(k[1],rule["base"])
        watch=bool(cut is not None and info["q"]["1X2"]["X"]>=cut and info["aux"]>=rule["floor"])
        record=dict(fixture=parent["fixture"],rc9_time=parent["captured"],rc9_sha=sha(src),watch=watch,
                    inputs=prev["inputs"],protocol=protocol,snapshot=snap,**info,
                    choices=choices(info["q"],k[1],ref,rules))
        added+=int(capture(record,datetime.now(TR)))
    events,today,counts=archive(matches,day,protocol,prev["protocol"],older["protocol"],ref,rules)
    season=history(sets,extra,ref,rules)
    current=live(events,ref,rules)
    missing=len(pending)-len(parents)
    gate=eligibility(current["audit"],missing+counts["pending"],counts["gap"]>1e-8,model["guards"])
    data=dict(day=day,active="Package3",promotion=False,protocol=protocol,snapshot=snap,inputs=prev["inputs"],
        counts=counts,today=today,settled=len(events),missing=missing,season=season,live=current,
        model=model,rules=rules,gate=gate)
    export(data)
    if missing:
        print("::warning::RC10 missing parent",missing)
    print("RC10 added",added,counts,"settled",len(events),"review",gate["review"],"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
