"""Independent specialists. Split tuning, calibration, validation and threshold selection by day."""
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from rc4_daily import LABELS
from rc5_data import features
from rc5_engine import actual,binary,logit,loss,reconcile
from rc5_daily import stats
from rc6_engine import shots,extra,temperature
from rc6_daily import split
from rc7_model import rolling,draw_stats

CORNER = "CORNER 10.5"


def optimize(p,y,minimum=.2):
    # Reward precision lift and coverage together. No qualifying subset -> abstain.
    conf = p.max(1)
    ok = p.argmax(1)==y
    opts = []
    for q in (.15,.25,.35,.45,.55,.65,.75,.80):
        cut = float(np.quantile(conf,q))
        mask = conf>=cut
        coverage = float(mask.mean())
        if mask.sum()<40 or coverage<minimum:
            continue
        lift = float(ok[mask].mean()-ok.mean())
        if lift>=.015:
            opts.append((lift*coverage**.5,cut))
    return max(opts)[1] if opts else None


def draw_rule(p,y):
    options=[]
    for q in (.65,.7,.75,.8,.85,.9,.95):
        t = float(np.quantile(p,q))
        r = draw_stats(p,y,t)
        if (r["signals"]>=60 and r["recall"]>=.10 and r["signals"]<=len(y)*.36
                and r["precision"]>=float(y.mean())+.02):
            options.append((r["precision"]-.15*(r["signals"]-r["hits"])/len(y),t))
    return max(options)[1] if options else None


def guard(before,after,y):
    a,b = stats(before,y),stats(after,y)
    return dict(before=a["logloss"],after=b["logloss"],accepted=bool(
        b["logloss"]<a["logloss"] and b["brier"]<=a["brier"]))


def learn(history,hashes,keys):
    rows,x,_ = features(history,[(*k,"rc8",None) for k in keys])
    box = shots(hashes)
    z = np.column_stack([x,extra(rows,box),rolling(rows,box)])
    days = np.array([r[0] for r in rows])
    season = np.array([r[4] for r in rows])
    y = np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,choose,test = split(season,days)
    valid = choose & (days<"2025-04-15")
    select = choose & ~valid
    if not all(v.any() for v in (train,tune,cal,valid,select,test)):
        raise ValueError("Empty RC8 time block")
    z = StandardScaler().fit(z[train]).transform(z)
    target = actual(y)
    ft,ht = target["1X2"],target["HTFT"]//3
    goals = ft==1
    draw = LogisticRegression(C=.002,max_iter=500).fit(z[train],goals[train])
    corner = logit(z[train],target[CORNER][train])
    first = logit(z[train],ht[train])
    final = logit(z[train],ft[train])
    def conditional(a,b):
        return [logit(z[train & (a==i)],b[train & (a==i)]) for i in range(3)]
    forward,reverse = conditional(ht,ft),conditional(ft,ht)
    def transitions(v):
        p = final.predict_proba(v)
        left = first.predict_proba(v)[:,:,None]*np.stack([m.predict_proba(v) for m in forward],axis=1)
        right = np.stack([m.predict_proba(v) for m in reverse],axis=2)*p[:,None,:]
        return reconcile(left,p),right.reshape(-1,9)
    a,b = transitions(z[tune])
    mix = min((0.,.25,.5,.75,1.),key=lambda w:loss(w*a+(1-w)*b,target["HTFT"][tune]))
    def predict(mask):
        v = z[mask]
        a,b = transitions(v)
        return {"HTFT":mix*a+(1-mix)*b,CORNER:corner.predict_proba(v),"X":draw.predict_proba(v)}
    target["X"] = goals.astype(int)
    base = predict(cal)
    temps = {m:min((1.,.85,.95,1.1,1.2,1.35),key=lambda t:loss(temperature(p,t),target[m][cal])) for m,p in base.items()}
    batch = predict(valid)
    audit = {m:guard(p,temperature(p,temps[m]),target[m][valid]) for m,p in batch.items()}
    def approved(mask):
        return {m:temperature(p,temps[m]) if audit[m]["accepted"] else p for m,p in predict(mask).items()}
    p = approved(select)
    cut = optimize(p[CORNER],target[CORNER][select])
    signal = draw_rule(p["X"][:,1],goals[select])
    q = approved(test)
    selected = q[CORNER].max(1)>=(cut if cut is not None else 2.)
    hit = q[CORNER].argmax(1)==target[CORNER][test]
    report = dict(forward_weight=mix,temperatures=temps,guard=audit,corner_cut=cut,draw_cut=signal,
                  blocks=[int(v.sum()) for v in (train,tune,cal,valid,select,test)],
                  test={k:stats(v,target[k][test]) for k,v in q.items()},
                  draw=draw_stats(q["X"][:,1],goals[test],signal if signal is not None else 2.),
                  corner_selected=int(selected.sum()),corner_hits=int(hit[selected].sum()))
    out = {}
    if keys:
        mask = season=="rc8"
        live = approved(mask)
        for i,j in enumerate(np.flatnonzero(mask)):
            out[rows[j][:4]] = dict(ht=dict(zip(LABELS["HTFT"],live["HTFT"][i].tolist())),
                                     corner=float(live[CORNER][i,1]),draw=float(live["X"][i,1]))
    return report,out
