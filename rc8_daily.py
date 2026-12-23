"""Daily RC8 shadow evaluation and evidence-based rollback."""
from datetime import datetime
from pathlib import Path
from collections import Counter,defaultdict
import json
from threadpoolctl import threadpool_limits
from rc5_daily import DOC,read,sha,atomic,dump,csvout,fixture_key,upcoming
from rc5_data import TR,read_history
from rc6_daily import digest,kickoff,production
import rc7_daily as v7
from rc7_policy import LABELS,metric
from rc8_models import learn
from rc8_policy import rules,mix,settle,analyses

ARCH = Path("rc8_shadow")
FILES = ("rc8_daily.py","rc8_policy.py","rc8_models.py","rc8_results.py")


def save(row,now):
    key=fixture_key(row["fixture"])
    path=ARCH/(digest(key)+".json")
    if (path.exists() or str(now.astimezone(TR).date())!=key[0] or row.get("example") or
            not datetime.fromisoformat(row["rc7_time"])<=now<kickoff(key)):
        return False
    payload=dict(row,captured=now.isoformat())
    data=json.dumps(dict(payload,checksum=digest(payload)),allow_nan=False,ensure_ascii=False)
    with path.open("x",encoding="utf8") as stream:
        stream.write(data)
    return True


def archive(matches,protocol,day,rc7_protocol):
    rows,today=[],[]
    counts=dict(games=0,pending=0,other=0)
    for path in sorted(ARCH.glob("*.json")):
        r=read(path)
        if digest_without_checksum(r)!=r["checksum"]:
            raise ValueError("Edited RC8 record")
        if r["protocol"]!=protocol:
            counts["other"]+=1
            continue
        key=fixture_key(r["fixture"])
        match=matches.get(key[:4])
        source=v7.ARCH/path.name
        prev=read(source)
        if (not match or key!=match["key"] or digest(key)!=path.stem or source.stem!=path.stem
                or sha(source)!=r["rc7_sha"] or prev["protocol"]!=rc7_protocol or r.get("example")
                or fixture_key(prev["fixture"])!=key or r["rc7_time"]!=prev["captured"]
                or not datetime.fromisoformat(r["rc7_time"])<=datetime.fromisoformat(r["captured"])<kickoff(key)
                or r["models"]["Package3"]!=match["p"]):
            raise ValueError("RC8 reference mismatch")
        counts["games"]+=1
        counts["pending"]+=len(LABELS)-len(match["results"])
        rows.extend(settle(r,match["results"]))
        if key[0]==day:
            today.append(r)
    return rows,sorted(today,key=lambda r:r["fixture"]["time"]),counts


def digest_without_checksum(row):
    return digest({k:v for k,v in row.items() if k!="checksum"})


def health(day):
    fix=read(DOC/"fixture-reliability.json")
    espn=read(DOC/"rc3-fixtures.json")
    ext=read(DOC/"result423.json")
    report=read(DOC/"rc8-sources.json")
    if report["day"]!=day or fix["date"]!=day:
        raise ValueError("Stale source report")
    rows=[dict(source="Fikstür",state="uyarı" if fix["warning"] or fix["source_errors"] else "kontrol edildi",
               count=sum(fix["counts"].values())),
          dict(source="ESPN fikstür",state="hata" if espn["errors"] else
               "boş" if not (espn["local"] or espn["external"]) else "uyumlu" if espn["all_agree"] else "fark var",
               count=espn["external"])]
    for provider in ("BSD","SportAPI"):
        calls=ext["calls"].get(provider,0)
        rows.append(dict(source=provider,state="hata" if any(e[0]==provider for e in ext["errors"])
                         else "çağrıldı" if calls else "çağrı yok",count=calls))
    waiting=[x for x in report["rows"] if x["state"]!="filled"]
    rows.append(dict(source="ESPN devre",state="hata" if report["states"].get("error") else
                     "takip" if waiting else "tamamlandı" if report["rows"] else "çağrı yok",count=report["requests"]))
    return dict(checks=rows,results=report,waiting=len(waiting))


def filters(prod):
    rows=v7.replay(prod)
    out=[]
    for m in LABELS:
        a=[r for r in rows if r["market"]==m]
        b=[r for r in a if r["choices"]["Package3"]["pick"]!="PAS"]
        base,selected=metric(a,"Package3"),metric(b,"Package3")
        delta=selected["accuracy"]-base["accuracy"] if b else None
        out.append(dict(market=m,total=len(a),before=base["accuracy"],n=len(b),after=selected["accuracy"],
                        coverage=len(b)/len(a) if a else None,delta=delta))
    return out


def tables(data):
    perf="n hits accuracy lo hi loss"
    columns={"matrix":"league market model rank "+perf,"favorites":"favorite model rank "+perf,
             "weekly":"week model rank "+perf+" change","rolling":"days group model "+perf,
             "validation":"market weeks delta delta_lo delta_hi p "+perf+" recommend",
             "errors":"day match market pick actual confidence flags",
             "filter":"market total before n after coverage delta",
             "picks":"date time home away market pick confidence cut agree high reason exposure priority"}
    for key,cols in columns.items():
        csvout("rc8-"+key+".csv",data[key],cols)


def execute():
    import rc8_page
    state=read(DOC/"rc7-status.json")
    day=state["day"]
    now=datetime.now(TR)
    if (day!=str(now.date()) or state["example"] or state["active"]!="Package3" or
            any(read(DOC/f)["date"]!=day for f in ("production4-status.json","fixture-publication.json","rc6-status.json"))):
        raise ValueError("Stale or example input")
    sources=health(day)
    history,_,hashes=read_history(day)
    if state["inputs"]!=digest(hashes):
        raise ValueError("Input changed")
    protocol=digest([state["protocol"],{k:sha(Path(k)) for k in FILES}])
    matches=production(day)
    prod=[r for r in v7.package_rows(matches) if r["day"]<day]
    seven,today7,_=v7.load_archive(matches,state["protocol"],day,state["rc6_protocol"])
    past,_,_=archive(matches,protocol,day,state["protocol"])
    pending=upcoming(day,now)
    refs={fixture_key(r["fixture"])[:4]:r for r in today7 if fixture_key(r["fixture"])[:4] in pending}
    model,expert=learn(history,hashes,list(refs))
    policy=rules(past,seven,prod,day,model["corner_cut"])
    ARCH.mkdir(exist_ok=True)
    added=0
    for k,ref in refs.items():
        key=fixture_key(ref["fixture"])
        if key!=matches[k]["key"]:
            raise ValueError("Fixture mismatch")
        record=mix(ref["models"],policy,expert[k],model["draw_cut"])
        record.update(protocol=protocol,inputs=state["inputs"],rc7_time=ref["captured"],
                      rc7_sha=sha(v7.ARCH/(digest(key)+".json")),fixture=ref["fixture"],policy=policy)
        added+=int(save(record,datetime.now(TR)))
    rows,today,counts=archive(matches,protocol,day,state["protocol"])
    picks=[]
    for r in today:
        f=r["fixture"]
        for m,c in r["choices"].items():
            picks.append(dict(date=day,time=f["time"],home=f["home"],away=f["away"],market=m,
                              priority=r["priority"]==m,exposure=r["exposure"],**{k:v for k,v in c.items() if k!="would"}))
    data=dict(day=day,active="Package3",promotion=False,protocol=protocol,inputs=state["inputs"],
              counts=counts,settled=len(rows),missing=len(pending)-len(refs),health=sources,
              model=model,policy=policy,today=today,picks=picks,filter=filters(prod),
              **analyses(rows,day,policy))
    page=rc8_page.render(data)
    index=(DOC/"index.html").read_text(encoding="utf8")
    marker='<a href="rc7.html">'
    if 'href="rc8.html"' not in index:
        if marker not in index:
            raise ValueError("Missing RC7 navigation")
        index=index.replace(marker,'<a href="rc8.html">RC8 performans ve veri kontrolü</a> · '+marker,1)
    tables(data)
    dump(DOC/"rc8-status.json",data)
    atomic(DOC/"rc8.html",page)
    atomic(DOC/"index.html",index)
    for m,v in policy.items():
        if v["blocked"] or v["rollback"]:
            print("::warning::RC8 temporary PAS or rollback",m)
    for v in sources["checks"]:
        if v["state"] in ("hata","uyarı","fark var","takip"):
            print("::warning::RC8",v["source"],v["state"])
    for r in data["validation"]:
        if r["recommend"]:
            print("::notice::RC8 review",r["market"])
    if data["missing"]:
        print("::warning::RC8 no RC7 reference",data["missing"])
    print("RC8 added",added,counts,"settled",len(rows),"promotion=False")
    return data


if __name__=="__main__":
    with threadpool_limits(limits=1):
        execute()
