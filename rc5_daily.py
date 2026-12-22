"""RC5 shadow evaluation. All paths relative to the repository root."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime,date
from pathlib import Path
from uuid import uuid4

import numpy as np
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits
from rc4_daily import distributions, validate as check_distribution, LABELS
from rc5_data import CODES, TR, TRAIN, TUNE, TEST, read_history, features
from rc5_engine import Engine, actual, variants, loss, HT

ARCH = Path("rc5_shadow")
DOC = Path("docs")
EXPERIMENT = "rc5-p0-1"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path,text):
    tmp = path.with_name(path.name+"."+uuid4().hex+".tmp")
    tmp.write_text(text,encoding="utf8")
    tmp.replace(path)


def dump(path,d):
    atomic(path,json.dumps(d,ensure_ascii=False,allow_nan=False,indent=2))


def csvout(name,records,header):
    import io
    stream = io.StringIO()
    writer = csv.DictWriter(stream,fieldnames=header.split())
    writer.writeheader()
    writer.writerows(records)
    atomic(DOC/name,"\ufeff"+stream.getvalue().replace("\r\n","\n"))


def stats(p,y):
    labels = np.eye(p.shape[1])[y]
    return dict(n=len(y),logloss=float(loss(p,y)),
                brier=float(np.mean(((p-labels)**2).sum(1))/(2 if p.shape[1]==2 else 1)),
                accuracy=float(np.mean(p.argmax(1)==y)),
                auc=float(roc_auc_score(y,p[:,1])) if p.shape[1]==2 and len(set(y))==2 else None)


def interval(delta,days):
    # Paired differences, resampling whole ISO weeks. Descriptive, not a promotion rule.
    groups = defaultdict(list)
    for d,x in zip(days,delta,strict=True):
        groups[date.fromisoformat(d).isocalendar()[:2]].append(x)
    if len(groups)<8:
        return None,None
    totals = np.array([sum(g) for g in groups.values()])
    sizes = np.array([len(g) for g in groups.values()])
    ix = np.random.default_rng(505).integers(len(groups),size=(2000,len(groups)))
    return tuple(map(float,np.quantile(totals[ix].sum(1)/sizes[ix].sum(1),[.025,.975])))


def benchmark(engine,x,disp,y,days):
    obs = actual(y)
    obs.update(draw=(obs["1X2"]==1).astype(int),low=1-obs["OU 1.5"])
    table,classes = [],[]
    models = variants(engine,engine.raw(x,disp))
    for name,markets in models.items():
        for m,p in markets.items():
            target = obs[m]
            ref = models["Poisson"][m]
            ii = np.arange(len(target)),target
            delta = np.log(np.maximum(p[ii],1e-12))-np.log(np.maximum(ref[ii],1e-12))
            lo,hi = interval(delta,days) if name=="RC5" else (None,None)
            table.append(dict(model=name,market=m,**stats(p,target),gain=float(delta.mean()),ci_low=lo,ci_high=hi))
            if m=="HTFT":
                for i,k in enumerate(HT):
                    z = target==i
                    classes.append(dict(model=name,label=k,observed=int(z.sum()),expected=float(p[:,i].sum()),
                                        selected=int((p.argmax(1)==i).sum()),correct=int(((p.argmax(1)==i)&z).sum()),
                                        brier=float(np.mean((p[:,i]-z)**2))))
    draw = []
    for name,markets in models.items():
        if "draw" not in markets:
            continue
        p = markets["draw"][:,1]
        z = obs["draw"]
        chosen = markets["1X2"].argmax(1)==1 if "1X2" in markets else None
        draw.append(dict(model=name,n=len(p),expected=float(p.sum()),observed=int(z.sum()),
                         selected=int(chosen.sum()) if chosen is not None else None,
                         hits=int(z[chosen].sum()) if chosen is not None else None,
                         mean=float(p.mean()),max_p=float(p.max()),
                         auc=float(roc_auc_score(z,p)) if len(set(z))==2 else None))
    return table,classes,draw


def fixture_key(f):
    return tuple(f[k] for k in ("date","league_code","home","away","time"))


def upcoming(day,now):
    path = Path("production4_archive")/(day+".json")
    pending = {}
    if not path.exists():
        return pending
    candidates = {tuple(x) for x in read(DOC/"fixture-publication.json")["matches"]}
    for item in read(path).values():
        f = item["fixture"]
        k = fixture_key(f)
        kick = datetime.fromisoformat(day+"T"+f["time"]).replace(tzinfo=TR)
        cap = datetime.fromisoformat(item["captured_at"])
        if (f["date"]!=day or k[1] not in CODES or k[1:4] not in candidates
                or not cap<=now<kick):
            continue
        if k[:4] in pending:
            raise ValueError("Ambiguous production fixture")
        pending[k[:4]] = item
    return pending


def encode(q,i):
    out = {}
    for k,labels in LABELS.items():
        out[k] = dict(zip(labels,map(float,q[k][i]),strict=True))
        check_distribution(k,out[k])
    return out


def commit_prediction(item,q,protocol,inputs,now,components=None):
    f = item["fixture"]
    kick = datetime.fromisoformat(f["date"]+"T"+f["time"]).replace(tzinfo=TR)
    cap = datetime.fromisoformat(item["captured_at"])
    if now.astimezone(TR).date().isoformat()!=f["date"] or not cap<=now<kick:
        return False
    key = fixture_key(f)
    path = ARCH/(hashlib.sha256(json.dumps(key).encode()).hexdigest()+".json")
    if path.exists():
        if fixture_key(read(path)["fixture"])!=key:
            raise ValueError("Existing fixture identity mismatch")
        return False
    champion = distributions(item["prediction"])
    for k in LABELS:
        check_distribution(k,champion[k])
        check_distribution(k,q[k])
    data = dict(fixture=f,league=item["league"],kickoff=kick.isoformat(),captured=now.isoformat(),
                production_capture=item["captured_at"],production_version=item["model_version"],
                experiment=EXPERIMENT,protocol=protocol,inputs=inputs,package3=champion,rc5=q,components=components)
    with path.open("x",encoding="utf8") as stream:
        json.dump(data,stream,allow_nan=False,ensure_ascii=False)
    return True


def live_report(day,protocol):
    idx = {}
    for x in read(DOC/"live-audit.json")["details"]:
        k = tuple(x[z] for z in ("date","league","home","away","time","captured_at","market"))
        if k in idx:
            raise ValueError("Duplicate live outcome")
        idx[k] = x
    today,paired = [],defaultdict(list)
    counters = Counter()
    for p in sorted(ARCH.glob("*.json")):
        row = read(p)
        if row["protocol"]!=protocol:
            counters["other_protocol"]+=1
            continue
        f = row["fixture"]
        key = fixture_key(f)
        kick = datetime.fromisoformat(key[0]+"T"+key[4]).replace(tzinfo=TR)
        if (not datetime.fromisoformat(row["production_capture"])<=datetime.fromisoformat(row["captured"])<kick
                or datetime.fromisoformat(row["kickoff"])!=kick or
                p.stem!=hashlib.sha256(json.dumps(key).encode()).hexdigest()):
            raise ValueError("Archive identity / timing error")
        counters["fixtures"]+=1
        if f["date"]==day:
            today.append(row)
        for m,labels in LABELS.items():
            prod,rc5 = row["package3"][m],row["rc5"][m]
            for dist in (prod,rc5):
                check_distribution(m,dist)
            k = (key[0],row["league"],key[2],key[3],key[4],row["production_capture"],m)
            r = idx.get(k)
            if (not r or r["version"]!=row["production_version"] or r["prediction"] not in labels
                    or abs(r["probability"]-prod[r["prediction"]])>1e-8):
                counters["unmatched"]+=1
                continue
            if r["status"] not in ("Doğru","Yanlış"):
                counters["pending"]+=1
                continue
            y = labels.index(r["actual"])
            paired[m].append(([prod[k] for k in labels],[rc5[k] for k in labels],y))
    table = []
    for m,v in sorted(paired.items()):
        a,b,y = map(np.array,zip(*v))
        table.append(dict(market=m,package3=stats(a,y),rc5=stats(b,y)))
        if m=="1X2":
            z = (y==1).astype(int)
            binary = lambda p: np.column_stack([1-p[:,1],p[:,1]])
            table.append(dict(market="draw",package3=stats(binary(a),z),rc5=stats(binary(b),z)))
    return sorted(today,key=lambda r:r["kickoff"]),table,dict(counters)


def run():
    import rc5_page
    day = read(DOC/"production4-status.json")["date"]
    now = datetime.now(TR)
    if day!=str(now.date()) or read(DOC/"fixture-publication.json")["date"]!=day:
        raise ValueError("Stale daily report")
    history,rejections,hashes = read_history(day)
    pending = upcoming(day,now)
    fixtures = [(*k,"shadow",None) for k in pending]
    records,x,disp = features(history,fixtures)
    s = np.array([r[4] for r in records])
    y = np.array([r[5] if r[5] is not None else [-1]*6 for r in records])
    train,tune,test = np.isin(s,TRAIN),s==TUNE,s==TEST
    engine = Engine().fit(x[train],y[train])
    params = engine.tune(engine.raw(x[tune],disp[tune]),y[tune])
    scores,ht,draw = benchmark(engine,x[test],disp[test],y[test],[r[0] for r in records if r[4]==TEST])
    source = {k:sha(Path(k)) for k in ("rc5_data.py","rc5_engine.py","rc5_daily.py")}
    frozen = {k:v for k,v in hashes.items() if k[-8:-4] in (*TRAIN,TUNE)}
    protocol = hashlib.sha256(json.dumps([EXPERIMENT,source,frozen],sort_keys=True).encode()).hexdigest()
    inputs = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    ARCH.mkdir(exist_ok=True)
    added = 0
    if pending:
        mask = s=="shadow"
        raw = engine.raw(x[mask],disp[mask])
        pred = engine.predict(raw)
        for i,k in enumerate(r[:4] for r in records if r[4]=="shadow"):
            components = dict(draw=float(raw["draw"][i]),low=float(raw["low"][i]),
                              dc_draw=float(np.trace(raw["dc"][i])),dispersion=float(disp[mask][i]))
            added += int(commit_prediction(pending[k],encode(pred,i),protocol,inputs,datetime.now(TR),components))
    today,live,counts = live_report(day,protocol)
    data = dict(date=day,experiment=EXPERIMENT,promotion=False,model="Package3",protocol=protocol,
                input_sha=inputs,source=source,rows=dict(Counter(s.tolist())),excluded=rejections,
                parameters=params,benchmark=scores,htft=ht,draw=draw,today=today,paired=live,counts=counts)
    page = rc5_page.render(data)
    index = (DOC/"index.html").read_text(encoding="utf8")
    marker = '<a href="rc4.html">'
    if 'href="rc5.html"' not in index:
        if marker not in index:
            raise ValueError("RC4 reference missing")
        index = index.replace(marker,'<a href="rc5.html">RC5 deney sonuçları</a> · '+marker,1)
    csvout("rc5-backtest.csv",scores,"model market n logloss brier accuracy auc gain ci_low ci_high")
    csvout("rc5-draw.csv",draw,"model n expected observed selected hits mean max_p auc")
    csvout("rc5-htft.csv",ht,"model label observed expected selected correct brier")
    dump(DOC/"rc5-status.json",data)
    dump(DOC/"rc5-inputs.json",hashes)
    atomic(DOC/"rc5.html",page)
    atomic(DOC/"index.html",index)
    print("RC5 shadow",data["rows"],"added",added,counts,"promotion=False")


if __name__=="__main__":
    with threadpool_limits(limits=1):
        run()
