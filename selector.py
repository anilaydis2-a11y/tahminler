import csv, json, math, html, os
from collections import defaultdict
from datetime import timedelta
import markets, advanced, evaluation, ensemble
from adaptive import choose

def dynamic_weights(records, day, names):
    scores={}
    prior=math.log(3 if 'ELO' in names else 2)
    for name in names:
        score=0
        for window, weight in ((30,.2),(90,.3),(180,.5)):
            vals=[loss[name] for d,loss in records if day-timedelta(days=window)<=d<day and name in loss]
            score+=weight*(sum(vals)+60*prior)/(len(vals)+60)
        scores[name]=score
    best=min(scores.values())
    raw={k:math.exp(-10*(v-best)) for k,v in scores.items()}
    return {k:v/sum(raw.values()) for k,v in raw.items()}

def run(cfg,data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    selections=defaultdict(int); validation=defaultdict(list); locked={}
    for lg in cfg['leagues']:
        code=lg['code']; past=[]; pending=[]; day=None; month=None; fit=None; elo=ensemble.Elo(); train=defaultdict(list); params={}; records=defaultdict(list)
        for m in markets.load_history(data,code):
            d=m['date']
            if d!=day:
                for old in pending: elo.update(old)
                past.extend(pending); pending=[]; day=d
            pending.append(m)
            if m['season']=='2223': continue
            if (d.year,d.month)!=month: month=(d.year,d.month); fit=advanced.fit(past,d)
            if fit is None: continue
            p=markets.predict(past,m)
            if p is None: continue
            q=advanced.predict(fit,m)
            for market,probs,y in evaluation.events(p,m):
                if market not in ('1X2','OU 2.5') or market not in q: continue
                base={'Poisson':probs,'Dixon-Coles':q[market]}
                if market=='1X2': base['ELO']=elo.predict(m)
                if m['season']=='2324': train[market].append((list(base.values()),y)); continue
                if m['season'] not in ('2425','2526','2627'): continue
                if market not in params and len(train[market])>=100: params[market]=ensemble.learn(train[market])
                if market in params:
                    w,t=params[market]; base['Ensemble']=ensemble.calibrate(ensemble.blend(list(base.values()),w),t)
                name,_,_=choose(records[market],d,list(base)); selections[(code,market,name)]+=1
                weights=dynamic_weights(records[market],d,list(base))
                blended={label:sum(weights[k]*base[k][label] for k in weights) for label in probs}
                candidates=dict(base, Adaptive=base[name], Dynamic=blended)
                key=(code,market)
                if m['season']=='2425':
                    validation[key].append({k:(-math.log(max(1e-15,v[y])),sum((x-(label==y))**2 for label,x in v.items())) for k,v in candidates.items()})
                else:
                    if key not in locked:
                        rows=validation[key]; common=set.intersection(*(set(r) for r in rows)) if rows else {'Poisson'}
                        scores={k:(sum(r[k][0] for r in rows)/len(rows),sum(r[k][1] for r in rows)/len(rows)) for k in common} if rows else {}
                        winner='Poisson'
                        if len(rows)>=100:
                            eligible=[k for k in scores if scores[k][0]<=scores['Poisson'][0]-.005 and scores[k][1]<=scores['Poisson'][1]]
                            if eligible: winner=min(eligible,key=lambda k:(scores[k][0],scores[k][1],k))
                        locked[key]=(winner,len(rows))
                    winner=locked[key][0]
                    for model,v in list(candidates.items())+[('Selector',candidates.get(winner,probs))]: evaluation.add(acc,(code,market,model),v,y)
                records[market].append((d,{k:-math.log(max(1e-15,v[y])) for k,v in base.items()}))
    return [dict(league=k[0],market=k[1],model=k[2],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0],ece=sum(abs(p-y) for n,p,y in a[4])/sum(n for n,p,y in a[4])) for k,a in sorted(acc.items())], locked

def render(rows,locked):
    os.makedirs('docs',exist_ok=True)
    out=[]
    for (league,market),(winner,n) in sorted(locked.items()):
        group={r['model']:r for r in rows if r['league']==league and r['market']==market}
        p=group['Poisson']; q=group['Selector']
        passed=q['n']>=100 and q['n']==p['n'] and q['log_loss']<=p['log_loss']-.005 and q['brier']<=p['brier']
        out.append(dict(league=league,market=market,selected=winner,validation_n=n,test_n=q['n'],poisson_log_loss=p['log_loss'],selector_log_loss=q['log_loss'],poisson_brier=p['brier'],selector_brier=q['brier'],status='Aday' if passed else 'Poisson korunur'))
    with open('docs/selector.json','w') as f: json.dump(dict(summary=out,results=rows),f,indent=2)
    with open('docs/selector.csv','w',newline='') as f:
        fields=['league','market','selected','validation_n','test_n','poisson_log_loss','selector_log_loss','poisson_brier','selector_brier','status']; w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(out)
    with open('docs/selector.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="index.html">Günlük rapor</a><h1>V3.3 Akıllı model seçimi – deneysel</h1><p>2023/24 hibrit eğitim; 2024/25 seçim; 2025/26 ve sonrası kronolojik doğrulama. Üretim değişmedi. Aday: en az 100 maç, log loss iyileşmesi ≥0.005 ve Brier kötüleşmemiş. Piyasa oranları kullanılmaz.</p><a href="selector.csv" download>CSV indir</a><section><table>')
        if out:
            f.write('<tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in out[0])+'</tr>')
            for r in out: f.write('<tr>'+''.join('<td>'+html.escape(f'{v:.4f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>')
        f.write('</table></section>')
if __name__=='__main__': render(*run(json.load(open('config.json'))))
