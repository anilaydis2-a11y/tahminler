"""RC4 P0. Descriptive diagnostics on the immutable production archive."""
import json
import math
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from alternate_results import TR
from rc3_audit import read,write,rows
from result_coverage import atomic
import rc4_corners

D = Path("docs")
HT = [a+"/"+b for a in "1X2" for b in "1X2"]
CORNERS = ("8.5","9.5","10.5")
LABELS = {"1X2":list("1X2"),"HTFT":HT,"BTTS":["no","yes"],
          **{"OU "+k:["under","over"] for k in ("1.5","2.5","3.5")},
          **{"CORNER "+k:["under","over"] for k in CORNERS}}


def distributions(p):
    return {"1X2":p["1x2"],"HTFT":p["htft"],"BTTS":p["btts"],
            **{"OU "+k:v for k,v in p["ou"].items()},
            **{"CORNER "+k:{s:p["corners"][s+"_"+k.replace(".","_")] for s in ("over","under")} for k in CORNERS}}


def validate(m,q):
    if (set(q)!=set(LABELS[m]) or any(type(v) not in (int,float) or not 0<=v<=1 for v in q.values())
            or abs(sum(q.values())-1)>1e-6):
        raise ValueError("Invalid distribution "+m)


def collect():
    index = {}
    version = read(D/"production4-status.json")["model"]
    for path in sorted(Path("production4_archive").glob("*.json")):
        for x in read(path).values():
            f = x["fixture"]
            key = (f["date"],x["league"],f["home"],f["away"])
            kick = datetime.fromisoformat(f["date"]+"T"+f["time"]).replace(tzinfo=TR)
            cap = datetime.fromisoformat(x["captured_at"])
            if (key in index or not cap.tzinfo or cap>=kick or path.stem!=f["date"]
                    or x["model_version"]!=version):
                raise ValueError(("Invalid archive",key))
            index[key] = (x,distributions(x["prediction"]))
    seen = set()
    groups = defaultdict(list)
    matches = {}
    for r in rows(D/"realized-predictions.csv"):
        key = tuple(r[k] for k in ("date","league","home","away"))
        x,dist = index[key]
        m = r["market"]
        if ((key,m) in seen or r["version"]!=version or r["time"]!=x["fixture"]["time"]
                or x["captured_at"]!=r["captured_at"]):
            raise ValueError(("Report mismatch",key,m))
        seen.add((key,m))
        q = dist[m]
        validate(m,q)
        pick = r["prediction"]
        if abs(q[pick]-float(r["probability"]))>1e-8 or q[pick]!=max(q.values()):
            raise ValueError(("Choice mismatch",key,m))
        y = r["actual"]
        if y:
            if y not in q or r["status"]!=("Doğru" if pick==y else "Yanlış"):
                raise ValueError(("Invalid result",key,m))
            for lg in ("Tümü",r["league"]):
                groups[lg,m].append((q,pick,y))
        elif r["status"] in ("Doğru","Yanlış"):
            raise ValueError("Missing result")
        if m in ("HTFT","1X2"):
            row = matches.setdefault(key,dict(zip(("date","league","home","away"),key)))
            if m=="1X2":
                row.update(time=r["time"],p_draw=q["X"],draw_rank=1+sum(v>q["X"] for v in q.values()),
                           pick=pick,actual=y,captured_at=r["captured_at"])
            else:
                row.update(htft_pick=pick,htft_actual=y,**{z:q[z] for z in HT})
    if len(seen)!=len(index)*len(LABELS):
        raise ValueError("Incomplete archive coverage")
    for x in matches.values():
        if x["htft_actual"] and x["htft_actual"][-1]!=x["actual"]:
            raise ValueError("HTFT / 1X2 result mismatch")
    return groups,list(matches.values())


def category(batch,label):
    n = len(batch)
    ps = [q[label] for q,_,_ in batch]
    obs = [int(y==label) for _,_,y in batch]
    chosen = sum(p==label for _,p,_ in batch)
    hits = sum(p==y==label for _,p,y in batch)
    return dict(label=label,n=n,expected=sum(ps),observed=sum(obs),selected=chosen,hits=hits,
                precision=hits/chosen if chosen else None,recall=hits/sum(obs) if sum(obs) else None,
                mean_p=mean(ps),rate=mean(obs),brier=mean((p-y)**2 for p,y in zip(ps,obs)),
                second=sum(sum(v>q[label] for v in q.values())==1 for q,_,_ in batch),
                max_p=max(ps))


def draw_bins(batch):
    result = []
    for i in range(10):
        b = [(q["X"],int(y=="X")) for q,_,y in batch if min(9,int(q["X"]*10))==i]
        if b:
            result.append(dict(low=i/10,high=(i+1)/10,n=len(b),p=mean(x for x,y in b),
                               rate=mean(y for x,y in b),observed=sum(y for x,y in b)))
    return result


def direction(batch):
    n = len(batch)
    picks = Counter(p for _,p,y in batch)
    top,count = sorted(picks.items(),key=lambda v:(-v[1],v[0]))[0]
    values = [q[top] for q,_,_ in batch]
    margins = [sorted(q.values(),reverse=True)[:2] for q,_,_ in batch]
    actual = sum(y==top for _,_,y in batch)
    hits = sum(p==y for _,p,y in batch)
    return dict(n=n,top=top,count=count,share=count/n,distinct=len(picks),
                min_p=min(values),mean_p=mean(values),max_p=max(values),observed=actual,
                near=sum(a-b<=.05+1e-12 for a,b in margins),ties=sum(a==b for a,b in margins),
                margin=mean(a-b for a,b in margins),correct=hits,vs_fixed=(hits-actual)/n,
                concentration=count/n>=.95,counts=json.dumps(dict(picks),sort_keys=True))


def run():
    import rc4_page
    groups,games = collect()
    cats,dirs,bins = [],[],[]
    for (lg,m),batch in sorted(groups.items()):
        dirs.append(dict(league=lg,market=m,**direction(batch)))
        if m in ("1X2","HTFT"):
            for label in (["X"] if m=="1X2" else HT):
                cats.append(dict(league=lg,market=m,**category(batch,label)))
        if m=="1X2":
            bins.extend(dict(league=lg,**r) for r in draw_bins(batch))
    write(D/"rc4-categories.csv",cats,"league market label n expected observed selected hits precision recall mean_p rate brier second max_p")
    write(D/"rc4-directions.csv",dirs,"league market n top count share distinct min_p mean_p max_p observed near ties margin correct vs_fixed concentration counts")
    write(D/"rc4-draw-bins.csv",bins,"league low high n p rate observed")
    write(D/"rc4-matches.csv",games,"date time league home away captured_at p_draw draw_rank pick actual htft_pick htft_actual "+" ".join(HT))
    day = read(D/"production4-status.json")["date"]
    data = dict(date=day,version="v40-rc4-p0",promotion=False,categories=cats,directions=dirs,
                draw_bins=bins,today=sorted([x for x in games if x["date"]==day],key=lambda x:x["time"]),
                corners=rc4_corners.scan(),archives=len(games))
    atomic(D/"rc4-status.json",data)
    rc4_page.render(data)
    print("RC4 P0",len(games),"fixtures",len(data["corners"]),"corner discrepancies")


if __name__=="__main__":
    run()
