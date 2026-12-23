"""Form7, an independent pre-match challenger. No training on the test season."""
from collections import defaultdict,deque
from itertools import groupby
import numpy as np
from sklearn.linear_model import LogisticRegression
from rc4_daily import LABELS
from rc5_daily import encode,stats
from rc5_data import features
from rc5_engine import actual,binary,validate,reconcile
from rc6_engine import extra,shots,Candidate,calibrate,fit_temps
from rc6_daily import split

PRIOR = np.array([1.35,1.35,1.35,12,12,4,4,5,5],float)


def average(history,n):
    batch = list(history)[-n:]
    if not batch:
        return PRIOR
    w = .88**np.arange(len(batch)-1,-1,-1)
    return (np.dot(w,np.asarray(batch))+3*PRIOR)/(w.sum()+3)


def rolling(rows,box):
    team = defaultdict(lambda:deque(maxlen=15))
    venue = defaultdict(lambda:deque(maxlen=15))
    matrix = []
    for _,block in groupby(rows,key=lambda r:r[0]):
        batch = list(block)
        for _,l,h,a,_,_ in batch:
            vec = []
            for n in (5,10,15):
                u,v = (average(team[l,k],n) for k in (h,a))
                vec.extend([*u[:3],*v[:3],abs(u[0]-v[0]),abs(u[1]-u[2]-v[1]+v[2])])
            x,z = average(venue[l,h,0],15),average(venue[l,a,1],15)
            vec.extend([*x,*z])
            for left,right in ((x,z),(z,x)):
                vec.extend([left[3]*right[4],left[5]*right[6],left[7]*right[8],
                            (left[3]-left[5])*(right[4]-right[6])])
            matrix.append(vec)
        for r in batch:
            _,l,h,a,_,y = r
            if y is None:
                continue
            s = box.get(r[:4],(12,12,4,4))
            for i,t in enumerate((h,a)):
                j = 1-i
                vals = [3 if y[i]>y[j] else int(y[i]==y[j]),y[i],y[j],s[i],s[j],s[2+i],s[2+j],y[4+i],y[4+j]]
                team[l,t].append(vals)
                venue[l,t,i].append(vals)
    return np.array(matrix)


def balance(q,weights):
    return reconcile((q["HTFT"]*weights).reshape(-1,3,3),q["1X2"])


def draw_stats(prob,y,cut):
    signal = prob>=cut
    hits = int((signal & y).sum())
    return dict(n=len(y),observed=int(y.sum()),signals=int(signal.sum()),hits=hits,
                precision=hits/int(signal.sum()) if signal.any() else None,
                recall=hits/max(1,int(y.sum())),f1=2*hits/max(1,int(y.sum()+signal.sum())))


def draw_cut(p,y):
    # Dedicated binary alert. No quota and no replacement of the most likely 1X2.
    candidates = []
    for t in sorted(set(np.quantile(p,[.5,.6,.7,.8,.85,.9,.95]).tolist())):
        s = draw_stats(p,y,t)
        if s["signals"]>=60 and s["precision"]>=y.mean()+.02:
            candidates.append((s["f1"],t))
    return max(candidates)[1] if candidates else None


def fit(history,hashes,keys):
    rows,x,disp = features(history,[(*k,"forecast",None) for k in keys])
    box = shots(hashes)
    z = np.column_stack([extra(rows,box),rolling(rows,box)])
    s,days,league = [np.array([r[i] for r in rows]) for i in (4,0,1)]
    y = np.array([r[5] if r[5] is not None else [-1]*6 for r in rows])
    train,tune,cal,choose,test = split(s,days)
    model = Candidate().fit(x[train],z[train],y[train])
    def raw(mask):
        return model.raw(x[mask],z[mask],disp[mask])
    tuning = raw(tune)
    params = model.tune(tuning,y[tune])
    # A second, regularized classifier for the draw, calibrated on separate days.
    def score(mask):
        return model.scale.transform(np.column_stack([x[mask],z[mask]]))
    draw = y[:,0]==y[:,1]
    binary_model = LogisticRegression(C=.002,max_iter=500).fit(score(train),draw[train])
    link = LogisticRegression(C=.2,max_iter=500).fit(binary_model.decision_function(score(tune))[:,None],draw[tune])
    def probability(mask):
        return link.predict_proba(binary_model.decision_function(score(mask))[:,None])[:,1]
    cut = draw_cut(probability(choose),draw[choose])
    cal_raw = model.predict(raw(cal))
    temps = fit_temps(cal_raw,league[cal],y[cal])
    cal_q = calibrate(cal_raw,league[cal],temps)
    freq = np.bincount(actual(y[cal])["HTFT"],minlength=9)
    weights = np.clip((freq+50)/(cal_q["HTFT"].sum(0)+50),.75,1.3)
    def predict(mask):
        q = calibrate(model.predict(raw(mask)),league[mask],temps)
        before = q["HTFT"]
        q["HTFT"] = balance(q,weights)
        validate(q)
        return q,before
    q,before = predict(test)
    target = actual(y[test])
    p = probability(test)
    info = dict(test=int(test.sum()),parameters=params,draw_cut=cut,
                draw=draw_stats(p,draw[test],cut if cut is not None else 2.),
                draw_binary=stats(binary(p),draw[test].astype(int)),
                weights=dict(zip(LABELS["HTFT"],weights.tolist())),
                ht_before=stats(before,target["HTFT"]),
                markets={m:stats(q[m],v) for m,v in target.items()})
    out = {}
    if keys:
        mask = s=="forecast"
        q,_ = predict(mask)
        for i,(j,v) in enumerate(zip(np.flatnonzero(mask),probability(mask),strict=True)):
            out[rows[j][:4]] = dict(q=encode(q,i),draw=float(v),signal=bool(cut is not None and v>=cut))
    return out,info
