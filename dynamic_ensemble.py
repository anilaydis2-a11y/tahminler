"""V3.8.8 offline ensemble; no production changes. Uses chronological prediction archives."""
import csv,json,math,html,argparse
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax
from scipy.stats import rankdata
D=Path('docs'); EPS=1e-12
HT=['1/1','1/X','1/2','X/1','X/X','X/2','2/1','2/X','2/2']
GO=['OU1.5','OU2.5','OU3.5']; CO=['CORNER8.5','CORNER9.5','CORNER10.5']
def read(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f: yield from csv.DictReader(f)
def load(league=None):
    groups=defaultdict(dict)
    def put(r,f,m,y,p):
        if league and r['league']!=league:return
        k=(r['season'],r['date'],r['home'],r['away']); g=groups[r['league'],f]; a=g.setdefault(k,{})
        p=np.asarray(p,float); y=np.asarray(y,int)
        if not np.isfinite(p).all() or (p<0).any() or not np.allclose(p.sum(axis=-1),1,atol=1e-7):raise ValueError('Invalid probabilities')
        if m in a:raise ValueError('Duplicate '+str((k,m)))
        if a and not np.array_equal(next(iter(a.values()))[0],y):raise ValueError('Conflicting result')
        a[m]=(y,p)
    pending={}
    for r in read('attack-defence-matches.csv'):
        if league and r['league']!=league:continue
        m=r['market'].replace('OU ','OU'); p=json.loads(r['probabilities']); labels=(["1","X","2"] if m=='1X2' else ["under","over"] if m in GO else sorted(p)); y=labels.index(r['actual']); v=[p[x] for x in labels]
        if m in GO:
            k=tuple(r[x] for x in ['league','season','date','home','away','model']); a=pending.setdefault(k,{})
            if m in a:raise ValueError('Duplicate goal row')
            a[m]=(y,v)
            if len(a)==3:
                put(r,'GOALS',r['model'],[a[x][0] for x in GO],[a[x][1] for x in GO]); del pending[k]
        else:put(r,m,r['model'],[y],[v])
    for r in read('half-optimization-matches.csv'):
        put(r,'HTFT',r['model'],[HT.index(r['actual'])],[[float(r[x]) for x in HT]])
    for r in read('corner-optimization-matches.csv'):
        p=[float(r[x]) for x in ['p_over_8_5','p_over_9_5','p_over_10_5']]; t=float(r['actual_home'])+float(r['actual_away']);put(r,'CORNERS',r['model'],[int(t>x) for x in [8.5,9.5,10.5]],[[1-v,v] for v in p])
    return groups

def loss(p,y):return -np.log(np.maximum(EPS,np.take_along_axis(p,y[...,None],axis=-1)[...,0]))
def mix(x,w):return np.einsum('m,ntmc->ntc',w,x)
def fit(x,y,prior):
    n=len(prior)
    def obj(w):return loss(mix(x,w),y).mean()+.015*np.sum((w-prior)**2)
    z=minimize(obj,prior,bounds=[(0,1)]*n,constraints=[{'type':'eq','fun':lambda w:w.sum()-1}],method='SLSQP',options={'maxiter':100,'ftol':1e-10})
    return z.x/z.x.sum() if z.success else prior

def calibrate(p,t):return softmax(np.log(np.maximum(p,EPS))/t,axis=-1)
def write(name,rows):
    if not rows:raise ValueError('Empty '+name)
    with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def run(league=None):
    groups=load(league); details=[]; metrics=[]; weights=[]; rare=[]
    for (lg,f),g in sorted(groups.items()):
        ref={'HTFT':'Half Rates','CORNERS':'Poisson reference'}.get(f,'Poisson')
        # Only archived candidates present throughout calibration and monitoring. Calibrated Locked excluded: absent in 2526.
        keys=sorted(k for k in g if k[0] in ('2526','2627') and ref in g[k]); train=[k for k in keys if k[0]=='2526']; test=[k for k in keys if k[0]=='2627']
        if not test:continue
        names=sorted(set.intersection(*(set(g[k]) for k in keys))) if train else [ref]
        names=[m for m in names if m!='Calibrated Locked' and not (f=='GOALS' and m=='Kilitli secici')]; names=[ref]+[m for m in names if m!=ref]
        if len(train)<100:names=[ref]
        def arrays(ks):return np.array([[g[k][m][1] for m in names] for k in ks]).transpose(0,2,1,3),np.array([g[k][ref][0] for k in ks])
        x,y=arrays(test); prior=np.ones(len(names))/len(names); w=prior.copy(); t=1.; split=''; recent=np.zeros(len(names))
        if len(train)>=100:
            cut=train[len(train)//2][1]; a=[k for k in train if k[1]<cut]; b=[k for k in train if k[1]>=cut];split=cut
            if len(a)>=40 and len(b)>=40:
                xa,ya=arrays(a);xb,yb=arrays(b);w=fit(xa,ya,prior); pb=mix(xb,w);t=min([1.,.85,1.15,1.3,1.5],key=lambda q:loss(calibrate(pb,q),yb).mean()); recent=loss(xb,yb[:,:,None].repeat(len(names),axis=2)).mean(axis=(0,1))
        pred={'Reference':x[:,:,0,:],'Equal':mix(x,prior),'Optimized':mix(x,w),'Selective calibration':calibrate(mix(x,w),t)}
        dyn=np.empty_like(pred['Reference']); daygroups=defaultdict(list)
        for i,k in enumerate(test):daygroups[k[1]].append(i)
        for day,ix in sorted(daygroups.items()):
            dw=softmax(np.log(np.maximum(w,.001))-8*(recent-recent.min()));dyn[ix]=mix(x[ix],dw)
            recent=.97*recent+.03*loss(x[ix],y[ix,:,None].repeat(len(names),axis=2)).mean(axis=(0,1))
            weights.extend(dict(league=lg,family=f,date=day,model=m,weight=float(v),static_weight=float(s),temperature=t,training_n=len(train),split=split) for m,v,s in zip(names,dw,w))
        pred['Dynamic']=dyn
        for m in names[1:]:pred['Base: '+m]=x[:,:,names.index(m),:]
        markets=GO if f=='GOALS' else CO if f=='CORNERS' else [f]
        for name,p in pred.items():
            if f in ('GOALS','CORNERS'):
                # goal labels sorted alphabetically: over is checked below by archive convention
                over=p[:,:,1] if f=='CORNERS' else p[:,:,1]
                if (np.diff(over,axis=1)>1e-7).any():raise ValueError('Nonmonotone '+str((lg,f,name)))
            for j,market in enumerate(markets):
                q=p[:,j]; z=y[:,j]; correct=q.argmax(1)==z; ll=loss(q,z); br=((q-np.eye(q.shape[1])[z])**2).sum(1)/(2 if q.shape[1]==2 else 1)
                metrics.append(dict(league=lg,market=market,model=name,n=len(z),accuracy=correct.mean(),brier=br.mean(),log_loss=ll.mean()))
                for i,k in enumerate(test):details.append(dict(league=lg,season=k[0],date=k[1],home=k[2],away=k[3],market=market,model=name,actual=int(z[i]),probabilities=json.dumps(q[i].tolist()),log_loss=float(ll[i])))
                if f=='HTFT':
                    for c in [1,2,6,7]:
                        truth=z==c; scores=q[:,c]; pos=truth.sum(); neg=len(z)-pos; auc=(rankdata(scores)[truth].sum()-pos*(pos+1)/2)/(pos*neg) if pos and neg else None
                        order=np.argsort(-scores,kind='stable'); yy=truth[order]; ss=scores[order]; ends=np.r_[np.flatnonzero(np.diff(ss)),len(ss)-1]; tp=np.cumsum(yy)[ends]; ap=float(np.sum(np.diff(np.r_[0,tp])*tp/(ends+1))/pos) if pos else None
                        for frac in [.05,.1,.2]:
                            count=max(1,math.ceil(len(z)*frac)); threshold=ss[count-1]; selected=scores>=threshold; rate=truth[selected].mean();rare.append(dict(league=lg,model=name,outcome=HT[c],n=len(z),positives=int(pos),roc_auc=auc,average_precision=ap,fraction=frac,selected=int(selected.sum()),hits=int(truth[selected].sum()),rate=rate,lift=rate/(pos/len(z)) if pos else None))
    for name,rows in [('dynamic-ensemble.csv',metrics),('dynamic-ensemble-matches.csv',details),('dynamic-ensemble-weights.csv',weights),('dynamic-ensemble-rare.csv',rare)]:write(name,rows)
    fields=list(metrics[0]); page='<!doctype html><html lang="tr"><meta charset="utf-8"><title>Dinamik hibrit</title><style>body{font:15px system-ui;margin:24px}td,th{padding:7px;border-bottom:1px solid #ddd}</style><a href="reports.html">Raporlar ve Analizler</a><h1>V3.8.8 Dinamik hibrit</h1><p>2025/26 ağırlık ve kalibrasyon; 2026/27 kronolojik izleme. Üretim değişmedi.</p>'
    for n in ['','-matches','-weights','-rare']:page+=f'<p><a href="dynamic-ensemble{n}.csv">dynamic-ensemble{n}.csv</a></p>'
    page+='<input id="filter" placeholder="Lig, kategori veya model" oninput="for(const r of document.querySelectorAll(\'tbody tr\'))r.hidden=!r.innerText.toLowerCase().includes(this.value.toLowerCase())"><table><thead><tr>'+''.join('<th>'+k+'</th>' for k in fields)+'</tr></thead><tbody>'
    for r in metrics:page+='<tr>'+''.join('<td>'+html.escape(f'{v:.5f}' if isinstance(v,float) else str(v))+'</td>' for v in r.values())+'</tr>'
    (D/'dynamic-ensemble.html').write_text(page+'</tbody></table></html>',encoding='utf-8');print('Dynamic ensemble:',len(metrics),'groups',len(details),'predictions',len(rare),'rare rows')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--league');run(a.parse_args().league)
