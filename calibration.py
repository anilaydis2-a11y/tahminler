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

def collect(cfg,data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    samples=defaultdict(list); selections=defaultdict(int); validation=defaultdict(list); locked={}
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
                    for model,v in [('Poisson',probs),('Selector',candidates.get(winner,probs))]:
                        samples[(code,market,model)].append((m['season'],dict(v),y))
                records[market].append((d,{k:-math.log(max(1e-15,v[y])) for k,v in base.items()}))
    return samples
def transform(p,t):
    z={k:max(1e-15,v)**(1/t) for k,v in p.items()}; total=sum(z.values()); return {k:v/total for k,v in z.items()}

def metrics(rows,t):
    n=len(rows); loss=brier=0.; bins=[[0,0.,0.] for _ in range(10)]
    for _,p,y in rows:
        q=transform(p,t); loss-=math.log(q[y]); brier+=sum((v-(k==y))**2 for k,v in q.items())
        for k,v in q.items():
            b=bins[min(9,int(v*10))]; b[0]+=1; b[1]+=v; b[2]+=int(k==y)
    return loss/n,brier/n,sum(abs(p-y) for _,p,y in bins)/sum(b[0] for b in bins)

def evaluate(samples):
    out=[]
    for (league,market,model),rows in sorted(samples.items()):
        train=[r for r in rows if r[0]=='2526']; test=[r for r in rows if r[0]=='2627']
        if len(train)<100 or not test: continue
        t=min([1.0]+[i/20 for i in range(10,41) if i!=20],key=lambda t:metrics(train,t)[0])
        a=metrics(test,1); b=metrics(test,t)
        out.append(dict(league=league,market=market,model=model,train_n=len(train),test_n=len(test),temperature=t,raw_log_loss=a[0],cal_log_loss=b[0],raw_brier=a[1],cal_brier=b[1],raw_ece=a[2],cal_ece=b[2],status='Insufficient' if len(test)<100 else 'Candidate' if a[0]-b[0]>=.005 and b[1]<=a[1] else 'Keep raw'))
    return out

def render(rows):
    os.makedirs('docs',exist_ok=True)
    fields='league market model train_n test_n temperature raw_log_loss cal_log_loss raw_brier cal_brier raw_ece cal_ece status'.split()
    with open('docs/calibration.csv','w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    with open('docs/calibration.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="index.html">Günlük rapor</a><h1>V3.4 Olasılık kalibrasyonu – deneysel</h1><p>2024/25 model seçimi; 2025/26 sıcaklık eğitimi; 2026/27 geriye dönük kontrol. Bu dönem önceki çalışmalarda da görüldü; bağımsız ileri dönem testi değildir. Selector, 2024/25 seçimini temsil eder; canlı kabul politikası değildir. ECE tüm sınıf olasılıklarının 10 eşit aralıklı hatasıdır. Üretim değişmedi.</p><a href="calibration.csv" download>CSV indir</a><section><table><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr>')
        for r in rows: f.write('<tr>'+''.join('<td>'+html.escape(f'{r[k]:.4f}' if isinstance(r[k],float) else str(r[k]))+'</td>' for k in fields)+'</tr>')
        f.write('</table></section>')
if __name__=='__main__': render(evaluate(collect(json.load(open('config.json')))))
