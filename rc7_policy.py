"""RC7 pre-match decisions. Histories contain only settled prior dates."""
from collections import defaultdict
from datetime import date,timedelta
from math import log,sqrt
from statistics import mean
import numpy as np
from rc4_daily import LABELS,validate

BASE = ("Package3","RC6","Form7")
ALL = (*BASE,"RC7")
FLOOR = dict(zip(LABELS,(.43,.28,.55,.70,.55,.67,.60,.56,.60)))


def best(p):
    return max(p,key=p.get)


def normalize_ht(ht,ft):
    validate("1X2",ft)
    validate("HTFT",ht)
    out = {}
    for end in "1X2":
        labels = [a+"/"+end for a in "1X2"]
        denom = sum(ht[k] for k in labels)
        for k in labels:
            out[k] = ft[end]*(ht[k]/denom if denom else 1/3)
    validate("HTFT",out)
    return out


def coherent(q):
    q = dict(q)
    q["HTFT"] = normalize_ht(q["HTFT"],q["1X2"])
    for family in ("OU ","CORNER "):
        names = [k for k in LABELS if k.startswith(family)]
        # Project adjacent violations onto a non-increasing sequence.
        blocks = []
        for m in names:
            blocks.append(([m],q[m]["over"]))
            while len(blocks)>1 and blocks[-2][1]<blocks[-1][1]:
                b,y = blocks.pop()
                a,x = blocks.pop()
                blocks.append((a+b,(x*len(a)+y*len(b))/(len(a)+len(b))))
        for group,p in blocks:
            for m in group:
                q[m] = dict(over=p,under=1-p)
    yes = min(q["BTTS"]["yes"],q["OU 1.5"]["over"])
    q["BTTS"] = dict(yes=yes,no=1-yes)
    for m in LABELS:
        validate(m,q[m])
    return q


def result(day,league,m,actual,models,choices=None):
    if actual not in LABELS[m]:
        raise ValueError("Invalid result")
    row = dict(day=day,league=league,market=m,actual=actual,choices=choices or {})
    for name,q in models.items():
        p = q[m]
        validate(m,p)
        label = best(p)
        row[name] = dict(pick=label,hit=int(label==actual),confidence=p[label],
                         loss=-log(max(1e-12,p[actual])),x=p.get("X"))
    return row


def wilson(h,n):
    if not n:
        return None,None
    p,z = h/n,1.96
    c = p+z*z/(2*n)
    v = z*sqrt(p*(1-p)/n+z*z/(4*n*n))
    return max(0,(c-v)/(1+z*z/n)),min(1,(c+v)/(1+z*z/n))


def metric(rows,name):
    n = len(rows)
    h = sum(r[name]["hit"] for r in rows)
    lo,hi = wilson(h,n)
    return dict(n=n,hits=h,accuracy=h/n if n else None,lo=lo,hi=hi,
                loss=mean(r[name]["loss"] for r in rows) if n else None)


def paired(rows,name):
    # Resample ISO weeks as blocks and sign-flip paired weekly hit differences.
    weeks = defaultdict(list)
    for r in rows:
        weeks[date.fromisoformat(r["day"]).isocalendar()[:2]].append(r[name]["hit"]-r["Package3"]["hit"])
    n = len(rows)
    delta = sum(map(sum,weeks.values()))/n if n else None
    d = dict(weeks=len(weeks),delta=delta,delta_lo=None,delta_hi=None,p=None)
    if len(weeks)<8 or n<100:
        return d
    rng = np.random.default_rng(714)
    sums = np.array([sum(g) for g in weeks.values()])
    sizes = np.array([len(g) for g in weeks.values()])
    idx = rng.integers(len(weeks),size=(4000,len(weeks)))
    ci = np.quantile(sums[idx].sum(1)/sizes[idx].sum(1),[.025,.975])
    flips = rng.choice([-1,1],size=(9999,len(weeks)))
    p = (1+int((np.abs(flips@sums)>=abs(sums.sum())).sum()))/10000
    d.update(delta_lo=float(ci[0]),delta_hi=float(ci[1]),p=p)
    return d


def drift(rows,day):
    end = date.fromisoformat(day)
    groups = [[],[]]
    for r in rows:
        age = (end-date.fromisoformat(r["day"])).days
        if 1<=age<=35:
            groups[int(age>7)].append(r)
    a,b = groups
    ok = len(a)>=40 and len(b)>=120 and len({r["day"] for r in a})>=3 and len({r["day"] for r in b})>=10
    da = dl = None
    status = "insufficient"
    if ok:
        x,y = [metric(g,"RC7") for g in groups]
        da,dl = x["accuracy"]-y["accuracy"],x["loss"]-y["loss"]
        status = "pause" if da<=-.08 or dl>=.10 else "ok"
    return dict(recent=len(a),prior=len(b),accuracy_delta=da,loss_delta=dl,status=status)


def route(rows):
    def winner(pool,n,min_days):
        if len(pool)<n or len({r["day"] for r in pool})<min_days:
            return "Package3"
        scores = {k:mean(r[k]["loss"] for r in pool) for k in BASE}
        first = min(scores,key=scores.get)
        return first if scores[first]+.01<scores["Package3"] else "Package3"
    split = [r for r in rows if len({r[k]["pick"] for k in BASE})>1]
    return dict(leader=winner(rows,120,10),different=winner(split,60,8),
                support=len(rows),disputes=len(split))


def cutoff(rows,m,league,name):
    # Cold start uses a market floor. Local adjustments shrink towards the pooled rule.
    floor = FLOOR[m]
    def tune(group,prior):
        if len(group)<40:
            return prior
        candidates = [r[name] for r in group]
        baseline = mean(r["hit"] for r in candidates)
        for q in (.25,.4,.55,.7,.8):
            c = max(floor,float(np.quantile([r["confidence"] for r in candidates],q)))
            sel = [r for r in candidates if r["confidence"]>=c]
            if len(sel)>=max(20,.15*len(group)) and mean(r["hit"] for r in sel)>=baseline+.02:
                return c
        return min(.98,prior+.04)
    global_cut = tune(rows,floor)
    local = [r for r in rows if r["league"]==league]
    n = len(local)
    return global_cut+(tune(local,global_cut)-global_cut)*n/(n+80)


def select(rows,league,m,name,p,blocked=False,conflict=False):
    label = best(p)
    confidence = p[label]
    cut = cutoff(rows,m,league,name)
    if conflict:
        cut = min(1.,cut+.04)
    bucket = int(confidence*10)
    peers = [r[name] for r in rows if int(r[name]["confidence"]*10)==bucket]
    hits = sum(x["hit"] for x in peers)
    n = len(peers)
    calibrated = (hits+30*confidence)/(n+30)
    lo,_ = wilson(hits,n)
    reason = ("sapma" if blocked else "ayrışma" if conflict and confidence<cut else
              "eşik" if confidence<cut else "kalibrasyon" if calibrated<cut else "")
    high = bool(not reason and n>=40 and lo>=.55 and calibrated>=.70)
    return dict(pick="PAS" if reason else label,high=high,confidence=confidence,cut=cut,
                calibrated=calibrated,bin_n=n,reason=reason)


def histories(past,day):
    result = defaultdict(list)
    for row in past:
        if row["day"]<day:
            result[row["market"]].append(row)
    return result


def strategy(live,day):
    return {m:{**route(live[m]),**drift(live[m],day)} for m in LABELS}


def decide(models,league,baseline,live,policy):
    routed,source,conflicts = {},{},{}
    for m in LABELS:
        conflict = len({best(models[k][m]) for k in BASE})>1
        conflicts[m] = conflict
        source[m] = policy[m]["different" if conflict else "leader"]
        routed[m] = models[source[m]][m]
    q = coherent(routed)
    choices = {"Package3":{},"RC7":{}}
    for m in LABELS:
        choices["Package3"][m] = select(baseline[m],league,m,"Package3",models["Package3"][m])
        choices["RC7"][m] = dict(select(live[m],league,m,"RC7",q[m],policy[m]["status"]=="pause",conflicts[m]),
                                  source=source[m],conflict=conflicts[m])
    return dict(models={**models,"RC7":q},choices=choices)


def comparison(rows,policy):
    report = []
    for m in LABELS:
        group = [r for r in rows if r["market"]==m]
        for name in ALL:
            stats = metric(group,name)
            cmp = paired(group,name) if name!="Package3" else {}
            recommend = bool(name!="Package3" and stats["n"]>=300 and cmp["weeks"]>=8
                             and cmp["delta_lo"]>0 and cmp["p"]<.05/27
                             and stats["loss"]<metric(group,"Package3")["loss"]
                             and policy[m]["status"]=="ok")
            report.append(dict(market=m,model=name,**stats,**cmp,recommend=recommend))
    return report


def weekly(rows,day):
    end = date.fromisoformat(day)
    start = end-timedelta(days=end.weekday())
    weeks = defaultdict(list)
    for r in rows:
        d = date.fromisoformat(r["day"])
        weeks[d-timedelta(days=d.weekday())].append(r)
    weeks.setdefault(start,[])
    report = []
    for week,group in sorted(weeks.items(),reverse=True):
        for model in ALL:
            sub = [r for r in group if r["choices"]["RC7"]["pick"]!="PAS"]
            report.append(dict(start=str(week),complete=week<start,model=model,**metric(group,model),
                               selected=len(sub),selected_accuracy=metric(sub,model)["accuracy"]))
    return report
