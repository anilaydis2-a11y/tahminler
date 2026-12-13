"""V3.8.4 experimental Elo; chronological, same-day blocked, no production changes."""
import argparse,csv,math,json,html
from collections import defaultdict
from itertools import groupby,product
from pathlib import Path
import markets,advanced,evaluation,chronological,dynamic_form

PARAMS=list(product((10,20,30,40),(0,30,60,90,120),(False,True)))
def name(p):return f'Elo K{p[0]} H{p[1]} '+('GF' if p[2] else 'standart')
def expected(d):return 1/(1+10**(-d/400))
def distribution(e,draw):
    # Preserve expected points, while bounding draw probability to feasible range.
    d=min(draw,1.98*min(e,1-e));return {'1':e-d/2,'X':d,'2':1-e-d/2}
def blend(a,b,w=.25):return {k:(1-w)*a[k]+w*b[k] for k in a}
def run(cfg):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    selections=[]
    for lg in cfg['leagues']:
        code=lg['code'];unique={};bad=set()
        for m in markets.load_history('data',code):
            if not chronological.valid(m):continue
            k=(m['date'],m['home'],m['away'])
            if k in unique and unique[k]!=m:bad.add(k)
            unique[k]=m
        ratings={p:defaultdict(lambda:1500.) for p in PARAMS};past=[];home=defaultdict(list);away=defaultdict(list);draws=0;sh=sa=0;month=None;fit=None;prev=None;dev=defaultdict(lambda:[0,0.]);locked=None
        for day,group in groupby(sorted((m for k,m in unique.items() if k not in bad),key=lambda m:m['date']),key=lambda m:m['date']):
            batch=list(group);season=batch[0]['season']
            if prev is not None and season!=prev:
                for r in ratings.values():
                    for t in r:r[t]=1500+.75*(r[t]-1500)
            prev=season;deltas={p:defaultdict(float) for p in PARAMS}
            for m in batch:
                h,a=m['home'],m['away'];hg,ag=m['hg'],m['ag'];y=evaluation.outcome(hg,ag);score={'1':1.,'X':.5,'2':0.}[y];ep={}
                for p,r in ratings.items():
                    e=expected(r[h]-r[a]+p[1]);ep[p]=distribution(e,(draws+5)/(len(past)+20));delta=p[0]*(score-e)*(min(2.,1+math.log1p(abs(hg-ag))/2) if p[2] else 1.)
                    deltas[p][h]+=delta;deltas[p][a]-=delta
                if season not in chronological.SEASONS or min(len(home[h]),len(away[a]))<3:continue
                if month!=(day.year,day.month):month=(day.year,day.month);fit=advanced.fit(past,day)
                if not fit:continue
                x,z,*_=markets._team_lambdas(past,h,a);ref=dynamic_form.probs(x,z)['1X2'];dc=advanced.predict(fit,m)['1X2'];lh=max(.2,sh/len(past));la=max(.2,sa/len(past))
                hf,ha=dynamic_form.rates(home[h],day,180,None,(lh,la),('hg','ag'));af,aa=dynamic_form.rates(away[a],day,180,None,(la,lh),('ag','hg'));form=dynamic_form.probs(max(.15,min(3.8,hf*aa/lh)),max(.15,min(3.5,af*ha/la)),fit[4])['1X2']
                candidates={'Poisson':ref,'Dixon-Coles':dc,'DC form 180':form}
                for p,v in ep.items():
                    n=name(p);candidates[n]=v
                    for label,b in [('Poisson',ref),('DC',dc),('Form',form)]:candidates[label+' + '+n]=blend(b,v)
                if season=='2425':
                    for n,v in candidates.items():dev[n][0]+=1;dev[n][1]-=math.log(max(1e-15,v[y]))
                else:
                    if locked is None:
                        eligible=[(v[1]/v[0],n) for n,v in dev.items() if v[0]>=100];locked=min(eligible)[1] if eligible else 'Poisson';selections.append({'league':code,'model':locked,'selection_n':dev[locked][0]})
                    candidates['Kilitli Elo secici']=candidates[locked]
                for n,v in candidates.items():
                    assert abs(sum(v.values())-1)<1e-8 and min(v.values())>=0
                    evaluation.add(acc,(code,season,'1X2',n),v,y)
            for p,r in ratings.items():
                for t,d in deltas[p].items():r[t]+=d
            for m in batch:
                past.append(m);home[m['home']].append(m);away[m['away']].append(m);sh+=m['hg'];sa+=m['ag'];draws+=m['hg']==m['ag']
        print(code,len(past),flush=True)
    rows=[dict(league=k[0],season=k[1],market=k[2],model=k[3],n=a[0],accuracy=a[1]/a[0],brier=a[3]/a[0],log_loss=a[2]/a[0],ece=sum(abs(p-y) for _,p,y in a[4])/sum(b[0] for b in a[4])) for k,a in sorted(acc.items())]
    return rows,selections

def render(rows,selections):
    if not rows:raise RuntimeError('No Elo rows')
    Path('docs').mkdir(exist_ok=True);fields=list(rows[0])
    with open('docs/elo-model.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    Path('docs/elo-selection.json').write_text(json.dumps(selections,ensure_ascii=False,indent=2),encoding='utf-8')
    s='<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Elo takım gücü</title><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}table{border-collapse:collapse}select{margin:5px;padding:8px}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.4 Elo takım gücü</h1><p>Yalnız maç sonucu. 2024/25 seçim; sonraki sezonlar izleme, bağımsız nihai test değil. Hibrit Elo ağırlığı %25, form 180 gün, sezon koruma %75. ECE sınıf bazlı havuzlanmış. Üretim değişmedi.</p><a href="elo-model.csv">CSV indir</a> · <a href="elo-selection.json">Kilitli seçimler</a><div id="filters"></div><div style="overflow:auto"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr></thead><tbody>'
    s+=''.join('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.5f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>' for r in rows)
    s+='''</tbody></table></div><script>const rows=[...document.querySelectorAll('tbody tr')],ss=[];for(let i=0;i<4;i++){let s=document.createElement('select');s.add(new Option(['Tüm ligler','Tüm sezonlar','Tüm bahisler','Tüm modeller'][i],''));for(const v of [...new Set(rows.map(r=>r.cells[i].textContent))].sort())s.add(new Option(v,v));document.querySelector('#filters').append(s);ss.push(s);s.onchange=()=>rows.forEach(r=>r.hidden=!ss.every((x,j)=>!x.value||x.value===r.cells[j].textContent));}</script></html>'''
    Path('docs/elo-model.html').write_text(s,encoding='utf-8')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--league');args=ap.parse_args();cfg=json.loads(Path('config.json').read_text())
    if args.league:cfg['leagues']=[l for l in cfg['leagues'] if l['code']==args.league]
    render(*run(cfg))
