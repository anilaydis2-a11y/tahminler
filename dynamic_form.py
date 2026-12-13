"""V3.8.3 experimental venue-specific form; no production changes."""
import argparse,csv,html,json,math
from collections import defaultdict
from itertools import groupby
from pathlib import Path
import markets,advanced,evaluation,chronological

PARAMS=[('Yari omur '+str(n),n,None) for n in (15,30,60,90,120,180,365)]+[('Son '+str(n)+' saha maci',None,n) for n in (5,10,20)]

def rates(rows,day,half,limit,prior,keys):
    rows=rows[-limit:] if limit else rows
    weights=[2**(-(day-m['date']).days/half) if half else 1. for m in rows]
    return [(sum(w*m[k] for w,m in zip(weights,rows))+4*p)/(sum(weights)+4) for k,p in zip(keys,prior)]

def probs(x,y,rho=0.):
    g=markets._score_grid(x,y); rho=max(-.99/max(x,y),min(.99/(x*y),rho))
    for k,f in {(0,0):1-x*y*rho,(0,1):1+x*rho,(1,0):1+y*rho,(1,1):1-rho}.items():g[k]*=f
    s=sum(g.values()); g={k:v/s for k,v in g.items()}
    out={'1X2':{k:sum(v for (i,j),v in g.items() if evaluation.outcome(i,j)==k) for k in ('1','X','2')}}
    for line in (1.5,2.5,3.5):
        p=sum(v for (i,j),v in g.items() if i+j>line);out['OU '+str(line)]={'over':p,'under':1-p}
    p=sum(v for (i,j),v in g.items() if i and j);out['BTTS']={'yes':p,'no':1-p};return out

def run(cfg):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    for lg in cfg['leagues']:
        code=lg['code']; unique={}; conflicts=set()
        for m in markets.load_history('data',code):
            if not chronological.valid(m):continue
            k=(m['date'],m['home'],m['away'])
            if k in unique and unique[k]!=m:conflicts.add(k)
            unique[k]=m
        past=[]; home=defaultdict(list);away=defaultdict(list);month=None;fit=None;dev=defaultdict(lambda:defaultdict(lambda:[0,0.]));locked={};sh=sa=0.
        for day,group in groupby(sorted((m for k,m in unique.items() if k not in conflicts),key=lambda m:m['date']),key=lambda m:m['date']):
            batch=list(group)
            for m in batch:
                season=m['season'];h=home[m['home']];a=away[m['away']]
                if season not in chronological.SEASONS or min(len(h),len(a))<3:continue
                if month!=(day.year,day.month):month=(day.year,day.month);fit=advanced.fit(past,day)
                if not fit:continue
                lh,la=sh/len(past),sa/len(past);lh=max(.2,lh);la=max(.2,la)
                x,y,*_=markets._team_lambdas(past,m['home'],m['away']); candidates={'Poisson':probs(x,y)}
                dc=advanced.predict(fit,m);candidates['Dixon-Coles']=dc
                for name,half,limit in PARAMS:
                    hf,ha=rates(h,day,half,limit,(lh,la),('hg','ag'));af,aa=rates(a,day,half,limit,(la,lh),('ag','hg'))
                    x=max(.15,min(3.8,hf*aa/lh));y=max(.15,min(3.5,af*ha/la))
                    candidates['Poisson '+name]=probs(x,y);candidates['DC form '+name]=probs(x,y,fit[4])
                hg,ag=m['hg'],m['ag']; outcomes={'1X2':evaluation.outcome(hg,ag),'BTTS':'yes' if min(hg,ag)>0 else 'no',**{'OU '+str(l):'over' if hg+ag>l else 'under' for l in (1.5,2.5,3.5)}}
                for market,y in outcomes.items():
                    choices={name:p[market] for name,p in candidates.items() if market in p}
                    if season=='2425':
                        for name,p in choices.items():
                            z=dev[market][name];z[0]+=1;z[1]-=math.log(max(1e-15,p[y]))
                    else:
                        if market not in locked:
                            eligible=[(v[1]/v[0],name) for name,v in dev[market].items() if v[0]>=100];locked[market]=min(eligible)[1] if eligible else 'Poisson'
                        choices['Kilitli form secici']=choices[locked[market]]
                    for name,p in choices.items():evaluation.add(acc,(code,season,market,name),p,y)
            for m in batch:
                past.append(m);home[m['home']].append(m);away[m['away']].append(m);sh+=m['hg'];sa+=m['ag']
        print(code,len(past),flush=True)
    return [dict(league=k[0],season=k[1],market=k[2],model=k[3],n=a[0],accuracy=a[1]/a[0],brier=a[3]/a[0],log_loss=a[2]/a[0],ece=sum(abs(p-y) for _,p,y in a[4])/sum(b[0] for b in a[4])) for k,a in sorted(acc.items())]

def render(rows):
    if not rows:raise RuntimeError('No form rows')
    Path('docs').mkdir(exist_ok=True);fields=list(rows[0]);
    with open('docs/dynamic-form.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    esc=html.escape
    s='<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Dinamik takım formu</title><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}table{border-collapse:collapse}select{margin:5px;padding:8px}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.3 Dinamik takım formu</h1><p>2024/25 seçim; sonraki sezonlar ileri dönem izleme, bağımsız nihai test değil. Son N maç aynı saha rolündedir. DC form: form oranlarına geçmişten öğrenilen düşük skor düzeltmesi. 100 altı örneklem ön değerlendirme. Üretim değişmedi.</p><a href="dynamic-form.csv">CSV indir</a><div id="filters"></div><div style="overflow:auto"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr></thead><tbody>'
    s+=''.join('<tr>'+''.join('<td>'+esc(f'{r[k]:.5f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>' for r in rows)
    s+='''</tbody></table></div><script>const rows=[...document.querySelectorAll('tbody tr')],ss=[];for(let i=0;i<4;i++){let s=document.createElement('select');s.add(new Option(['Tüm ligler','Tüm sezonlar','Tüm bahisler','Tüm modeller'][i],''));for(const v of [...new Set(rows.map(r=>r.cells[i].textContent))].sort())s.add(new Option(v,v));document.querySelector('#filters').append(s);ss.push(s);s.onchange=()=>rows.forEach(r=>r.hidden=!ss.every((x,j)=>!x.value||x.value===r.cells[j].textContent));}</script></html>'''
    Path('docs/dynamic-form.html').write_text(s,encoding='utf-8')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--league');args=ap.parse_args();cfg=json.loads(Path('config.json').read_text());
    if args.league:cfg['leagues']=[l for l in cfg['leagues'] if l['code']==args.league]
    render(run(cfg))
