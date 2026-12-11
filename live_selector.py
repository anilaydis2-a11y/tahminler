"""Parallel live forecasts; replay the exact V3.3 candidate training protocol."""
import csv, math, json, os
from collections import defaultdict
from datetime import datetime
import markets, advanced, ensemble, evaluation, selector
from adaptive import choose


def policy(path='selector-policy.csv'):
    with open(path, encoding='utf-8', newline='') as f:
        return {(r['league'],r['market']):r['selected'] for r in csv.DictReader(f) if r['status']=='Aday' and int(r['test_n'])>=100 and int(r['validation_n'])>=100 and float(r['poisson_log_loss'])-float(r['selector_log_loss'])>=.005 and float(r['selector_brier'])<=float(r['poisson_brier'])}


def replay(history,today):
    past=[]; pending=[]; day=None; month=None; fit=None; elo=ensemble.Elo(); train=defaultdict(list); params={}; records=defaultdict(list)
    for m in sorted(history,key=lambda m:m['date']):
        d=m['date']
        if d>=today: continue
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
            base={'Poisson':probs,'Dixon-Coles':q[market]}
            if market=='1X2': base['ELO']=elo.predict(m)
            if m['season']=='2324': train[market].append((list(base.values()),y)); continue
            if m['season'] not in ('2425','2526','2627'): continue
            if market not in params and len(train[market])>=100: params[market]=ensemble.learn(train[market])
            if market in params:
                w,t=params[market]; base['Ensemble']=ensemble.calibrate(ensemble.blend(list(base.values()),w),t)
            records[market].append((d,{k:-math.log(max(1e-15,v[y])) for k,v in base.items()}))
    for old in pending: elo.update(old)
    past.extend(pending)
    if (today.year,today.month)!=month: fit=advanced.fit(past,today)
    return fit,elo,params,records


def forecast(state,fx,p,today,pol):
    fit,elo,params,records=state; q=advanced.predict(fit,fx) if fit else {}; out={}
    for market,probs in [('1X2',p['1x2']),('OU 2.5',p['ou']['2.5'])]:
        wanted=pol.get((fx['league_code'],market),'Poisson'); base={'Poisson':probs}
        if market in q:
            base['Dixon-Coles']=q[market]
            if market=='1X2': base['ELO']=elo.predict(fx)
            if market in params:
                w,t=params[market]; base['Ensemble']=ensemble.calibrate(ensemble.blend(list(base.values()),w),t)
            name,_,_=choose(records[market],today,list(base)); weights=selector.dynamic_weights(records[market],today,list(base))
            candidates=dict(base,Adaptive=base[name],Dynamic={k:sum(weights[n]*base[n][k] for n in weights) for k in probs})
        else: candidates=base
        actual=wanted if wanted in candidates else 'Poisson'; v=candidates[actual]
        if set(v)!=set(probs) or not all(math.isfinite(x) and 0<=x<=1 for x in v.values()) or abs(sum(v.values())-1)>1e-8: actual='Poisson'; v=probs
        out[market]={'requested':wanted,'model':actual,'probabilities':v,'baseline':probs}
    return out


def attach(items,data,today):
    pol=policy(); states={}
    for item in items:
        fx=item['fixture']; code=fx['league_code']
        try:
            if code not in states: states[code]=replay(markets.load_history(data,code),today)
            item['live_selector']=forecast(states[code],fx,item['prediction'],today,pol)
        except Exception as e:
            print('V3.3.1 fallback',code,type(e).__name__,str(e)); item['live_selector']=forecast((None,None,{},{}),fx,item['prediction'],today,pol)
