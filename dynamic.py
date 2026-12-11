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
    selections=defaultdict(int); weight_rows=[]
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
                weight_rows.extend((code,market,str(d),k,v) for k,v in weights.items())
                for model,v in list(base.items())+[('Adaptive',base[name]),('Dynamic',blended)]: evaluation.add(acc,(code,market,model),v,y)
                records[market].append((d,{k:-math.log(max(1e-15,v[y])) for k,v in base.items()}))
    return [dict(league=k[0],market=k[1],model=k[2],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0],calibration=a[4]) for k,a in sorted(acc.items())], [dict(league=k[0],market=k[1],model=k[2],n=v) for k,v in sorted(selections.items())], weight_rows

def render(rows,selections,weight_rows):
    os.makedirs('docs',exist_ok=True)
    with open('docs/dynamic-results.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['league','market','model','n','accuracy','log_loss','brier'],extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    with open('docs/dynamic-weights.csv','w',newline='') as f:
        w=csv.writer(f); w.writerow(['league','market','date','model','weight']); w.writerows(weight_rows)
    with open('docs/dynamic.json','w') as f: json.dump(dict(rows=rows,selections=selections),f,indent=2)
    with open('docs/dynamic-calibration.csv','w',newline='') as f:
        w=csv.writer(f); w.writerow(['league','market','model','bin','n','mean_probability','observed_frequency'])
        for r in rows:
            for i,(n,p,y) in enumerate(r['calibration']):
                if n:w.writerow([r['league'],r['market'],r['model'],i,n,p/n,y/n])
    with open('docs/dynamic.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="index.html">Günlük rapor</a><h1>V3.2.1 Dinamik ağırlıklı model testi</h1><p>Önceki günlerin sonuçlarıyla 30/90/180 günlük ağırlıklandırma; 60 maç eşdeğeri önsel düzeltme. Üretim değişmedi.</p><a href="dynamic-calibration.csv" download>Kalibrasyon CSV indir</a> · <a href="dynamic-results.csv" download>Performans CSV</a> · <a href="dynamic-weights.csv" download>Ağırlık CSV</a><section><table><tr><th>Lig</th><th>Pazar</th><th>Model</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th></tr>')
        for r in sorted(rows,key=lambda r:(r['league'],r['market'],r['log_loss'])):
            vals=[r['league'],r['market'],r['model'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}"]; f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in vals)+'</tr>')
        f.write('</table></section><h2>Model seçim sayıları</h2><pre>'+html.escape(json.dumps(selections,indent=2))+'</pre>')
if __name__=='__main__': render(*run(json.load(open('config.json'))))
