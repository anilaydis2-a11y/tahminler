"""Experimental ridge Poisson regression, monthly past-only fits and paired evaluation."""
import argparse,csv,json,math,html
from collections import defaultdict
from itertools import groupby,product
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
import markets,advanced,evaluation,chronological,dynamic_form,elo_model

PARAMS=list(product((90,180,365),(2.,8.,20.),(False,True)))
def fit_model(past,day,half,ridge,venue):
    teams=sorted({m[k] for m in past for k in ('home','away')}); idx={t:i for i,t in enumerate(teams)}; n=len(teams); blocks=2 if venue else 1
    h=np.array([idx[m['home']] for m in past]); a=np.array([idx[m['away']] for m in past]); role=np.repeat([0,1],len(past)); attack=np.r_[h,a]+(role*n if venue else 0); defence=np.r_[a,h]+(role*n if venue else 0)+n*blocks
    y=np.array([m['hg'] for m in past]+[m['ag'] for m in past]); w=np.tile([2**(-(day-m['date']).days/half) for m in past],2); size=2*n*blocks
    def objective(b):
        eta=b[attack]+b[defence]+b[size+role]; mu=np.exp(np.clip(eta,-20,20)); residual=w*(mu-y)
        grad=np.bincount(attack,weights=residual,minlength=size)+np.bincount(defence,weights=residual,minlength=size)+ridge*b[:size]
        return np.sum(w*(mu-y*eta))+.5*ridge*np.dot(b[:size],b[:size]),np.r_[grad,np.bincount(role,weights=residual,minlength=2)]
    result=minimize(objective,np.zeros(size+2),jac=True,method='L-BFGS-B',bounds=[(-3,3)]*size+[(-2,2)]*2,options={'maxiter':150,'ftol':1e-9})
    if not result.success: raise RuntimeError(str(result.message))
    return idx,result.x,venue

def lambdas(f,m):
    idx,b,venue=f;n=len(idx);blocks=2 if venue else 1;size=2*n*blocks
    def rate(t,o,r):
        offset=r*n if venue else 0
        return math.exp(b[size+r]+(b[idx[t]+offset] if t in idx else 0)+(b[n*blocks+idx[o]+offset] if o in idx else 0))
    return max(.15,min(3.8,rate(m['home'],m['away'],0))),max(.15,min(3.5,rate(m['away'],m['home'],1)))

def run(cfg):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]]); selections=[]
    Path('docs').mkdir(exist_ok=True)
    with open('docs/attack-defence-matches.csv','w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream);writer.writerow(['league','season','date','home','away','market','model','actual','probabilities','log_loss'])
        for lg in cfg['leagues']:
            code=lg['code']; unique={};bad=set()
            for m in markets.load_history('data',code):
                if not chronological.valid(m):continue
                k=(m['date'],m['home'],m['away'])
                if k in unique and unique[k]!=m:bad.add(k)
                unique[k]=m
            past=[];home=defaultdict(int);away=defaultdict(int);ratings=defaultdict(lambda:1500.);draws=0;prev=None;month=None;dev=defaultdict(lambda:defaultdict(lambda:[0,0.]));locked={}
            for day,group in groupby(sorted((m for k,m in unique.items() if k not in bad),key=lambda m:m['date']),key=lambda m:m['date']):
                batch=list(group);season=batch[0]['season'];delta=defaultdict(float)
                if prev is not None and prev!=season:
                    for t in ratings:ratings[t]=1500+.75*(ratings[t]-1500)
                prev=season
                for m in batch:
                    h,a=m['home'],m['away'];hg,ag=m['hg'],m['ag'];y=evaluation.outcome(hg,ag);e=elo_model.expected(ratings[h]-ratings[a]+60);d=20*({'1':1,'X':.5,'2':0}[y]-e)*min(2,1+math.log1p(abs(hg-ag))/2);delta[h]+=d;delta[a]-=d
                    if season not in chronological.SEASONS or min(home[h],away[a])<3:continue
                    if month!=(day.year,day.month):
                        month=(day.year,day.month);dc=advanced.fit(past,day);fits={p:fit_model(past,day,*p) for p in PARAMS}
                    x,z,*_=markets._team_lambdas(past,h,a);ref=dynamic_form.probs(x,z);bh,ba,att,df,rho=dc;dx=max(.15,min(3.8,bh*att[h]*df[a]));dy=max(.15,min(3.5,ba*att[a]*df[h]));base=dynamic_form.probs(dx,dy,rho);ep=elo_model.distribution(e,(draws+5)/(len(past)+20));candidates={'Poisson':ref,'Dixon-Coles':base,'DC + Elo':{'1X2':elo_model.blend(base['1X2'],ep)}}
                    for p,f in fits.items():
                        x,z=lambdas(f,m);name=f'Ridge H{p[0]} L{p[1]:g} '+('saha' if p[2] else 'ortak');candidates[name]=dynamic_form.probs(x,z);q=dynamic_form.probs(x,z,rho);candidates[name+' DC']=q;candidates[name+' DC + Elo']={'1X2':elo_model.blend(q['1X2'],ep)}
                    outcomes={'1X2':y,'BTTS':'yes' if min(hg,ag)>0 else 'no',**{'OU '+str(l):'over' if hg+ag>l else 'under' for l in (1.5,2.5,3.5)}}
                    for market,y in outcomes.items():
                        choices={n:v[market] for n,v in candidates.items() if market in v}
                        if season=='2425':
                            for n,v in choices.items():s=dev[market][n];s[0]+=1;s[1]-=math.log(max(1e-15,v[y]))
                        else:
                            if market not in locked:
                                eligible=[(s[1]/s[0],n) for n,s in dev[market].items() if s[0]>=100];locked[market]=min(eligible)[1] if eligible else 'Poisson';selections.append(dict(league=code,market=market,model=locked[market],selection_n=dev[market][locked[market]][0]))
                            choices['Kilitli secici']=choices[locked[market]]
                        for n,v in choices.items():
                            assert abs(sum(v.values())-1)<1e-8 and min(v.values())>=0
                            evaluation.add(acc,(code,season,market,n),v,y)
                            if n in ('Poisson','Dixon-Coles','DC + Elo','Kilitli secici'):writer.writerow([code,season,day,h,a,market,n,y,json.dumps(v),-math.log(max(1e-15,v[y]))])
                for t,d in delta.items():ratings[t]+=d
                for m in batch:past.append(m);home[m['home']]+=1;away[m['away']]+=1;draws+=m['hg']==m['ag']
            print(code,len(past),flush=True)
    return [dict(league=k[0],season=k[1],market=k[2],model=k[3],n=a[0],accuracy=a[1]/a[0],brier=a[3]/a[0],log_loss=a[2]/a[0],ece=sum(abs(p-y) for _,p,y in a[4])/sum(b[0] for b in a[4])) for k,a in sorted(acc.items())],selections
def render(rows,selections):
    if not rows:raise RuntimeError('No attack defence rows')
    Path('docs').mkdir(exist_ok=True);fields=list(rows[0])
    with open('docs/attack-defence.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    Path('docs/attack-defence-selection.json').write_text(json.dumps(selections,ensure_ascii=False,indent=2),encoding='utf-8')
    s='<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Hücum ve savunma gücü</title><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}table{border-collapse:collapse}select{margin:5px;padding:8px}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.5 Hücum ve savunma gücü</h1><p>2024/25 seçim; sonraki sezonlar izleme, bağımsız nihai test değil. Aylık ridge Poisson, DC ve Elo deneyleri. ECE sınıf bazlı havuzlanmış. Üretim değişmedi.</p><a href="attack-defence.csv">CSV indir</a> · <a href="attack-defence-selection.json">Kilitli seçimler</a> · <a href="attack-defence-matches.csv">Maç bazlı referans ve seçici</a><div id="filters"></div><div style="overflow:auto"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr></thead><tbody>'
    s+=''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.5f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>' for r in rows)
    s+='''</tbody></table></div><script>const rows=[...document.querySelectorAll('tbody tr')],ss=[];for(let i=0;i<4;i++){let s=document.createElement('select');s.add(new Option(['Tüm ligler','Tüm sezonlar','Tüm bahisler','Tüm modeller'][i],''));for(const v of [...new Set(rows.map(r=>r.cells[i].textContent))].sort())s.add(new Option(v,v));document.querySelector('#filters').append(s);ss.push(s);s.onchange=()=>rows.forEach(r=>r.hidden=!ss.every((x,j)=>!x.value||x.value===r.cells[j].textContent));}</script></html>'''
    Path('docs/attack-defence.html').write_text(s,encoding='utf-8')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--league');args=ap.parse_args();cfg=json.loads(Path('config.json').read_text())
    if args.league:cfg['leagues']=[l for l in cfg['leagues'] if l['code']==args.league]
    render(*run(cfg))
