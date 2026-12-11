"""Experimental chronological corner count comparison; standard library only."""
import csv, json, math, html
from collections import defaultdict
from pathlib import Path
import markets

LINES=(8.5,9.5,10.5)
def valid(m):
    return all(isinstance(m.get(k),(int,float)) and math.isfinite(m[k]) and m[k]>=0 for k in ('hc','ac'))

def over(mu, line, alpha=0.):
    if alpha<=1e-8:
        p=math.exp(-mu)
    else:
        r=1/alpha; q=mu/(r+mu); p=math.exp(-r*math.log1p(mu/r))
    c=p
    for k in range(1,int(line)+1):
        p*=mu/k if alpha<=1e-8 else (k-1+r)*q/k
        c+=p
    return max(0.,min(1.,1-c))

def fit(past,day):
    sums=[0.,0.,0.,0.]; teams=defaultdict(lambda:[0.,0.,0.]); n=0.
    for m in past:
        w=2**(-(day-m['date']).days/365); h,a=m['hc'],m['ac']; n+=w
        for i,x in enumerate((h,a,(h+a)**2,h+a)):sums[i]+=w*x
        for key in [('h',m['home']),('a',m['away'])]:
            t=teams[key];t[0]+=w*h;t[1]+=w*a;t[2]+=w
    if n<50:return None
    h,a=sums[0]/n,sums[1]/n; mu=h+a
    if min(h,a)<=0:return None
    var=max(0.,sums[2]/n-mu**2)
    alpha=max(0.,min(1.,(var-mu)/mu**2))
    return h,a,alpha,teams

def weighted_mean(f,m):
    h,a,alpha,teams=f; x=teams.get(('h',m['home']),[0.]*3); y=teams.get(('a',m['away']),[0.]*3)
    return sum(max(1.,min(cap,((x[i]+8*avg)/(x[2]+8))*((y[i]+8*avg)/(y[2]+8))/avg)) for i,avg,cap in [(0,h,9.),(1,a,8.)])

def run(cfg,data='data'):
    rows=[]; detail=[]
    for lg in cfg['leagues']:
        code=lg['code']; past=[]; pending=[]; day=None; month=None; fitted=None; acc=defaultdict(lambda:[0,0.,0.,0]); scorepast=[]; scorepending=[]
        for m in markets.load_history(data,code):
            d=m['date']
            if d!=day:past.extend(pending);pending=[];scorepast.extend(scorepending);scorepending=[];day=d
            scorepending.append(m)
            if not valid(m):continue
            pending.append(m)
            if m['season'] not in ('2425','2526','2627'):continue
            if (d.year,d.month)!=month:month=(d.year,d.month);fitted=fit(past,d)
            if fitted is None:continue
            # Exact reference corner mean, using last 12 venue matches with valid counts.
            # Caller retains all score rows separately below to preserve missing-count semantics.
            # reference uses all prior score rows, including missing corner counts
            h=markets._team_rates(scorepast,m['home'],'home'); a=markets._team_rates(scorepast,m['away'],'away')
            if min(len(h['cf']),len(h['ca']),len(a['cf']),len(a['ca']))<5:continue
            mu=max(1.,min(9.,(markets._mean(h['cf'],5.4)+markets._mean(a['ca'],5.4))/2))+max(1.,min(8.,(markets._mean(a['cf'],4.4)+markets._mean(h['ca'],4.4))/2))
            wm=weighted_mean(fitted,m); alpha=fitted[2]; actual=m['hc']+m['ac']
            for name,mean,disp in [('Poisson reference',mu,0.),('NB same mean',mu,alpha),('Weighted Poisson',wm,0.),('Weighted NB',wm,alpha)]:
                for line in LINES:
                    p=over(mean,line,disp); y=int(actual>line); z=min(1-1e-15,max(1e-15,p)); loss=-math.log(z if y else 1-z); b=(p-y)**2
                    k=(m['season'],name,line); t=acc[k];t[0]+=1;t[1]+=loss;t[2]+=b;t[3]+=int((p>=.5)==bool(y))
                    detail.append(dict(league=code,season=m['season'],date=str(d),home=m['home'],away=m['away'],model=name,line=line,actual=actual,mean=mean,alpha=disp,p_over=p))
        for (season,name,line),(n,ll,b,hit) in sorted(acc.items()):rows.append(dict(league=code,season=season,model=name,line=line,n=n,log_loss=ll/n,brier=b/n,accuracy=hit/n))
        print(code, len(past),flush=True)
    return rows,detail

def render(rows,detail):
    Path('docs').mkdir(exist_ok=True)
    fields=['league','season','model','line','n','log_loss','brier','accuracy']
    for name,records,keys in [('corners.csv',rows,fields),('corners-matches.csv',detail,['league','season','date','home','away','model','line','actual','mean','alpha','p_over'])]:
        with open('docs/'+name,'w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(records)
    with open('docs/corners.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}</style><a href="index.html">Günlük rapor</a><h1>V3.4.2 Korner model testi</h1><p>Aynı maçlar, yalnızca geçmiş günler. Brier: ikili olay için tek olasılık karesi. Üretim değişmedi.</p><a href="corners.csv">CSV indir</a> · <a href="corners-matches.csv">Maç bazında CSV</a><table><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr>')
        for r in rows:f.write('<tr>'+''.join('<td>'+html.escape(str(round(r[k],5) if isinstance(r[k],float) else r[k]))+'</td>' for k in fields)+'</tr>')
        f.write('</table>')
if __name__=='__main__':
    with open('config.json',encoding='utf-8') as f:cfg=json.load(f)
    render(*run(cfg))
