"""Day-blocked features for the RC5 shadow models."""
import csv
import hashlib
from collections import Counter, defaultdict, deque
from datetime import datetime
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from rc1 import CODES

TR = ZoneInfo("Europe/Istanbul")
UK = ZoneInfo("Europe/London")
TRAIN = ("2223","2324")
TUNE, TEST, LIVE = "2425","2526","2627"
SEASONS = (*TRAIN,TUNE,TEST,LIVE)


def read_history(before):
    rows, rejected, hashes = [], Counter(), {}
    seen = set()
    for season in SEASONS:
        for league in sorted(CODES):
            p = Path("data")/f"{league}_{season}.csv"
            hashes[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
            with p.open(encoding="utf-8-sig",newline="") as stream:
                for r in csv.DictReader(stream):
                    try:
                        t = datetime.strptime(r["Date"]+" "+r["Time"],"%d/%m/%Y %H:%M").replace(tzinfo=UK)
                        day = str(t.astimezone(TR).date())
                        if day>=before:
                            continue
                        h,a = r["HomeTeam"].strip(),r["AwayTeam"].strip()
                        y = tuple(int(r[k]) for k in ("FTHG","FTAG","HTHG","HTAG","HC","AC"))
                        if (not h or not a or h==a or league!=r["Div"] or min(y)<0 or
                                y[2]>y[0] or y[3]>y[1]):
                            raise ValueError()
                    except (ValueError,TypeError,KeyError,AttributeError):
                        rejected[season]+=1
                        continue
                    key = day,league,h,a
                    if key in seen:
                        raise ValueError(("Duplicate match",key))
                    seen.add(key)
                    rows.append((*key,season,y))
    if any(max(r[0] for r in rows if r[4]==s)>=min(r[0] for r in rows if r[4]==t)
           for s,t in zip(SEASONS,SEASONS[1:])):
        raise ValueError("Overlapping seasons")
    return rows,dict(rejected),hashes


def stats(y):
    h,a,b,c,u,v = y
    return np.array([h,a,b,c,u,v,h==a,h+a<=1,h+a,u+v,(u+v)**2],float)


PRIOR = np.array([1.48,1.18,.67,.53,5.3,4.5,.26,.25,2.66,9.8,109.])


class Window:
    def __init__(self,n):
        self.buf = deque(maxlen=n)
        self.total = np.zeros(len(PRIOR))

    def add(self,v):
        if len(self.buf)==self.buf.maxlen:
            self.total -= self.buf[0]
        self.buf.append(v)
        self.total += v

    def avg(self,base,strength):
        return (self.total+base*strength)/(len(self.buf)+strength)


def reverse(x):
    return x[[1,0,3,2,5,4,6,7,8,9,10]]


def features(history,fixtures):
    """Each row contains (Istanbul day, code, home, away, season, six outcomes or None)."""
    leagues = defaultdict(lambda:Window(380))
    teams = defaultdict(lambda:Window(30))
    recent = defaultdict(lambda:Window(6))
    venue = defaultdict(lambda:Window(18))
    out,dispersions,ordered = [],[],[]
    for _,block in groupby(sorted(history+fixtures,key=lambda r:r[:4]),key=lambda r:r[0]):
        batch = list(block)
        for r in batch:
            day,l,h,a,s,y = r
            lg = leagues[l].avg(PRIOR,60)
            neutral = (lg+reverse(lg))/2
            u,v = [teams[l,k].avg(neutral,8) for k in (h,a)]
            f,g = [recent[l,k].avg(neutral,5) for k in (h,a)]
            x = venue[l,h,0].avg(lg,10)
            z = venue[l,a,1].avg(reverse(lg),10)
            strength = (u[0]-u[1])-(v[0]-v[1])
            out.append(np.r_[lg[:10],u[:10],v[:10],f[:8],g[:8],x[:6],z[:6],
                             abs(strength),strength**2,abs(strength+.3),u[6]*v[6],
                             u[7]*v[7],u[0]*v[1],v[0]*u[1],u[4]*v[5],v[4]*u[5]])
            # Total-corner variance conditional on each side, pooled with league moments.
            def disp(t):
                return (t[10]-t[9]**2-t[9])/max(1,t[9]**2)
            dispersions.append(np.clip((disp(u)+disp(v)+disp(lg))/3,0,.25))
            ordered.append(r)
        for _,l,h,a,s,y in batch:
            if y is None:
                continue
            t = stats(y)
            leagues[l].add(t)
            for side,team,value in ((0,h,t),(1,a,reverse(t))):
                teams[l,team].add(value)
                recent[l,team].add(value)
                venue[l,team,side].add(value)
    return ordered,np.array(out),np.array(dispersions)
