"""Experimental time-weighted, opponent-adjusted score model; baseline remains production."""
import math
from collections import defaultdict
import markets

def fit(history, day):
    rows=[(m,2**(-(day-m['date']).days/120)) for m in history if m['date']<day]
    if not rows:return None
    sw=sum(w for m,w in rows); h=sum(w*m['hg'] for m,w in rows)/sw; a=sum(w*m['ag'] for m,w in rows)/sw
    h=max(.2,h); a=max(.2,a); attack=defaultdict(lambda:1.); defence=defaultdict(lambda:1.)
    for _ in range(8):
        obs=defaultdict(float); exp=defaultdict(float)
        for m,w in rows:
            for t,o,g,b in [(m['home'],m['away'],m['hg'],h),(m['away'],m['home'],m['ag'],a)]:
                obs[t]+=w*g; exp[t]+=w*b*defence[o]
        attack=defaultdict(lambda:1.,{t:(obs[t]+5)/(exp[t]+5) for t in obs})
        obs=defaultdict(float); exp=defaultdict(float)
        for m,w in rows:
            for t,o,g,b in [(m['home'],m['away'],m['hg'],h),(m['away'],m['home'],m['ag'],a)]:
                obs[o]+=w*g; exp[o]+=w*b*attack[t]
        defence=defaultdict(lambda:1.,{t:(obs[t]+5)/(exp[t]+5) for t in obs})
    # Fit low-score correction by weighted likelihood on training data only.
    terms=[]
    for m,w in rows:
        x=h*attack[m['home']]*defence[m['away']]; y=a*attack[m['away']]*defence[m['home']]
        k={(0,0):-x*y,(0,1):x,(1,0):y,(1,1):-1}.get((m['hg'],m['ag']),0)
        if k:terms.append((k,w))
    rho=max([i/100 for i in range(-15,16) if all(1+k*i/100>0 for k,w in terms)],key=lambda r:sum(w*math.log1p(k*r) for k,w in terms))
    return h,a,attack,defence,rho

def predict(fit, fixture):
    h,a,att,df,rho=fit; t,o=fixture['home'],fixture['away']; x=max(.15,min(3.8,h*att[t]*df[o])); y=max(.15,min(3.5,a*att[o]*df[t])); rho=max(-.99/max(x,y),min(.99/(x*y),rho)); g=markets._score_grid(x,y)
    for k,f in {(0,0):1-x*y*rho,(0,1):1+x*rho,(1,0):1+y*rho,(1,1):1-rho}.items():g[k]*=f
    s=sum(g.values()); g={k:v/s for k,v in g.items()}; p={k:sum(v for (i,j),v in g.items() if ('1' if i>j else '2' if i<j else 'X')==k) for k in ['1','X','2']}; over=sum(v for (i,j),v in g.items() if i+j>2.5)
    return {'1X2':p,'OU 2.5':{'over':over,'under':1-over}}
