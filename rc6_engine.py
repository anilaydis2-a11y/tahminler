"""Chronological RC6 estimators. Training, tuning, calibration and selection are disjoint."""
from collections import defaultdict, deque
import csv
from datetime import datetime
from itertools import groupby
from pathlib import Path

import numpy as np
from scipy.special import softmax
from rc5_data import UK, TR
from rc5_engine import (Engine, EPS, actual, loss, binary,
                        logit, reconcile, outcomes, validate)


def shots(files):
    result = {}
    for name in sorted(files):
        with (Path("data")/name).open(encoding="utf-8-sig",newline="") as stream:
            for r in csv.DictReader(stream):
                try:
                    d = datetime.strptime(r["Date"]+" "+r["Time"],"%d/%m/%Y %H:%M").replace(tzinfo=UK)
                    h,a,b,c = [int(r[k]) for k in ("HS","AS","HST","AST")]
                    if not (0<=b<=h and 0<=c<=a):
                        continue
                    result[str(d.astimezone(TR).date()),r["Div"],r["HomeTeam"].strip(),r["AwayTeam"].strip()] = (h,a,b,c)
                except (ValueError,KeyError,TypeError,AttributeError):
                    continue
    return result


def extra(rows,box):
    elo = defaultdict(lambda:1500.)
    form = defaultdict(lambda:deque(maxlen=6))
    attempts = defaultdict(lambda:deque(maxlen=12))
    prior = np.array([12.,12.,4.,4.])
    values = []
    for _,block in groupby(rows,key=lambda r:r[0]):
        batch = list(block)
        updates = []
        for r in batch:
            d,l,h,a,_,y = r
            home,away = (l,h),(l,a)
            gap = elo[home]-elo[away]+55
            u,v = [(sum(form[k])+4)/(len(form[k])+3) for k in (home,away)]
            x,z = [(sum(attempts[k],4*prior)/(4+len(attempts[k]))) for k in (home,away)]
            values.append([gap,abs(gap),gap**2,u,v,abs(u-v),u+v,abs(gap)*abs(u-v),
                           *x,*z,x[0]*z[1],z[0]*x[1],x[2]*z[3],z[2]*x[3]])
            if y is not None:
                delta = 20*((1 if y[0]>y[1] else .5 if y[0]==y[1] else 0)-1/(1+10**(-gap/400)))
                updates.append((home,away,delta,y,box.get(r[:4])))
        for home,away,delta,y,s in updates:
            elo[home] += delta
            elo[away] -= delta
            for k,i in ((home,0),(away,1)):
                form[k].append(3 if y[i]>y[1-i] else int(y[0]==y[1]))
                if s is not None:
                    attempts[k].append(np.array(s)[[i,1-i,i+2,3-i]])
    return np.array(values)


def temperature(p,t):
    return softmax(np.log(np.maximum(p,EPS))/t,axis=-1)


def calibrate(q,league,temps):
    out = {}
    for m,v in q.items():
        t = np.array([temps.get(l,temps["all"])[m] for l in league])[:,None]
        out[m] = temperature(v,t)
    out["HTFT"] = reconcile(out["HTFT"].reshape(-1,3,3),out["1X2"])
    for family in ("OU ","CORNER "):
        keys = [k for k in out if k.startswith(family)]
        ranked = np.sort(np.column_stack([out[k][:,1] for k in keys]))[:,::-1]
        for i,k in enumerate(sorted(keys,key=lambda k:float(k.split()[1]))):
            out[k] = binary(ranked[:,i])
    out["BTTS"] = binary(np.minimum(out["BTTS"][:,1],out["OU 1.5"][:,1]))
    validate(out)
    return out


def fit_temps(q,league,y):
    target = actual(y)
    table = {}
    for l in ["all",*sorted(set(league.tolist()))]:
        mask = np.ones(len(league),bool) if l=="all" else league==l
        n = int(mask.sum())
        row = {}
        for m,p in q.items():
            ref = table["all"][m] if l!="all" else 1.
            if n<40:
                row[m] = ref
                continue
            def cost(t):
                pred = temperature(p[mask],t)
                if m=="HTFT":
                    pred = reconcile(pred.reshape(-1,3,3),q["1X2"][mask])
                return loss(pred,target[m][mask])+.015*(t-ref)**2
            t = min((1.,.95,1.05,.85,1.15,.75,1.25,1.4),key=cost)
            row[m] = float(ref+(t-ref)*n/(n+180))
        table[l] = row
    return table


def thresholds(q,y):
    """Choose the widest validated subset with a minimum lift and sample support."""
    rule = {}
    for m,z in actual(y).items():
        p = q[m]
        confidence = p.max(1)
        hit = p.argmax(1)==z
        baseline = float(hit.mean())
        minimum = max(80,int(np.ceil(.1*len(p))))
        row = dict(cut=None,high=None,n=len(p),support=0,baseline=baseline,accuracy=None)
        for frac in (.25,.35,.45,.55,.65,.75,.85,.90):
            c = float(np.quantile(confidence,frac))
            mask = confidence>=c
            if mask.sum()<minimum:
                continue
            acc = float(hit[mask].mean())
            if acc>=baseline+.02:
                row.update(cut=c,high=float(np.quantile(confidence[mask],.75)),
                           support=int(mask.sum()),accuracy=acc)
                break
        rule[m] = row
    return rule


def decision(p,rule):
    best = max(p,key=p.get)
    if rule["cut"] is None or p[best]<rule["cut"]:
        return "PAS",False
    return best,p[best]>=rule["high"]


class Candidate:
    def fit(self,x,extra,y):
        self.base = Engine().fit(np.column_stack([x,extra]),y)
        self.scale = self.base.scaler
        z = self.scale.transform(np.column_stack([x,extra]))
        h,a,b,c,u,v = y.T
        state = outcomes(b,c)
        final = outcomes(h,a)
        self.transition = [logit(z[state==k],final[state==k]) for k in range(3)]
        if any(list(model.classes_)!=[0,1,2] for model in self.transition):
            raise ValueError("Missing transition class")
        return self

    def raw(self,x,extra,disp):
        z = self.scale.transform(np.column_stack([x,extra]))
        r = self.base.raw(np.column_stack([x,extra]),disp)
        r["transition"] = np.stack([model.predict_proba(z) for model in self.transition],axis=1)
        r["transition"] *= r["conditional"].sum(2,keepdims=True)
        return r

    def tune(self,r,y):
        self.params = self.base.tune(r,y)
        target = actual(y)
        def score(w,t):
            return loss(self.compose(r,w,t)["HTFT"],target["HTFT"])
        _,w,t = min((score(w,t),w,t) for w in (0.,.25,.5,.75,1.) for t in (.85,.95,1.,1.1,1.2))
        self.params.update(transition=w,ht_temp=t)
        return self.params

    def compose(self,r,w,t):
        q = self.base.predict(r)
        j = q["HTFT"].reshape(-1,3,3)
        blended = (1-w)*j+w*r["transition"]
        q["HTFT"] = reconcile(softmax(np.log(np.maximum(blended,EPS))/t,axis=1),q["1X2"])
        validate(q)
        return q

    def predict(self,r):
        return self.compose(r,self.params["transition"],self.params["ht_temp"])
