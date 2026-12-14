"""V3.8.7: past-only corner distribution experiments, not production."""
import argparse,csv,json,math,html
from collections import defaultdict,Counter
from itertools import groupby
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
import markets,corners,chronological,half_optimization
LINES=corners.LINES

def valid(m):
    return corners.valid(m) and all(float(m[k]).is_integer() for k in ('hc','ac'))

def fit(past,day,half,nb=False):
    teams=sorted({m[k] for m in past for k in ('home','away')}); idx={t:i for i,t in enumerate(teams)}; n=len(teams)
    h=np.array([idx[m['home']] for m in past]); a=np.array([idx[m['away']] for m in past]); at=np.r_[h,a]; df=np.r_[a,h]+n; role=np.repeat([0,1],len(past)); y=np.array([m['hc'] for m in past]+[m['ac'] for m in past]); w=np.tile([2**(-(day-m['date']).days/half) for m in past],2)
    # Fixed dispersion from weighted training counts, not fitted on test outcomes.
    mu=np.average(y,weights=w); alpha=max(0.,min(.5,(np.average((y-mu)**2,weights=w)-mu)/max(mu**2,1e-9))) if nb else 0.
    def objective(b):
        eta=b[at]+b[df]+b[2*n+role]; mean=np.exp(eta); residual=w*(mean-y)/(1+alpha*mean)
        loss=(mean-y*eta) if alpha<1e-8 else ((y+1/alpha)*np.log1p(alpha*mean)-y*eta)
        grad=np.bincount(at,weights=residual,minlength=2*n)+np.bincount(df,weights=residual,minlength=2*n)+8*b[:2*n]
        return np.sum(w*loss)+4*np.dot(b[:2*n],b[:2*n]),np.r_[grad,np.bincount(role,weights=residual,minlength=2)]
    b=np.r_[np.zeros(2*n),np.log([max(.1,np.average(y[:len(past)],weights=w[:len(past)])),max(.1,np.average(y[len(past):],weights=w[len(past):]))])]; res=minimize(objective,b,jac=True,method='L-BFGS-B',bounds=[(-2,2)]*(2*n)+[(-2,3)]*2)
    if not res.success:raise RuntimeError(str(res.message))
    return idx,res.x

def rates(f,m):
    idx,b=f;n=len(idx)
    def r(t,o,i):return float(np.clip(math.exp(b[2*n+i]+(b[idx[t]] if t in idx else 0)+(b[n+idx[o]] if o in idx else 0)),.1,15))
    return r(m['home'],m['away'],0),r(m['away'],m['home'],1)

def probs(mu,alpha=0):return tuple(corners.over(sum(mu),l,alpha) for l in LINES)
def ll(p,y):return -math.log(max(1e-15,p if y else 1-p))
def cal(p,t):
    p=min(1-1e-12,max(1e-12,p));return 1/(1+math.exp(-math.log(p/(1-p))/t))
def score(p,y):return sum(ll(v,z) for v,z in zip(p,y))/3

def run(cfg):
    rows=[]; details=[]; selections=[]; coverage=[]
    for lg in cfg['leagues']:
        code=lg['code']; raw=markets.load_history('data',code); unique={};bad=set()
        for m in raw:
            if not chronological.valid(m):continue
            k=(m['date'],m['home'],m['away'])
            if k in unique and unique[k]!=m:bad.add(k)
            unique[k]=m
        past=[];allpast=[];month=None;dev=defaultdict(list);calset=[];winner=None;t=None;acc=defaultdict(list);counts=Counter();eligible=Counter()
        for day,g in groupby(sorted((m for k,m in unique.items() if k not in bad),key=lambda m:m['date']),key=lambda m:m['date']):
            batch=list(g)
            for m in batch:
                s=m['season']
                if s not in chronological.SEASONS:continue
                eligible[s]+=1
                if not valid(m) or len(past)<100:continue
                h=markets._team_rates(allpast,m['home'],'home');a=markets._team_rates(allpast,m['away'],'away')
                if min(len(h[k]) for k in ('cf','ca'))<5 or min(len(a[k]) for k in ('cf','ca'))<5:continue
                ref=(max(1,min(9,(np.mean(h['cf'])+np.mean(a['ca']))/2)),max(1,min(8,(np.mean(a['cf'])+np.mean(h['ca']))/2)))
                if month!=(day.year,day.month):
                    month=(day.year,day.month);f=corners.fit(past,day); fits={(d,nb):fit(past,day,d,nb) for d in (90,180,365) for nb in (False,True)}
                    if f is None:raise RuntimeError('Insufficient weighted history')
                    alpha=f[2]; weights=np.array([2**(-(day-x['date']).days/365) for x in past]); totals=np.array([x['hc']+x['ac'] for x in past]); empirical=tuple(float(np.average(totals>l,weights=weights)) for l in LINES); em=tuple(float(np.average([x[k] for x in past],weights=weights)) for k in ('hc','ac'))
                p={'Poisson reference':(probs(ref),ref),'NB same mean':(probs(ref,alpha),ref),'Empirical':(empirical,em)}
                for (d,nb),fitted in fits.items():
                    mu=rates(fitted,m);p[f'Ridge {"NB" if nb else "Poisson"} {d}']=(probs(mu,alpha if nb else 0),mu)
                q,mu=p['Ridge NB 365'];p['Hybrid']=(tuple((x+y)/2 for x,y in zip(q,empirical)),tuple((x+y)/2 for x,y in zip(mu,em)))
                actual=m['hc']+m['ac'];y=tuple(int(actual>l) for l in LINES)
                if s=='2425':
                    for n,(v,_) in p.items():dev[n].append(score(v,y))
                else:
                    if winner is None:winner=min(dev,key=lambda n:np.mean(dev[n])) if len(dev['Poisson reference'])>=100 else 'Poisson reference'
                    p['Locked']=p[winner]
                    if s=='2526':calset.append((p[winner][0],y))
                    if s=='2627':
                        if t is None:t=min((1.,.85,1.15,1.3,1.5),key=lambda t:sum(score(tuple(cal(x,t) for x in v),z) for v,z in calset)) if len(calset)>=100 else 1.
                        v,mu=p[winner];p['Calibrated Locked']=(tuple(cal(x,t) for x in v),mu)
                counts[s]+=1
                for n,(v,mu) in p.items():
                    assert 1>=v[0]>=v[1]>=v[2]>=0
                    for l,z,b in zip(LINES,y,v):acc[s,n,l].append((b,z,sum(mu),actual))
                    details.append(dict(league=code,season=s,date=str(day),home=m['home'],away=m['away'],model=n,actual_home=m['hc'],actual_away=m['ac'],expected_home=mu[0],expected_away=mu[1],p_over_8_5=v[0],p_over_9_5=v[1],p_over_10_5=v[2]))
            allpast.extend(batch);past.extend(m for m in batch if valid(m))
        for (s,n,l),vs in sorted(acc.items()):
            N=len(vs);bins=[[(p,y) for p,y,_,_ in vs if min(9,int(p*10))==i] for i in range(10)]
            rows.append(dict(league=code,season=s,model=n,line=l,n=N,accuracy=sum((p>=.5)==bool(y) for p,y,_,_ in vs)/N,brier=sum((p-y)**2 for p,y,_,_ in vs)/N,log_loss=sum(ll(p,y) for p,y,_,_ in vs)/N,ece=sum(abs(sum(p-y for p,y in b)) for b in bins)/N,mean_absolute_error=sum(abs(mu-a) for _,_,mu,a in vs)/N))
        selections.append(dict(league=code,model=winner,selection_n=len(dev['Poisson reference']),calibration_n=len(calset),temperature=t));coverage.append(dict(league=code,loaded=len(raw),valid_corners=len(past),conflicts=len(bad),eligible=dict(eligible),tested=dict(counts)));print(code,dict(counts),flush=True)
    return rows,details,selections,coverage

def render(rows,details,selections,coverage):
    Path('docs').mkdir(exist_ok=True)
    half_optimization.write('corner-optimization.csv',rows);half_optimization.write('corner-optimization-matches.csv',details)
    Path('docs/corner-optimization-selection.json').write_text(json.dumps(dict(selection=selections,coverage=coverage),indent=2),encoding='utf-8')
    s='<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.7 Korner optimizasyonu</h1><p>Gerçek tam maç kornerleri; 2024/25 seçim, 2025/26 kalibrasyon, 2026/27 izleme. Üretim değişmedi. Kalibre modelin beklenen sayıları kalibrasyon öncesidir.</p>'
    for name in ('corner-optimization.csv','corner-optimization-matches.csv','corner-optimization-selection.json'):s+=f'<p><a href="{name}">{name}</a></p>'
    s+='<div id="filters"></div><div style="overflow:auto"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in rows[0])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{v:.5f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>' for r in rows)+'</tbody></table></div><script>const r=[...document.querySelectorAll("tbody tr")],a=[];for(let i=0;i<4;i++){let s=document.createElement("select");s.add(new Option("Tümü",""));for(let v of [...new Set(r.map(x=>x.cells[i].textContent))].sort())s.add(new Option(v,v));a.push(s);document.querySelector("#filters").append(s);s.onchange=()=>r.forEach(x=>x.hidden=!a.every((q,j)=>!q.value||q.value===x.cells[j].textContent));}</script>'
    Path('docs/corner-optimization.html').write_text(s,encoding='utf-8')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--league');a=ap.parse_args();cfg=json.loads(Path('config.json').read_text());cfg['leagues']=[l for l in cfg['leagues'] if not a.league or l['code']==a.league];render(*run(cfg))
