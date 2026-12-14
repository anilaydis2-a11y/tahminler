"""V3.8.6 experimental HTFT, real half scores only, day-blocked."""
import csv,json,math,html,argparse
from collections import defaultdict,Counter
from itertools import groupby
from pathlib import Path
import markets,htft,chronological,attack_defence
L=htft.LABELS

def write(name,rows):
    if not rows: raise RuntimeError('Empty '+name)
    with open('docs/'+name,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def loss(p,y):return -math.log(max(1e-15,p[y]))
def blend(p,q):return {k:(p[k]+q[k])/2 for k in L}
def temp(p,t):
    q={k:max(1e-15,v)**(1/t) for k,v in p.items()};s=sum(q.values());return {k:v/s for k,v in q.items()}
def run(cfg):
    rows=[];details=[];classes=[];selection=[];coverage=[]
    for lg in cfg['leagues']:
        code=lg['code'];unique={};bad=set();raw=markets.load_history('data',code)
        for m in raw:
            if not chronological.valid(m):continue
            k=(m['date'],m['home'],m['away'])
            if k in unique and unique[k]!=m:bad.add(k)
            unique[k]=m
        past=[];month=None;dev=defaultdict(list);cal=[];winner=None;temperature=None;acc=defaultdict(list);freq=Counter();counts=Counter()
        for day,g in groupby(sorted((m for k,m in unique.items() if k not in bad),key=lambda m:m['date']),key=lambda m:m['date']):
            batch=list(g)
            for m in batch:
                s=m['season']
                if s not in chronological.SEASONS or len(past)<100:continue
                if month!=(day.year,day.month):
                    month=(day.year,day.month);f=htft.fit(past,day)
                    halves=[[dict(x,hg=x['hh'],ag=x['ah']) for x in past],[dict(x,hg=x['hg']-x['hh'],ag=x['ag']-x['ah']) for x in past]]
                    fits={h:[attack_defence.fit_model(x,day,h,8.,False) for x in halves] for h in (90,180,365)}
                y=htft.result(m['hh']-m['ah'])+'/'+htft.result(m['hg']-m['ag']);r=htft.rates(f,m)
                p={'Half Rates':htft.joint(r),'Conditional Half':htft.joint(r,f[2])}
                for h,fs in fits.items():
                    rr=[attack_defence.lambdas(x,m) for x in fs];p[f'Half Ridge {h}']=htft.joint(rr);p[f'Conditional Ridge {h}']=htft.joint(rr,f[2])
                # Empirical joint transition distribution, smoothed by reference.
                p['Transition']= {k:(freq[k]+30*p['Conditional Half'][k])/(sum(freq.values())+30) for k in L}
                p['Hybrid']=blend(p['Conditional Ridge 365'],p['Transition'])
                if s=='2425':
                    for n,v in p.items():dev[n].append(loss(v,y))
                else:
                    if winner is None:
                        winner=min(dev,key=lambda n:sum(dev[n])/len(dev[n])) if len(dev['Half Rates'])>=100 else 'Half Rates'
                    p['Locked']=p[winner]
                    if s=='2526':cal.append((p['Locked'],y))
                    if s=='2627':
                        if temperature is None:temperature=min((.7,.85,1.,1.15,1.3,1.5),key=lambda t:sum(loss(temp(v,t),z) for v,z in cal)) if len(cal)>=100 else 1.
                        p['Calibrated Locked']=temp(p['Locked'],temperature)
                counts[s]+=1
                for n,v in p.items():
                    assert set(v)==set(L) and min(v.values())>=0 and abs(sum(v.values())-1)<1e-8
                    acc[s,n].append((v,y))
                    if n in ('Half Rates','Conditional Half','Locked','Calibrated Locked'):details.append(dict(league=code,season=s,date=str(day),home=m['home'],away=m['away'],model=n,actual=y,**v))
            for m in batch:
                past.append(m);freq[htft.result(m['hh']-m['ah'])+'/'+htft.result(m['hg']-m['ag'])]+=1
        for (s,n),vs in sorted(acc.items()):
            N=len(vs);rows.append(dict(league=code,season=s,model=n,n=N,accuracy=sum(max(p,key=p.get)==y for p,y in vs)/N,brier=sum(sum((p[k]-(k==y))**2 for k in L) for p,y in vs)/N,log_loss=sum(loss(p,y) for p,y in vs)/N))
            for k in L:
                tp=sum(max(p,key=p.get)==k and y==k for p,y in vs);pred=sum(max(p,key=p.get)==k for p,y in vs);actual=sum(y==k for p,y in vs)
                classes.append(dict(league=code,season=s,model=n,outcome=k,n=N,actual=actual,predicted=pred,mean_probability=sum(p[k] for p,y in vs)/N,brier=sum((p[k]-(y==k))**2 for p,y in vs)/N,log_loss=sum(-math.log(max(1e-15,p[k] if y==k else 1-p[k])) for p,y in vs)/N,precision=tp/pred if pred else '',recall=tp/actual if actual else ''))
        selection.append(dict(league=code,model=winner,selection_n=len(dev['Half Rates']),temperature=temperature,calibration_n=len(cal)))
        coverage.append(dict(league=code,loaded=len(raw),valid=len(past),conflicts=len(bad),tested=dict(counts)));print(code,dict(counts),flush=True)
    return rows,details,classes,selection,coverage

def render(rows,details,classes,selection,coverage):
    Path('docs').mkdir(exist_ok=True)
    for name,data in [('half-optimization.csv',rows),('half-optimization-matches.csv',details),('half-optimization-classes.csv',classes)]:write(name,data)
    Path('docs/half-optimization-selection.json').write_text(json.dumps(dict(selection=selection,coverage=coverage),indent=2),encoding='utf-8')
    fields=list(rows[0]);s='<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.6 İlk yarı optimizasyonu</h1><p>Gerçek devre skorları; 2024/25 seçim, 2025/26 kalibrasyon, 2026/27 izleme. Üretim değişmedi.</p>'
    for name in ('half-optimization.csv','half-optimization-matches.csv','half-optimization-classes.csv','half-optimization-selection.json'):s+=f'<p><a href="{name}">{name}</a></p>'
    s+='<div id="filters"></div><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{v:.5f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>' for r in rows)+'</tbody></table><script>const r=[...document.querySelectorAll("tbody tr")],a=[];for(let i=0;i<3;i++){let s=document.createElement("select");s.add(new Option("Tümü",""));for(let v of [...new Set(r.map(x=>x.cells[i].textContent))].sort())s.add(new Option(v,v));a.push(s);document.querySelector("#filters").append(s);s.onchange=()=>r.forEach(x=>x.hidden=!a.every((q,j)=>!q.value||q.value===x.cells[j].textContent));}</script>'
    Path('docs/half-optimization.html').write_text(s,encoding='utf-8')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--league');a=ap.parse_args();cfg=json.loads(Path('config.json').read_text());cfg['leagues']=[l for l in cfg['leagues'] if not a.league or l['code']==a.league];render(*run(cfg))
