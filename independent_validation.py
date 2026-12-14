"""V3.8.9 exploratory paired audit and frozen prospective protocol. No production changes."""
import csv,json,html,hashlib,math
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
import numpy as np
D=Path('docs'); F=D/'validation-freeze.json'
C={'1X2':'Dynamic','BTTS':'Selective calibration','OU1.5':'Dynamic','OU2.5':'Selective calibration','OU3.5':'Selective calibration','HTFT':'Base: Locked','CORNER8.5':'Base: Hybrid','CORNER9.5':'Base: Hybrid','CORNER10.5':'Base: Hybrid'}
def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def audit():
    src=D/'dynamic-ensemble-matches.csv'; pairs=defaultdict(dict)
    with src.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            m=r['market']; model=r['model']
            if m not in C or model not in ('Reference',C[m]):continue
            k=tuple(r[x] for x in ('league','market','date','home','away')); p=np.array(json.loads(r['probabilities']),float); y=int(r['actual'])
            if model in pairs[k] or not np.isfinite(p).all() or (p<0).any() or abs(p.sum()-1)>1e-7 or not 0<=y<len(p):raise ValueError('Invalid or duplicate '+str(k))
            pairs[k][model]=(y,-math.log(max(1e-12,p[y])),int(p.argmax()==y))
    groups=defaultdict(list); missing=defaultdict(int)
    for (lg,m,day,h,a),v in pairs.items():
        if len(v)!=2:missing[lg,m]+=1;missing['ALL',m]+=1;continue
        r,c=v['Reference'],v[C[m]]
        if r[0]!=c[0]:raise ValueError('Conflicting actual')
        for key in [(lg,m),('ALL',m)]:groups[key].append((day,r[1],c[1],r[2],c[2]))
    rows=[];rng=np.random.default_rng(389)
    for lg,m in sorted(set(groups)|set(missing)):
        a=groups[lg,m]; n=len(a); blocks=defaultdict(list)
        for day,r,c,_,_ in a:
            dt=datetime.fromisoformat(day); iso=dt.isocalendar();blocks[iso.year,iso.week].append(r-c)
        b=np.array([(sum(x),len(x)) for x in blocks.values()]); lo=hi=p=None
        if n>=100 and len(b)>=8:
            ix=rng.integers(0,len(b),size=(10000,len(b))); draws=b[ix].sum(axis=1); vals=draws[:,0]/draws[:,1];lo,hi=map(float,np.quantile(vals,[.025,.975]));delta=np.mean([x[1]-x[2] for x in a]); centered=b[:,0]-delta*b[:,1]; null=centered[ix].sum(axis=1)/draws[:,1];p=float((1+np.sum(np.abs(null)>=abs(delta)))/10001)
        rows.append(dict(league=lg,market=m,candidate=C[m],n=n,unpaired=missing[lg,m],weeks=len(b),reference_ll=np.mean([x[1] for x in a]) if n else None,candidate_ll=np.mean([x[2] for x in a]) if n else None,delta=np.mean([x[1]-x[2] for x in a]) if n else None,ci_low=lo,ci_high=hi,p=p,holm=None,status='exploratory_only'))
    for scope in [True,False]:
        eligible=sorted([r for r in rows if (r['league']=='ALL')==scope and r['p'] is not None],key=lambda r:r['p']);prev=0
        for i,r in enumerate(eligible):prev=max(prev,min(1,(len(eligible)-i)*r['p']));r['holm']=prev
    write_csv(D/'independent-validation.csv',rows)
    if not F.exists():
        freeze=dict(created_utc=datetime.now(timezone.utc).isoformat(),candidates=C,minimum_days=30,minimum_matches=100,minimum_weeks=8,bootstrap=10000,primary='log_loss',source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),status='awaiting_pre_kickoff_candidate_generator',promotion=False)
        F.write_text(json.dumps(freeze,indent=2),encoding='utf-8')
    elif json.loads(F.read_text())['candidates']!=C:raise ValueError('Frozen candidate list changed')
    fields=list(rows[0]); page='<html lang="tr"><meta charset="utf-8"><title>V3.8.9</title><a href="reports.html">Raporlar</a><h1>Bağımsız doğrulama hazırlığı</h1><p>Geçmiş test keşifseldir. İleriye dönük aday üreticisi henüz bağlı değil. Canlı model değişmedi.</p><a href="independent-validation.csv">CSV</a> · <a href="validation-freeze.json">Sabit protokol</a><table border="1" cellpadding="5"><tr>'+''.join('<th>'+x+'</th>' for x in fields)+'</tr>'
    for r in rows:page+='<tr>'+''.join('<td>'+html.escape(str(round(v,6) if isinstance(v,(float,np.floating)) else v if v is not None else '-'))+'</td>' for v in r.values())+'</tr>'
    (D/'independent-validation.html').write_text(page+'</table></html>',encoding='utf-8');print('Exploratory audit:',len(rows),'groups; prospective generator pending')
if __name__=='__main__':audit()
