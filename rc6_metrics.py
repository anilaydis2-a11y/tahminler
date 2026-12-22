"""One row per settled fixture and market. Shadow results never mix with replays."""
from collections import defaultdict
from datetime import date,timedelta
from itertools import combinations
import math
from statistics import mean

from rc4_daily import LABELS,validate
from rc6_engine import decision


def record(day,market,y,predictions,rule):
    if y not in LABELS[market]:
        raise ValueError("Unknown outcome")
    row = dict(day=day,market=market)
    for name,q in predictions.items():
        p = q[market]
        validate(market,p)
        pick = max(p,key=p.get)
        row[name] = dict(pick=pick,hit=pick==y,loss=-math.log(max(p[y],1e-12)),
                         brier=sum((v-int(k==y))**2 for k,v in p.items())/(2 if len(p)==2 else 1))
    pick,high = decision(predictions["RC6"][market],rule[market])
    row.update(selected=pick!="PAS",high=high)
    return row


def rate(rows,model="RC6",key="hit"):
    return mean(float(r[model][key]) for r in rows) if rows else None


def summary(rows,models):
    table,agreement = [],[]
    by = defaultdict(list)
    for r in rows:
        by[r["market"]].append(r)
    for m,group in by.items():
        for name in models:
            for band in ("all","selected","high"):
                part = group if band=="all" else [r for r in group if r[band]]
                table.append(dict(market=m,model=name,band=band,n=len(part),total=len(group),
                                  coverage=len(part)/len(group),accuracy=rate(part,name),
                                  hits=sum(r[name]["hit"] for r in part),
                                  logloss=rate(part,name,"loss"),brier=rate(part,name,"brier")))
        for a,b in combinations(models,2):
            for same in (True,False):
                sub = [r for r in group if (r[a]["pick"]==r[b]["pick"])==same]
                agreement.append(dict(market=m,a=a,b=b,same=same,n=len(sub),share=len(sub)/len(group),
                                      accuracy_a=rate(sub,a),accuracy_b=rate(sub,b)))
    return table,agreement


def change(a,b):
    return None if a is None or b is None else a-b


def trends(rows):
    report = []
    for period in ("day","week","month"):
        groups = defaultdict(list)
        for r in rows:
            d = date.fromisoformat(r["day"])
            start = d if period=="day" else d-timedelta(days=d.weekday()) if period=="week" else d.replace(day=1)
            groups[start].append(r)
        history = {}
        for start,part in sorted(groups.items()):
            prev = start-timedelta(days=7 if period=="week" else 1)
            if period=="month":
                prev = prev.replace(day=1)
            sub = [r for r in part if r["selected"]]
            acc = rate(sub)
            coverage = len(sub)/len(part)
            old,old_cov = history.get(prev,(None,None))
            report.append(dict(period=period,start=str(start),n=len(sub),total=len(part),coverage=coverage,
                               accuracy=acc,delta=change(acc,old),coverage_delta=change(coverage,old_cov)))
            history[start] = acc,coverage
    return report


def drift(rows,day):
    """Per market, 7 complete calendar days versus the prior 28. Diagnostic only."""
    end = date.fromisoformat(day)
    groups = defaultdict(list)
    for r in rows:
        age = (end-date.fromisoformat(r["day"])).days
        if 1<=age<=35:
            groups[r["market"],age<=7].append(r)
    out = []
    for m in LABELS:
        a,b = groups[m,True],groups[m,False]
        n,k = len(a),len(b)
        delta = change(rate(a,key="loss"),rate(b,key="loss"))
        cov = change(mean(int(r["selected"]) for r in a) if a else None,
                     mean(int(r["selected"]) for r in b) if b else None)
        flags = []
        ok = n>=40 and k>=120 and len({r["day"] for r in a})>=3 and len({r["day"] for r in b})>=10
        if ok:
            if delta>=.10:
                flags.append("logloss")
            if abs(cov)>=.20:
                flags.append("coverage")
        out.append(dict(market=m,recent=n,prior=k,loss_delta=delta,coverage_delta=cov,
                        status=("warning" if flags else "ok") if ok else "insufficient",flags=flags))
    return out
