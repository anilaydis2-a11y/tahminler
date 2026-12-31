"""Prospective comparison of category models. Selection sees only 2025/26."""
from collections import Counter
import numpy as np
from rc4_daily import LABELS
from rc5_engine import actual,loss,norm,validate
from rc5_daily import encode
from rc6_engine import shots
from rc11_model import aligned,coherent
import rc14_model as a
import rc15_model as b
from rc16_scores import predict

def parents(history,files,keys,full,box):
    rows,p,*_=a.run(history,files,keys)
    q,_=b.models(full,box)
    if rows!=full[-len(rows):]:
        raise ValueError('Parent row order changed')
    return p,{m:v[-len(rows):] for m,v in q.items()}

def route(trials,y,fit,check):
    # Both time blocks are before the holdout. Protect the reference against
    # tiny single-block gains. No switching on test results.
    def cost(p):
        return [float(loss(p[k],y[k])) for k in (fit,check)]
    scores={name:cost(p) for name,p in trials.items()}
    best=min(scores,key=lambda k:scores[k][0])
    chosen=best if scores[best][1]<scores['RC14'][1] else 'RC14'
    return trials[chosen].copy(),dict(model=chosen,trial=best,loss=scores)

def concentration(m,top):
    if not len(top):
        return 1.
    count=Counter(map(int,top))
    return max(max(count.values()),count[0]+count[8] if m=='HTFT' else 0)/len(top)

def choices(m,p,y,fit,check):
    top=p.argmax(1)
    common=int(np.bincount(y[fit]).argmax())
    cut=float(np.quantile(p[fit].max(1),.60))
    chosen=check&(p.max(1)>=cut)
    n=int(chosen.sum())
    hits=int((top[chosen]==y[chosen]).sum())
    fixed=int((y[chosen]==common).sum())
    share=concentration(m,top[chosen])
    reasons=[]
    if n<80:
        reasons.append('Örnek az')
    if share>=(.90 if m=='HTFT' else .95):
        reasons.append('1/1 ve 2/2 yoğunluğu' if m=='HTFT' else 'Tek yön yoğunluğu')
    if hits-fixed<max(3,n*.005):
        reasons.append('Sabit tercih farkı yetersiz')
    return dict(cut=cut,enabled=not reasons,n=n,hits=hits,fixed=fixed,share=share,reasons=reasons)

def draw_route(trials,y,fit,check):
    # Direct comparison of draw probabilities rather than the whole 1-X-2.
    scores={name:[float(np.mean((v[ix,1]-(y[ix]==1))**2)) for ix in (fit,check)]
            for name,v in trials.items()}
    accepted=[k for k,v in scores.items() if all(a<=b for a,b in zip(v,scores['RC14']))]
    name=min(accepted,key=lambda k:sum(scores[k]))
    return name,scores

def lower(hit,n):
    if not n:
        return 0.
    p=hit/n
    z=1.96
    return (p+z*z/(2*n)-z*np.sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n)

def alerts(p,y,fit,check,labels):
    signals={}
    for j,label in enumerate(labels):
        cut=float(np.quantile(p[fit,j],.8))
        valid=check&(p[:,j]>=cut)
        n=int(valid.sum())
        hits=int((y[valid]==j).sum())
        rate=float((y[check]==j).mean())
        signals[label]=dict(cut=cut,n=n,hits=hits,rate=rate,
                            enabled=bool(n>=60 and hits>=12 and hits/n>rate+.015 and lower(hits,n)>rate))
    return signals

def decide(q,meta):
    out={}
    for m,v in q.items():
        r=meta[m]['rule']
        top=max(v,key=v.get)
        reason=' · '.join(r['reasons'])
        if not reason and v[top]<r['cut']:
            reason='Eşiğin altında'
        alert=[k for k,z in meta[m]['signals'].items() if z['enabled'] and v[k]>=z['cut']]
        out[m]=dict(top=top,prob=v[top],pick=None if reason else top,reason=reason or 'Geçti',alerts=alert)
    return out

def summary(p,y):
    return dict(hits=int((p.argmax(1)==y).sum()),loss=float(loss(p,y)))

def equal_draw(models,y):
    # Same number of forecasts from each version; no feedback to the threshold.
    n=max(1,len(y)//5)
    out={}
    for name,p in models.items():
        rate=p[:,1]
        ix=np.argsort(-rate,kind='stable')[:n]
        out[name]=dict(n=n,hits=int((y[ix]==1).sum()),brier=float(np.mean((rate-(y==1))**2)))
    return out

def run(history,files,keys,reference=parents):
    full=sorted(history+[(*k,'future',None) for k in keys],key=lambda r:r[:4])
    tr,cal,valid,test,future=b.windows(full)
    box=shots(files)
    old,prev=reference(history,files,keys,full,box)
    score,info,rho=predict(full,box,tr,cal)
    rows=[r for r in full if r[4] in ('2526','2627','future')]
    if len(rows)!=len(old['1X2']) or len(rows)!=len(score['1X2']):
        raise ValueError('Misaligned data')
    days=np.array([r[0] for r in rows])
    fit=valid[~tr]&(days<'2026-04-01')
    check=valid[~tr]&~fit
    test=test[~tr]
    future=future[~tr]
    if not (fit.any() and check.any() and test.any() and max(days[check])<min(days[test])):
        raise ValueError('Season window')
    y=actual(np.array([r[-1] or (-1,)*6 for r in rows]))
    meta={}
    out={}
    for m in LABELS:
        trials={'RC14':old[m],'RC15':prev[m],'14 + 15':.5*(old[m]+prev[m])}
        if m in score:
            trials.update({'Skor':score[m],'14 + Skor':.5*(old[m]+score[m]),
                           '15 + Skor':.5*(prev[m]+score[m]),'Üç model':(old[m]+prev[m]+score[m])/3})
        if m=='HTFT':
            trials={k:aligned(v,out['1X2']) for k,v in trials.items()}
        out[m],meta[m]=route(trials,y[m],fit,check)
        if m=='1X2':
            name,scores=draw_route(trials,y[m],fit,check)
            probs=out[m]
            draw=trials[name][:,1].copy()
            probs[:,[0,2]]=norm(probs[:,[0,2]])*(1-draw[:,None])
            probs[:,1]=draw
            meta[m].update(draw_model=name,draw_brier=scores)
    coherent(out)
    validate(out)
    for m,labels in LABELS.items():
        p=out[m]
        t=y[m]
        rule=choices(m,p,t,fit,check)
        sig=alerts(p,t,fit,check,labels) if m in ('1X2','HTFT') else {}
        picked=test & rule['enabled'] & (p.max(1)>=rule['cut'])
        models={'RC14':old[m],'RC15':prev[m],'RC16':p}
        if m in score:
            models['Skor']=score[m]
        report={name:dict(**summary(q[test],t[test]),
            same=int((q[picked].argmax(1)==t[picked]).sum())) for name,q in models.items()}
        top=p.argmax(1)
        by_label={}
        for j,label in enumerate(labels):
            ix=test&(top==j)
            selected=ix&picked
            alerted=test&(p[:,j]>=sig[label]['cut'])&sig[label]['enabled'] if label in sig else test&False
            by_label[label]=dict(actual=int((t[test]==j).sum()),first=int(ix.sum()),
                correct=int((t[ix]==j).sum()),picked=int(selected.sum()),alerts=int(alerted.sum()),
                alert_hits=int((t[alerted]==j).sum()))
        meta[m].update(rule=rule,signals=sig,report=report,directions=by_label,
            n=int(test.sum()),picked=int(picked.sum()),share=concentration(m,top[test]))
        if m=='1X2':
            meta[m]['equal']=equal_draw({k:p[test] for k,p in models.items()},t[test])
    predictions={rows[i][:4]:dict(q=encode(out,i),raw=encode_score(score,i),score=info[rows[i][:4]]) for i in np.flatnonzero(future)}
    return predictions,dict(markets=meta,rho=rho,start=str(min(days[test])),end=str(max(days[test])),
        n=int(test.sum()),fit=int(fit.sum()),check=int(check.sum()))

def encode_score(score,i):
    # The goal-only expert has no corner probabilities.
    return {k:dict(zip(LABELS[k],map(float,v[i]),strict=True)) for k,v in score.items()}
