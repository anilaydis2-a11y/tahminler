"""Walk-forward independent model selection; no production changes."""
import csv, json, math, html, os
from collections import defaultdict
from datetime import timedelta
import markets, advanced, evaluation, ensemble

WINDOWS=(30,90,180)
MIN_N=60

def choose(records, day, names):
    scores={}; counts={}
    for name in names:
        parts=[]
        for w,weight in zip(WINDOWS,(.2,.3,.5)):
            vals=[loss[name] for d,loss in records if day-timedelta(days=w)<=d<day and name in loss]
            if len(vals)>=MIN_N: parts.append((weight,sum(vals)/len(vals)))
            if w==180: counts[name]=len(vals)
        if parts: scores[name]=sum(w*v for w,v in parts)/sum(w for w,v in parts)
    return min(scores,key=scores.get) if scores else 'Poisson',scores,counts

def run(cfg,data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    selections=defaultdict(int)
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
                for model,v in list(base.items())+[('Adaptive',base[name])]: evaluation.add(acc,(code,market,model),v,y)
                records[market].append((d,{k:-math.log(max(1e-15,v[y])) for k,v in base.items()}))
    return [dict(league=k[0],market=k[1],model=k[2],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0],calibration=a[4]) for k,a in sorted(acc.items())], [dict(league=k[0],market=k[1],model=k[2],n=v) for k,v in sorted(selections.items())]

def render(rows,selections):
    os.makedirs('docs',exist_ok=True)
    with open('docs/adaptive.json','w') as f: json.dump(dict(rows=rows,selections=selections),f,indent=2)
    with open('docs/adaptive-calibration.csv','w',newline='') as f:
        w=csv.writer(f); w.writerow(['league','market','model','bin','n','mean_probability','observed_frequency'])
        for r in rows:
            for i,(n,p,y) in enumerate(r['calibration']):
                if n:w.writerow([r['league'],r['market'],r['model'],i,n,p/n,y/n])
    with open('docs/adaptive.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="index.html">Günlük rapor</a><h1>V3.2 Adaptif model testi</h1><p>Yalnızca önceki günlerin sonuçlarıyla seçim; 30/90/180 gün, en az 60 maç, yetersiz veride Poisson. Üretim değişmedi.</p><a href="adaptive-calibration.csv" download>Kalibrasyon CSV indir</a><section><table><tr><th>Lig</th><th>Pazar</th><th>Model</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th></tr>')
        for r in sorted(rows,key=lambda r:(r['league'],r['market'],r['log_loss'])):
            vals=[r['league'],r['market'],r['model'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}"]; f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in vals)+'</tr>')
        f.write('</table></section><h2>Model seçim sayıları</h2><pre>'+html.escape(json.dumps(selections,indent=2))+'</pre>')
if __name__=='__main__': render(*run(json.load(open('config.json'))))
