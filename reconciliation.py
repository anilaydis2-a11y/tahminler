"""Exploratory reconciliation; reads historical archives only, never modifies frozen models."""
import csv,json,html,math
from pathlib import Path
from collections import defaultdict
import numpy as np
D=Path('docs')
def write(name,rows):
    with (D/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def reconcile(p,q,w):
    q=q.reshape(3,3); marginal=q.sum(axis=0); target=w*p+(1-w)*marginal
    conditional=np.divide(q,marginal,out=np.full_like(q,1/3),where=marginal>0)
    return target,(conditional*target).ravel()
def ll(p,y):return -math.log(max(1e-15,p[y]))
def main():
    matches=defaultdict(dict)
    with (D/'dynamic-ensemble-matches.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['model']!='Dynamic' or r['market'] not in ('1X2','HTFT'):continue
            k=tuple(r[x] for x in ('season','date','league','home','away')); m=r['market']; p=np.array(json.loads(r['probabilities']),float); y=int(r['actual']); n=3 if m=='1X2' else 9
            if m in matches[k] or p.shape!=(n,) or not np.isfinite(p).all() or (p<0).any() or abs(p.sum()-1)>1e-7 or not 0<=y<n:raise ValueError('Invalid archive row')
            matches[k][m]=(p,y)
    groups=defaultdict(list); detail=[]; history=defaultdict(list); pending=[]; last=None; unmatched=0
    for k,v in sorted(matches.items()):
        season,day,league,home,away=k
        if day!=last:
            for l,p,q,y in pending:history[l].append((p,q,y))
            pending=[];last=day
        if len(v)!=2:unmatched+=1;continue
        p,y=v['1X2'];q,z=v['HTFT']
        if z%3!=y:raise ValueError('Actual result conflict')
        past=history[league]; weights=[0,.25,.5,.75,1]; w=min(weights,key=lambda a:sum(ll(a*x+(1-a)*t,b) for x,t,b in past)) if len(past)>=100 else .5
        for model,a in [('M0',None),('M1',1),('M2',0),('M3',.5),('M4',w)]:
            r,s=(p,q) if a is None else reconcile(p,q,a); gap=float(np.max(np.abs(r-s.reshape(3,3).sum(axis=0))))
            if a is not None and gap>1e-12:raise ValueError('Reconciliation failed')
            for market,t,b in [('1X2',r,y),('HTFT',s,z)]:
                loss=ll(t,b); brier=float(np.sum((t-np.eye(len(t))[b])**2)); hit=int(np.argmax(t)==b)
                for l in ('ALL',league):groups[season,l,model,market].append((loss,brier,hit,gap))
                detail.append(dict(season=season,date=day,league=league,home=home,away=away,model=model,market=market,actual=b,probabilities=json.dumps(t.tolist()),weight='' if a is None else a,training_n=len(past),log_loss=loss,brier=brier,correct=hit,gap=gap))
        pending.append((league,p,q.reshape(3,3).sum(axis=0),y))
    rows=[]
    for (season,l,model,m),a in sorted(groups.items()):
        x=np.array(a); rows.append(dict(season=season,league=l,model=model,market=m,n=len(a),log_loss=x[:,0].mean(),brier=x[:,1].mean(),accuracy=x[:,2].mean(),mean_gap=x[:,3].mean(),max_gap=x[:,3].max(),violations=int((x[:,3]>1e-7).sum())))
    write('reconciliation-summary',rows);write('reconciliation-matches',detail)
    keys=list(rows[0]); table='<table><tr>'+''.join('<th>'+k+'</th>' for k in keys)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{v:.6f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>' for r in rows)+'</table>'
    (D/'reconciliation.html').write_text('<!doctype html><html lang="tr"><meta charset="utf-8"><title>Olasılık uyumlaştırma</title><style>body{font:15px system-ui;margin:24px}table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:6px}</style><a href="reports.html">Raporlar</a><h1>V3.8.9-C2 — Olasılık uyumlaştırma</h1><p>Keşifsel geçmiş test. M0 Dynamic; M1 maç sonucu sabit; M2 İY/MS sabit; M3 eşit karışım; M4 önceki günlerin lig bazlı maç sonucu Log Loss değerine göre ağırlık (en az 100 maç, aksi halde 0.5). İY/MS koşullu dağılımı korunur. Canlı model ve arşiv değişmez. Eşleşmeyen maç: '+str(unmatched)+'</p><p><a href="reconciliation-summary.csv">Özet CSV</a> · <a href="reconciliation-matches.csv">Maç CSV</a></p>'+table,encoding='utf-8')
    print('Reconciliation:',len(detail)//10,'paired matches;',unmatched,'unmatched;',len(rows),'groups')
if __name__=='__main__':main()
