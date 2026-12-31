"""Optional FPL experiments. Neither the published model nor RC16 selections use the trials."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from math import log
import numpy as np
from rc15_sources import get,aggregate,stamp,pl
from rc5_engine import ft,independent,dc
from rc5_daily import fixture_key
from rc6_daily import kickoff

def team_data(tid,rows,players,fixtures,live,now):
    samples=[]
    starts=Counter()
    for item in rows:
        v=fixtures[item['id']]
        if (not v['finished'] or v['kickoff_time']!=item['time'] or
            not now-timedelta(days=80)<stamp(item['time'])<now-timedelta(hours=2)
            or tid not in (v['team_h'],v['team_a'])):
            raise ValueError('Historical identity')
        side='h' if v['team_h']==tid else 'a'
        game=live[v['event']]
        own,xi=aggregate(v,side,game)
        against,_=aggregate(v,'a' if side=='h' else 'h',game)
        if abs(own-item['xg'])>.001:
            raise ValueError('Revised history')
        samples.append([own,against])
        starts.update(xi)
    if len(samples)<3 or len(rows)!=len({i['id'] for i in rows}):
        raise ValueError('Insufficient xG')
    missing=[players[i]['element_type'] for i,n in starts.items() if n*2>len(samples)
        and i in players and players[i]['team']==tid and players[i]['status'] in ('i','s')
        and players[i].get('news_added') and now-timedelta(days=90)<=stamp(players[i]['news_added'])<=now]
    xg,xga=np.mean(samples,axis=0)
    return dict(n=len(samples),xg=float(xg),xga=float(xga),gk=missing.count(1),
                defence=missing.count(2),attack=missing.count(3)+missing.count(4))

def experiment(pair,base,rho):
    # Fixed sensitivity scenarios, NOT fitted injury coefficients.
    expected=[]
    adjusted=[]
    for i,t in enumerate(pair):
        rival=pair[1-i]
        trial=np.clip(.8*base[i]+.1*(t['xg']+rival['xga']),.08,3.7)
        expected.append(trial)
        shift=.02*(rival['defence']-t['attack'])+.04*rival['gk']
        adjusted.append(np.clip(trial*(1+np.clip(shift,-.10,.10)),.08,3.7))
    def prob(values):
        h,a=(np.array([v]) for v in values)
        return dict(zip('1X2',ft(dc(independent(h,a),h,a,rho))[0].tolist()))
    return dict(teams=pair,control=prob(base),xg=prob(expected),players=prob(adjusted))

def observe(cards,models,rho,now,reader=get):
    eligible=[r for r in cards if r['fixture']['league_code']=='E0' and r['context'].get('fpl')
              and now<kickoff(fixture_key(r['fixture']))]
    if not eligible:
        return {},'Uygun FPL gözlemi yok'
    try:
        info=reader('bootstrap-static')
        ids={pl(t['name']):t['id'] for t in info['teams']}
        players={p['id']:p for p in info['elements']}
        fixtures={f['id']:f for f in reader('fixtures')}
        rounds={fixtures[v['id']]['event'] for r in eligible for side in ('home','away')
                for v in r['context']['fpl'][side]['samples'] if v['id'] in fixtures}
        def get_round(n):
            try:
                return {r['id']:r for r in reader('event/'+str(n)+'/live')['elements']}
            except Exception:
                return {}
        rounds=sorted(rounds,reverse=True)[:9]
        with ThreadPoolExecutor(3) as pool:
            live=dict(zip(rounds,pool.map(get_round,rounds)))
    except Exception as e:
        return {},'FPL erişimi · '+type(e).__name__
    out={}
    for row in eligible:
        try:
            f=row['fixture']
            key=fixture_key(f)
            src=row['context']['fpl']
            match=fixtures[src['event']]
            if (stamp(match['kickoff_time'])!=kickoff(key) or match['started'] is not False or
                any(ids[pl(f[s])]!=match['team_'+s[0]] for s in ('home','away'))):
                continue
            data=[team_data(ids[pl(f[s])],src[s]['samples'],players,fixtures,live,now) for s in ('home','away')]
            out[key]=experiment(data,models[key[:4]]['score']['goals'],rho)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError):
            continue
    return out,f'{len(out)}/{len(eligible)} FPL deneyi'

def evaluate(counter,obs,y):
    if not obs:
        return
    counter['n']+=1
    for k in ('control','xg','players'):
        counter[k]-=log(max(1e-12,obs[k][y]))
