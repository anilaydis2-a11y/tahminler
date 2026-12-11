"""Experimental chronological HTFT comparison; no production changes."""
import csv, json, math, html
from collections import defaultdict
from pathlib import Path
import markets

LABELS=[a+'/'+b for a in '1X2' for b in '1X2']
def result(d): return '1' if d>0 else '2' if d<0 else 'X'
def diff(h,a):
    out=defaultdict(float)
    for i,x in enumerate(markets._poisson(h,12)):
        for j,y in enumerate(markets._poisson(a,12)): out[i-j]+=x*y
    return out

def joint(rates, factors=None):
    out=dict.fromkeys(LABELS,0.)
    for d,p in diff(*rates[0]).items():
        s=result(d); f=(factors or {}).get(s,(1.,1.))
        for e,q in diff(rates[1][0]*f[0],rates[1][1]*f[1]).items(): out[s+'/'+result(d+e)]+=p*q
    total=sum(out.values()); return {k:v/total for k,v in out.items()}

def fit(past,day):
    # Exponential decay, 365-day half life; shrink venue rates toward league.
    rows=[(m,2**(-(day-m['date']).days/365)) for m in past if m['date']<day and 0<=m['hh']<=m['hg'] and 0<=m['ah']<=m['ag']]
    if not rows:return None
    sums=[0.]*4; n=0.; teams=defaultdict(lambda:[0.,0.,0.,0.,0.]); states=defaultdict(lambda:[0.,0.,0.])
    for m,w in rows:
        g=[m['hh'],m['ah'],m['hg']-m['hh'],m['ag']-m['ah']]; n+=w
        for i,v in enumerate(g):sums[i]+=w*v
        for key in [('h',m['home']),('a',m['away'])]:
            t=teams[key];t[4]+=w
            for i,v in enumerate(g):t[i]+=w*v
        t=states[result(g[0]-g[1])];t[0]+=w*g[2];t[1]+=w*g[3];t[2]+=w
    avg=[max(.05,x/n) for x in sums]
    factors={s:tuple(max(.65,min(1.5,(t[i]+30*avg[i+2])/(t[2]+30)/avg[i+2])) for i in range(2)) for s,t in states.items()}
    return avg,teams,factors

def rates(fitted,m):
    avg,teams,_=fitted; h=teams.get(('h',m['home']),[0.]*5); a=teams.get(('a',m['away']),[0.]*5)
    return [tuple(max(.03,min(4.,((h[i]+8*avg[i])/(h[4]+8))*((a[i]+8*avg[i])/(a[4]+8))/avg[i])) for i in pair) for pair in ((0,1),(2,3))]

def run(cfg,data='data'):
    rows=[]; detail=[]
    for lg in cfg['leagues']:
        code=lg['code']; past=[]; pending=[]; day=None; fitted=None; month=None; acc=defaultdict(list)
        for m in markets.load_history(data,code):
            d=m['date']
            if d!=day:past.extend(pending);pending=[];day=d
            if not (0<=m['hh']<=m['hg'] and 0<=m['ah']<=m['ag']):continue
            pending.append(m)
            if m['season'] not in ('2425','2526','2627'):continue
            if (d.year,d.month)!=month:month=(d.year,d.month);fitted=fit(past,d)
            base=markets._team_lambdas(past,m['home'],m['away'])
            if base is None or fitted is None:continue
            h,a=base[:2]; r=rates(fitted,m); y=result(m['hh']-m['ah'])+'/'+result(m['hg']-m['ag'])
            predictions={'Poisson 43%':joint([(h*.43,a*.43),(h*.57,a*.57)]),'Half rates':joint(r),'Conditional':joint(r,fitted[2])}
            for name,p in predictions.items():
                loss=-math.log(max(1e-15,p[y])); brier=sum((v-(k==y))**2 for k,v in p.items()); acc[(m['season'],name)].append((loss,brier,max(p,key=p.get)==y))
                detail.append(dict(league=code,season=m['season'],date=str(d),home=m['home'],away=m['away'],model=name,actual=y,**p))
        for (season,name),v in sorted(acc.items()):
            n=len(v);rows.append(dict(league=code,season=season,model=name,n=n,log_loss=sum(x[0] for x in v)/n,brier=sum(x[1] for x in v)/n,accuracy=sum(x[2] for x in v)/n))
        print(code,len(past),flush=True)
    return rows,detail

def render(rows,detail):
    Path('docs').mkdir(exist_ok=True)
    for name,records,fields in [('htft.csv',rows,['league','season','model','n','log_loss','brier','accuracy']),('htft-matches.csv',detail,['league','season','date','home','away','model','actual']+LABELS)]:
        with open('docs/'+name,'w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(records)
    with open('docs/htft.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}</style><a href="index.html">Günlük rapor</a><h1>V3.4.1 HTFT deneysel test</h1><p>Aynı maçlar; aylık eğitim, yalnızca önceki günler. Üretim değişmedi. 2024/25 ve 2025/26 geliştirme, 2026/27 ileri dönem izleme (tam bağımsız değil).</p><a href="htft.csv">CSV indir</a> · <a href="htft-matches.csv">Maç bazında CSV</a><table><tr><th>Lig</th><th>Sezon</th><th>Model</th><th>N</th><th>Log Loss</th><th>Brier</th><th>İsabet</th></tr>')
        for r in rows:f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['league'],r['season'],r['model'],r['n'],f"{r['log_loss']:.5f}",f"{r['brier']:.5f}",f"{r['accuracy']:.1%}"])+'</tr>')
        f.write('</table>')
if __name__=='__main__':
    with open('config.json',encoding='utf-8') as f:cfg=json.load(f)
    render(*run(cfg))
