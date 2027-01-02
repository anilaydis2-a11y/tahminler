"""RC20. Learn independent draw and transition signals before model selection."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from rc5_engine import norm,loss
from rc17_model import MARKETS,align
from rc19_model import monthly,distribution
from rc19_eval import select

def check_windows(keys,masks):
    days=np.array([k[0] for k in keys])
    if len(set(keys))!=len(keys) or np.any(np.sum(masks,axis=0)>1):
        raise ValueError('Overlapping windows or duplicate fixtures')
    cal=~np.logical_or.reduce(masks)
    windows=[cal,*masks]
    if any(not ix.any() for ix in windows[:-1]) or any(max(days[x])>=min(days[y])
            for x,y in zip(windows,windows[1:]) if y.any()):
        raise ValueError('Invalid date order')
    return cal

def binary(x,hit,cal):
    # Only the pre-selection half season fits the stacker.
    z=StandardScaler().fit(x[cal]).transform(x)
    return LogisticRegression(C=.006,max_iter=350).fit(z[cal],hit[cal]).predict_proba(z)[:,1]

def experts(models,form,y,cal):
    pools=[models[k] for k in ('Skor','Tekil','Dengeli')]+[distribution(form)]
    def draw_features(q):
        v=q['1X2']
        h=q['HT']
        gap=np.abs(v[:,0]-v[:,2])
        return np.column_stack([v[:,1],h[:,1],q['HTFT'][:,4],gap,gap**2,
                                np.abs(h[:,0]-h[:,2]),np.minimum(v[:,0],v[:,2])])
    draw=binary(np.column_stack([draw_features(q) for q in pools]),y['1X2']==1,cal)
    scores=[]
    for i in range(9):
        # Separate one-vs-rest fits for all nine scenarios. The halves are integrated.
        a,b=divmod(i,3)
        cols=[]
        for q in pools:
            joint=q['HTFT'][:,i]
            half=q['HT'][:,a]
            final=q['1X2'][:,b]
            cols.extend([joint,half,final,joint/np.maximum(half,1e-7),half*final])
        scores.append(binary(np.column_stack(cols),y['HTFT']==i,cal))
    grid=norm(np.column_stack(scores))
    return draw,grid

def candidates(cache,grid):
    keys,models,y,masks=cache
    fit,check,test,future=masks
    cal=check_windows(keys,masks)
    if grid.shape!=(len(keys),9):
        raise ValueError('Misaligned grid')
    form,_=monthly(keys,grid,y['HTFT'],future)
    score=models['Skor']['HTFT']
    prev,_=select(score,form,y,fit,check)
    draw,scenario=experts(models,form,y,cal)
    # Keep one coherent distribution for the three displayed markets.
    ft=prev['1X2'].copy()
    ft[:,1]=.5*(ft[:,1]+draw)
    ft[:,[0,2]]=norm(ft[:,[0,2]])*(1-ft[:,1,None])
    expert=align(.65*prev['HTFT']+.35*scenario,prev['HT'],ft)
    pool={'RC19':prev,'Skor':distribution(score),
          'Form':distribution(.5*score+.5*form),
          'Uzman':distribution(expert),
          'Karma':distribution(.7*prev['HTFT']+.3*models['Tekil']['HTFT'])}
    return pool,draw,scenario

def costs(q,y,ix):
    return {m:float(loss(p[ix],y[m][ix])) for m,p in q.items()}

def choose(pool,y,fit,check):
    n,k=int(fit.sum()),int(check.sum())
    if n<60 or k<35:
        return dict(source='RC19',trial=None,fit=n,check=k,reason='Örnek az')
    first={name:sum(costs(q,y,fit).values()) for name,q in pool.items()}
    trial=min(first,key=first.get)
    base=costs(pool['RC19'],y,check)
    val=costs(pool[trial],y,check)
    # A model must improve joint risk on both blocks without a large single-market loss.
    delta=sum(base.values())-sum(val.values())
    ok=trial!='RC19' and first['RC19']-first[trial]>.001 and delta>.001 and all(
        val[m]<=base[m]+.005 for m in MARKETS)
    return dict(source=trial if ok else 'RC19',trial=trial,fit=n,check=k,first=first,
        validation=val,base=base,reason='İki dönemde geçti' if ok else 'RC19 korundu')

def route(pool,leagues,y,fit,check):
    q={m:p.copy() for m,p in pool['RC19'].items()}
    meta={}
    for l in sorted(set(leagues)):
        ix=leagues==l
        rule=choose(pool,y,ix&fit,ix&check)
        # Reduce sampling noise in individual leagues.
        w=rule['fit']/(rule['fit']+100.) if rule['source']!='RC19' else 0.
        for m in MARKETS:
            q[m][ix]=(1-w)*q[m][ix]+w*pool[rule['source']][m][ix]
        meta[l]=dict(**rule,weight=w)
    return q,meta

def limits(p,y,leagues,fit,check,old,last,prev):
    """Select voting rule on fit. Verify support and precision on check."""
    top=p.argmax(1)
    conf=p.max(1)
    votes=(top==old).astype(int)+(top==last)+(top==prev)
    base=float(np.quantile(conf[fit],.60))
    threshold=np.full(len(p),base)
    by={}
    for code in sorted(set(leagues)):
        here=leagues==code
        ix=here&fit
        n=int(ix.sum())
        if n>=60:
            # Raise the requirement when the training-period probabilities are overconfident.
            offset=float((conf[ix]-(top[ix]==y[ix])).sum()/(n+100.))
            cut=max(base,float(np.quantile(conf[ix],.6))+max(0.,offset))
        else:
            cut=base
        threshold[here]=cut
        by[code]=dict(cut=cut,n=n)
    def metrics(mask,v):
        ix=mask&(votes>=v)&(conf>=threshold)
        return dict(n=int(ix.sum()),hits=int((top[ix]==y[ix]).sum()),base=int((prev[ix]==y[ix]).sum()))
    # Penalize extra disagreements and fall back to unanimity when evidence is weak.
    extra=(votes==2)&(conf>=threshold)
    def marginal(mask):
        x=mask&extra
        return dict(n=int(x.sum()),correct=int((top[x]==y[x]).sum()),base=int((prev[x]==y[x]).sum()))
    add=[marginal(ix) for ix in (fit,check)]
    needed=2 if all(t['n']>=25 and t['correct']>t['base'] for t in add) else 3
    return votes,threshold,dict(needed=needed,by=by,base=base,extra=add,fit=metrics(fit,needed),
                                validation=metrics(check,needed))
