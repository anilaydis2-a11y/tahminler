"""Prior-only market policies and forward evaluation."""
from collections import defaultdict,Counter
from datetime import date,timedelta
from math import exp,log,sqrt
from statistics import mean
from rc7_policy import LABELS,BASE,FLOOR,best,coherent,normalize_ht,metric,paired,wilson,result
from rc8_models import CORNER

MODELS = (*BASE,"RC7","RC8")


def weights(rows):
    if len(rows)<60 or len({r["day"] for r in rows})<5:
        return dict(Package3=1.,RC6=0.,Form7=0.)
    scores = {k:metric(rows,k)["loss"] for k in BASE}
    a = {k:exp(-8*(s-min(scores.values()))) for k,s in scores.items()}
    share = len(rows)/(len(rows)+120)
    return {k:share*v/sum(a.values())+(1-share)*(k=="Package3") for k,v in a.items()}


def fit_cut(rows,m,model):
    if len(rows)<80:
        return FLOOR[m]
    choices = []
    baseline = metric(rows,model)["accuracy"]
    for i in range(12):
        cut = FLOOR[m]+i*.025
        sample = [r for r in rows if r[model]["confidence"]>=cut]
        cov = len(sample)/len(rows)
        if len(sample)<25 or cov<.20:
            continue
        lift = metric(sample,model)["accuracy"]-baseline
        if lift>=.01:
            choices.append((lift*sqrt(cov),-cut))
    return -max(choices)[1] if choices else None


def harmful(rows,model):
    sub = [r for r in rows if r["would"]]
    if len(sub)<20 or len(rows)<60:
        return False
    return metric(sub,model)["accuracy"]+.03<metric(rows,model)["accuracy"]


def rollback(rows):
    if len(rows)<100 or len({r["day"] for r in rows})<8:
        return False
    x,y = metric(rows,"RC8"),metric(rows,"Package3")
    return x["loss"]>=y["loss"]+.03 or x["accuracy"]+.05<=y["accuracy"]


def recent(rows,day,n):
    end = date.fromisoformat(day)
    start = str(end-timedelta(days=n))
    return [r for r in rows if start<=r["day"]<day]


def rules(past,paired7,prod,day,corner_cut):
    out = {}
    for m in LABELS:
        def pool(rows):
            return [r for r in recent(rows,day,90) if r["market"]==m]
        live,seven,base = pool(past),pool(paired7),pool(prod)
        own = len(live)>=80
        cutoff = fit_cut(live if own else base,m,"RC8" if own else "Package3")
        if m==CORNER:
            cutoff = max(cutoff,corner_cut) if cutoff is not None and corner_cut is not None else None
        stop = rollback(live)
        w = weights(seven)
        special = [r for r in live if r.get("special_loss") is not None]
        enable = (len(special)>=100 and len({r["day"] for r in special})>=8 and
                  mean(r["special_loss"] for r in special)+.01<mean(r["blend_loss"] for r in special))
        out[m] = dict(weights=w,cut=cutoff,support=len(live),paired7=len(seven),rollback=stop,
                      specialist=bool(enable and not stop),blocked=harmful(live,"RC8"),
                      threshold_source="RC8" if own else "Package3")
    return out


def mix(models,policy,expert,draw_cut):
    blend,trial,expert_q = {},{},{}
    for m,labels in LABELS.items():
        w = policy[m]["weights"]
        blend[m] = {label:sum(w[k]*models[k][m][label] for k in BASE) for label in labels}
    blend = coherent(blend)
    expert_q["HTFT"] = normalize_ht(expert["ht"],blend["1X2"])
    over = min(expert["corner"],blend["CORNER 9.5"]["over"])
    expert_q[CORNER] = dict(over=over,under=1-over)
    for m,p in blend.items():
        if policy[m]["specialist"] and m in expert_q:
            trial[m] = {k:.7*v+.3*expert_q[m][k] for k,v in p.items()}
        else:
            trial[m] = p
    candidate = coherent(trial)
    # Rolling back a linked family also restores its dependent markets.
    final = dict(candidate)
    restored = set()
    for family in (("1X2","HTFT"),("BTTS","OU 1.5","OU 2.5","OU 3.5"),
                   ("CORNER 8.5","CORNER 9.5","CORNER 10.5")):
        if any(policy[m]["rollback"] for m in family):
            for m in family:
                restored.add(m)
                final[m] = models["Package3"][m]
    choices = {}
    for m,p in final.items():
        rule = policy[m]
        label = best(p)
        agree = len({best(models[k][m]) for k in BASE})==1
        would = rule["cut"] is not None and p[label]>=rule["cut"]
        reason = ("geri dönüş" if m in restored else "filtre kaybı" if rule["blocked"] else
                  "yetersiz kanıt" if rule["cut"] is None else "eşik" if not would else "")
        choices[m] = dict(pick="PAS" if reason else label,agree=agree,would=would,
                          confidence=p[label],cut=rule["cut"],reason=reason,
                          high=bool(not reason and agree and p[label]>=.70))
    selected = [m for m,c in choices.items() if not c["reason"]]
    priority = max(selected,key=lambda m:choices[m]["confidence"]) if selected else None
    families = Counter("korner" if m.startswith("CORNER") else "skor" for m in selected)
    overlap = sum(n*(n-1)//2 for n in families.values())
    return dict(overlap=overlap,models={**models,"RC8":candidate},blend=blend,special=expert_q,final=final,
                choices=choices,priority=priority,exposure=len(selected),draw=expert["draw"],
                signal=draw_cut is not None and expert["draw"]>=draw_cut)


def settle(row,outcomes):
    f = row["fixture"]
    group = []
    for m,y in outcomes.items():
        c = row["choices"][m]
        rec = result(f["date"],f["league_code"],m,y,row["models"])
        p = row["models"]["Package3"]["1X2"]
        fav = "ev" if p["1"]>p["2"] else "deplasman" if p["1"]<p["2"] else "eşit"
        team = f["home"]+" – "+f["away"]
        rec.update(match=team,favorite=fav,agree=c["agree"],selected=c["pick"]!="PAS",
                   high=c["high"],priority=m==row["priority"],exposure=row["exposure"],
                   would=c["would"] and c["reason"]!="geri dönüş",
                   blend_loss=-log(max(1e-12,row["blend"][m][y])),
                   special_loss=-log(max(1e-12,row["special"][m][y])) if m in row["special"] else None)
        group.append(rec)
    return group


def risk_notes(rows):
    errors=[]
    for r in rows:
        if not r["high"] or r["RC8"]["hit"]:
            continue
        flags = ["üç model aynı yönde yanıldı"]
        if r["exposure"]>1:
            flags.append("aynı maçta çoklu seçim")
        if r["market"]=="1X2" and r["actual"]=="X":
            flags.append("beraberlik kaçtı")
        m=r["market"]
        peers=[a for a in rows if a["market"]==m and a["day"]<r["day"] and a["high"]]
        if len(peers)>=30 and mean(a["RC8"]["confidence"]-a["RC8"]["hit"] for a in peers)>.05:
            flags.append("geçmişte aşırı güven")
        errors.append(dict(day=r["day"],match=r["match"],market=m,pick=r["RC8"]["pick"],
                           actual=r["actual"],confidence=r["RC8"]["confidence"],flags=" / ".join(flags)))
    return errors


def rank(rows,keys):
    groups=defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    out=[]
    for values,group in sorted(groups.items()):
        values=dict(zip(keys,values))
        scored=sorted([(metric(group,k)["loss"],k) for k in MODELS])
        for i,(cost,k) in enumerate(scored,1):
            out.append(dict(**values,model=k,rank=1+sum(v<cost for v,_ in scored),**metric(group,k)))
    return out


def analyses(rows,day,policy):
    bands=[]
    for period in (30,60,90):
        sample=recent(rows,day,period)
        for name,part in [("tümü",sample)]+[(a,[r for r in sample if r[a]]) for a in ("agree","selected","priority","high")]:
            for k in MODELS:
                bands.append(dict(days=period,group=name,model=k,**metric(part,k)))
    for r in rows:
        dt=date.fromisoformat(r["day"])
        r["week"]=str(dt-timedelta(days=dt.weekday()))
    comparisons=[]
    for m in LABELS:
        sample=[r for r in rows if r["market"]==m and r["day"]<day]
        a=paired(sample,"RC8")
        b,c=metric(sample,"RC8"),metric(sample,"Package3")
        recommend=bool(b["n"]>=300 and a["weeks"]>=8 and a["delta_lo"]>0 and a["p"]<.05/9
                       and b["loss"]<c["loss"] and not policy[m]["rollback"] and not policy[m]["blocked"])
        comparisons.append(dict(market=m,**a,**b,recommend=recommend))
    weekly=rank(rows,["week"])
    for r in weekly:
        prev=str(date.fromisoformat(r["week"])-timedelta(days=7))
        old=next((x for x in weekly if x["week"]==prev and x["model"]==r["model"]),None)
        r["change"]=r["accuracy"]-old["accuracy"] if old else None
    groups=defaultdict(list)
    for r in rows:
        if r["selected"]:
            groups[r["day"],r["league"],r["match"]].append(r)
    multiple=[g for g in groups.values() if len(g)>1]
    risk=dict(multi=len(multiple),multi_loss=sum(sum(1-x["RC8"]["hit"] for x in group)>=2 for group in multiple))
    return dict(risk=risk,matrix=rank(rows,["league","market"]),favorites=rank([r for r in rows if r["market"]=="1X2"],["favorite"]),
                weekly=weekly,rolling=bands,validation=comparisons,errors=risk_notes(rows))
