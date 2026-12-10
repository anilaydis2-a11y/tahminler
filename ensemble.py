"""Experimental chronological ensemble; production is untouched."""
import math,json,html,os
from collections import defaultdict
import markets,advanced,evaluation

class Elo:
    def __init__(self): self.r=defaultdict(lambda:1500.)
    def predict(self,m):
        d=self.r[m['home']]+65-self.r[m['away']]; e=1/(1+10**(-d/400)); draw=.28*4*e*(1-e)
        return {'1':(1-draw)*e,'X':draw,'2':(1-draw)*(1-e)}
    def update(self,m):
        h,a=m['home'],m['away']; e=1/(1+10**(-(self.r[h]+65-self.r[a])/400)); s=1 if m['hg']>m['ag'] else 0 if m['hg']<m['ag'] else .5
        self.r[h]+=20*(s-e); self.r[a]-=20*(s-e)

def blend(ps,w): return {k:sum(a*p[k] for a,p in zip(w,ps)) for k in ps[0]}
def calibrate(p,t):
    q={k:max(v,1e-12)**(1/t) for k,v in p.items()}; s=sum(q.values()); return {k:v/s for k,v in q.items()}
def candidates(n,total=4):
    if n==1: yield (total,); return
    for i in range(total+1):
        for tail in candidates(n-1,total-i): yield (i,)+tail

def learn(rows):
    n=len(rows[0][0]); best=None
    for raw in candidates(n):
        w=[x/4 for x in raw]
        for t in (.8,1.,1.2,1.5):
            loss=sum(-math.log(max(1e-15,calibrate(blend(ps,w),t)[y])) for ps,y in rows)
            if best is None or loss<best[0]: best=(loss,w,t)
    return best[1:]

def run(cfg,data='data'):
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    draws=defaultdict(lambda:[0,0.,0]); weights={}
    for lg in cfg['leagues']:
        code=lg['code']; past=[]; pending=[]; day=None; month=None; fit=None; elo=Elo(); train=defaultdict(list); params={}; odds=evaluation.odds_index(data,code)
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
                if market not in q: continue
                base=[probs,q[market]]+([elo.predict(m)] if market=='1X2' else [])
                names=['Poisson','Dixon-Coles']+(['ELO'] if market=='1X2' else [])
                keys=('AvgH','AvgD','AvgA') if market=='1X2' else ('Avg>2.5','Avg<2.5')
                imp=evaluation.implied(odds.get((d,m['home'],m['away']),{}),keys)
                groups=[('independent',base,names)]
                if imp: groups.append(('paired',base+[dict(zip(['1','X','2'] if market=='1X2' else ['over','under'],imp))],names+['Market']))
                for group,ps,ns in groups:
                    key=(market,group)
                    if m['season']=='2324': train[key].append((ps,y)); continue
                    if m['season'] not in ('2425','2526','2627') or len(train[key])<100: continue
                    if key not in params:
                        params[key]=learn(train[key]); weights['/'.join((code,)+key)]={'models':ns,'weights':params[key][0],'temperature':params[key][1],'validation_n':len(train[key])}
                    w,t=params[key]; models=list(zip(ns,ps))+[('Ensemble',calibrate(blend(ps,w),t))]
                    if group=='paired' and (market,'independent') in params:
                        wi,ti=params[(market,'independent')]; models.append(('Ensemble independent',calibrate(blend(base,wi),ti)))
                    for name,v in models:
                        k=(code,market,group,name); evaluation.add(acc,k,v,y)
                        if market=='1X2': a=draws[k]; a[0]+=1; a[1]+=v['X']; a[2]+=y=='X'
    rows=[dict(league=k[0],market=k[1],group=k[2],model=k[3],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0],calibration=a[4],draw=draws.get(k)) for k,a in sorted(acc.items())]
    return rows,weights

def render(rows,weights):
    os.makedirs('docs',exist_ok=True)
    with open('docs/ensemble.json','w') as f: json.dump(dict(rows=rows,weights=weights),f,indent=2)
    with open('docs/ensemble.html','w',encoding='utf-8') as f:
        f.write('<meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:15px system-ui;margin:20px}td,th{padding:6px;border-bottom:1px solid #ddd}section{overflow:auto}</style><a href="index.html">Günlük rapor</a><h1>V3.1.2 Hibrit model testi</h1><p>2022/23 başlangıç; 2023/24 ağırlık ve sıcaklık seçimi; 2024/25 ve sonrası test. Piyasa oranlarının kayıt saati bilinmiyor. Üretim modeli değişmedi.</p><section><table><tr><th>Lig</th><th>Pazar</th><th>Grup</th><th>Model</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th><th>Beklenen X</th><th>Gerçek X</th><th>Kalibrasyon</th></tr>')
        for r in sorted(rows,key=lambda r:(r['league'],r['market'],r['group'],r['log_loss'])):
            d=r['draw']; vals=[r['league'],r['market'],r['group'],r['model'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}",f'{d[1]/d[0]:.1%}' if d else '-',f'{d[2]/d[0]:.1%}' if d else '-']; f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in vals)+'<td><svg width="100" height="100" viewBox="0 0 100 100"><path d="M0 100 L100 0" stroke="gray"/>')
            for n,p,y in r['calibration']:
                if n: f.write(f'<circle cx="{100*p/n:.2f}" cy="{100-100*y/n:.2f}" r="3" fill="steelblue"/>')
            f.write('</svg></td></tr>')
        f.write('</table></section><h2>Öğrenilen ağırlıklar</h2><pre>'+html.escape(json.dumps(weights,indent=2))+'</pre>')
if __name__=='__main__': render(*run(json.load(open('config.json'))))
