"""RC11 pre-match archive and reporting. Does not change production selections."""
from pathlib import Path
from datetime import datetime
import json
import numpy as np
from threadpoolctl import threadpool_limits
import rc10_daily as ten
import rc9_daily as nine
from rc4_daily import LABELS
from rc5_daily import read,sha,DOC,dump,atomic,csvout,encode,upcoming,fixture_key,stats
from rc5_engine import binary,validate
from rc5_data import TR,read_history
from rc6_daily import production,digest,kickoff
from rc10_model import xrate
from rc11_model import run
from rc11_metrics import train_rules,live,historical

ARCH=Path("rc11_shadow")
FILES=("rc11_model.py","rc11_metrics.py","rc11_daily.py")


def decide(q,rules):
    picks={}
    for m,labels in LABELS.items():
        key=max(labels,key=q[m].get)
        r=rules[m]
        picks[m]=key if r["enabled"] and q[m][key]>=r["cut"] else "PAS"
    return picks


def capture(row,now):
    key=fixture_key(row["fixture"])
    path=ARCH/(digest(key)+".json")
    if (row.get("example") or path.exists() or str(now.astimezone(TR).date())!=key[0] or
        not datetime.fromisoformat(row["parent_time"])<=now<kickoff(key)):
        return False
    integrity(row["q"])
    rec=dict(row,captured=now.isoformat())
    ten.once(path,json.dumps(dict(rec,checksum=digest(rec)),ensure_ascii=False,allow_nan=False).encode())
    return True


def integrity(q):
    ten.consistent(q)
    validate({m:np.array([[q[m][k] for k in labels]]) for m,labels in LABELS.items()})


def archive(matches,day,protocol,states,rules):
    events,today=[],[]
    counts=dict(fixtures=0,other=0,pending=0)
    # Revalidate the entire parent chain, including the RC10 training snapshot.
    ten.archive(matches,day,states[10]["protocol"],states[9]["protocol"],states[8]["protocol"],
                states[9]["reference"],states[10]["rules"])
    for path in sorted(ARCH.glob("*.json")):
        r=read(path)
        if r["checksum"]!=ten.v8.digest_without_checksum(r):
            raise ValueError("RC11 checksum mismatch")
        if r["protocol"]!=protocol:
            counts["other"]+=1
            continue
        key=fixture_key(r["fixture"])
        if r.get("example") or digest(key)!=path.stem or key[:4] not in matches:
            raise ValueError("RC11 key mismatch")
        source=ten.ARCH/path.name
        a=ten.checked(source,states[10]["protocol"],key)
        b=ten.checked(nine.ARCH/path.name,states[9]["protocol"],key)
        if (sha(source)!=r["parent_sha"] or r["parent_time"]!=a["captured"] or
            r["snapshot"]!=a["snapshot"] or r["inputs"]!=a["inputs"] or
            not datetime.fromisoformat(a["captured"])<=datetime.fromisoformat(r["captured"])<kickoff(key)
            or r["picks"]!=decide(r["q"],rules)):
            raise ValueError("RC11 source, choice or time mismatch")
        integrity(r["q"])
        counts["fixtures"]+=1
        match=matches[key[:4]]
        counts["pending"]+=len(LABELS)-len(match["results"])
        if key[0]==day:
            today.append(r)
        for m,y in match["results"].items():
            events.append(dict(day=key[0],league=key[1],market=m,actual=y,draw=r["draw"],
                models=dict(RC9=b["q"][m],RC10=a["q"][m],RC11=r["q"][m]),
                picks=dict(RC9=b["choices"][m]["selection"],RC10=a["choices"][m]["selection"],RC11=r["picks"][m])))
    return events,sorted(today,key=lambda r:r["fixture"]["time"]),counts


HEADERS=dict(scores="market model mode n hits accuracy coverage dominant share net",
    shared="market model mode n hits accuracy coverage",diff="market against mode n changed won lost net",
    curve="market model n hits coverage accuracy",reliability="league market n accuracy ece score limited",
    draw="model n observed signals hits precision recall f1 false",audit="market against n weeks gain lo hi verified")


def export(data):
    from rc11_page import render
    page=render(data)
    index=(DOC/"index.html").read_text(encoding="utf8")
    marker='<a href="rc10.html">'
    if 'href="rc11.html"' not in index:
        if marker not in index:
            raise ValueError("RC10 link missing")
        index=index.replace(marker,'<a href="rc11.html">RC11 ortak maç analizi</a> · '+marker,1)
    for name,keys in HEADERS.items():
        records=[dict(row,scope=k) for k in ("season","live") for row in data[k][name]]
        csvout("rc11-"+name+".csv",records,"scope "+keys)
    csvout("rc11-folds.csv",data["model"]["folds"],"season market train tune until start n logloss brier accuracy auc")
    csvout("rc11-components.csv",data["model"]["components"],"name market n logloss brier accuracy auc")
    rows=[]
    for r in data["today"]:
        f=r["fixture"]
        for m,p in r["q"].items():
            rows.append(dict(date=f["date"],time=f["time"],home=f["home"],away=f["away"],market=m,
                 top=max(p,key=p.get),probability=max(p.values()),pick=r["picks"][m],draw=r["draw"] if m=="1X2" else None))
    csvout("rc11-picks.csv",rows,"date time home away market top probability pick draw")
    dump(DOC/"rc11-status.json",data)
    atomic(DOC/"rc11.html",page)
    atomic(DOC/"index.html",index)


def execute():
    now=datetime.now(TR)
    day=str(now.date())
    states={i:read(DOC/f"rc{i}-status.json") for i in (8,9,10)}
    if (any(x["day"]!=day or x["active"]!="Package3" or x["promotion"] for x in states.values()) or
        any(read(DOC/f)["date"]!=day for f in ("production4-status.json","fixture-publication.json"))):
        raise ValueError("Stale reference")
    rows,_,hashes=read_history(day)
    if any(v["inputs"]!=digest(hashes) for v in states.values()):
        raise ValueError("Inputs changed")
    prev=states[10]
    ten.verify_snapshot(prev["snapshot"],day,prev["inputs"],prev["protocol"],set())
    matches=production(day)
    pending=upcoming(day,now)
    nine.assert_unsettled(matches,pending)
    parents={fixture_key(r["fixture"])[:4]:r for r in prev["today"] if fixture_key(r["fixture"])[:4] in pending}
    sets,q,base,days,model,keys,aux=run(rows,hashes,list(parents))
    if set(keys)!=set(parents) or len(keys)!=len(parents) or any(sha(Path("data")/n)!=h for n,h in hashes.items()):
        raise ValueError("Missing fixture or modified inputs")
    ref=states[9]["reference"]
    rules,x=train_rules(sets,q,ref,aux)
    protocol=digest([prev["protocol"],{n:sha(Path(n)) for n in FILES},rules,x,
                     {m:g["weight"] for m,g in model["guards"].items()}])
    def flags(name):
        if not x["enabled"]:
            return np.zeros(len(aux[name]),bool)
        return (aux[name]>=x["cut"])&(q[name]["1X2"][:,1]>=.25)
    ARCH.mkdir(exist_ok=True)
    added=0
    for i,k in enumerate(keys):
        a=parents[k]
        key=fixture_key(a["fixture"])
        src=ten.ARCH/(digest(key)+".json")
        if ten.checked(src,prev["protocol"],key)!=a or a["inputs"]!=prev["inputs"] or key!=matches[k]["key"]:
            raise ValueError("Parent mismatch")
        prob=encode(q["future"],i)
        row=dict(fixture=a["fixture"],protocol=protocol,inputs=a["inputs"],snapshot=a["snapshot"],
            parent_time=a["captured"],parent_sha=sha(src),q=prob,picks=decide(prob,rules),
            draw=bool(flags("future")[i]),stage2=float(aux["future"][i]))
        added+=int(capture(row,datetime.now(TR)))
    events,today,counts=archive(matches,day,protocol,states,rules)
    season=historical(sets,q,base,days,ref,rules,{"RC9":states[9]["rules"],"RC10":prev["rules"]})
    for tag,up in (("RC9",states[9]),("RC10",prev["season"])):
        for r in up["scores"]:
            if r["scope"]=="season" and r["mode"] in ("top","selection"):
                mode="İlk" if r["mode"]=="top" else "Seçim"
                v=next(a for a in season["scores"] if a["model"]==tag and a["market"]==r["market"] and a["mode"]==mode)
                if (v["n"],v["hits"])!=(r["n"],r["hits"]):
                    raise ValueError("Baseline reproduction failed "+tag)
    y=sets["test"][1]["1X2"]
    x["test"]=xrate(flags("test"),y)
    x["quality"]=stats(binary(q["test"]["1X2"][:,1]),(y==1).astype(int))
    x["first"]=int((q["test"]["1X2"].argmax(1)==1).sum())
    outcomes=[r for r in events if r["market"]=="1X2"]
    x["live"]=xrate(np.array([r["draw"] for r in outcomes],bool),
        np.array([LABELS["1X2"].index(r["actual"]) for r in outcomes],int)) if outcomes else None
    current=live(events,ref)
    missing=len(pending)-len(parents)
    alerts=[]
    if missing:
        alerts.append(f"Eşleşmeyen kaynak sayısı {missing}")
    if not events:
        alerts.append("Ortak canlı sonuç bekleniyor")
    for r in current["scores"]:
        if r["model"]=="RC11" and r["mode"]=="Seçim" and r["n"]>=30 and (r["share"]>=.95 or r["net"]<=0):
            alerts.append(r["market"]+" · Yön yoğunluğu veya düşük katkı")
    legacy=read(DOC/"rc3-status.json").get("alerts",[])
    data=dict(day=day,active="Package3",promotion=False,protocol=protocol,snapshot=prev["snapshot"],
        inputs=prev["inputs"],counts=counts,settled=len(events),missing=missing,today=today,model=model,
        rules=rules,x=x,season=season,live=current,legacy=legacy,alerts=alerts)
    export(data)
    print("RC11 added",added,counts,"settled",len(events),"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
