"""Pre-match side data, always kept separate from the no-price forecast."""
from datetime import datetime,timedelta
from pathlib import Path
from collections import defaultdict
from urllib.parse import urlparse
from math import isfinite
import player_absence,rc12_sources as sources
from rc5_daily import fixture_key,read,sha,DOC
from rc6_daily import kickoff
from rc5_data import TR

def auxiliary(f,now,records):
    # Optional paired xG estimates and provisional XIs. Do not export personal names.
    found=defaultdict(set)
    for r in records:
        try:
            link=urlparse(r['source'])
            when=datetime.fromisoformat(r['observed_at'])
            if (fixture_key(r)!=fixture_key(f) or not link.hostname or link.scheme!='https'
                or not now-timedelta(hours=24)<=when<=now<kickoff(fixture_key(f))):
                continue
            if r.get('kind')=='xg':
                pair=tuple(float(r[k]) for k in ('home_xg','away_xg'))
                if all(isfinite(x) and 0<=x<=15 for x in pair):
                    found['xg'].add(pair)
            if (r.get('kind')=='probable' and r['team'] in [f['home'],f['away']] and
                isinstance(r['players'],list) and len(r['players'])==11 and
                len({n.strip().casefold() for n in r['players'] if isinstance(n,str) and n.strip()})==11):
                found['probable'].add(r['team'])
        except (ValueError,KeyError,TypeError,AttributeError):
            continue
    return dict(xg=list(next(iter(found['xg']))) if len(found['xg'])==1 else None,
                probable=len(found['probable']))

def demand(game,now,kick,choice):
    offers=defaultdict(list)
    for r in game.get('rows',[]):
        try:
            stamp=datetime.fromisoformat(r['observed'])
            if (r['market']=='Maç sonucu' and r['option'] in ('1','X','2') and
                r['unit'] in ('sıra','adet','alt sınır') and now-timedelta(hours=6)<=stamp<=now<kick
                and isfinite(float(r['value'])) and float(r['value'])>0):
                offers[r['site'],r['unit']].append((float(r['value']),r['option']))
        except (ValueError,TypeError,KeyError):
            continue
    leaders=[]
    for (site,unit),vals in offers.items():
        top=(min if unit=='sıra' else max)(v for v,_ in vals)
        opts=[o for v,o in vals if v==top]
        if len(opts)==1:
            leaders.append(dict(site=site,unit=unit,option=opts[0],same=choice==opts[0],choices=len(vals)))
    return leaders

def load(now):
    prices,stamp=sources.price_table()
    info=read(DOC/'rc1-status.json')
    evidence=read(DOC/'rc3-inputs.json')
    if evidence['sha256'].get('data/fixtures.csv')!=stamp:
        prices={}
    games={}
    try:
        market=read(DOC/'piyasa.json')
        if (market['day']==str(now.date()) and not market['preview'] and
            market['protocol']=='Package3-publication-v1' and
            now-timedelta(hours=6)<=datetime.fromisoformat(market['generated'])<=now):
            games={fixture_key(f):f for f in market['matches'] if not f['started']}
    except (OSError,ValueError,TypeError,KeyError):
        pass
    lineups=sources.load_optional(Path('rc12_lineups.json'))
    optional=sources.load_optional(Path('rc14_context.json'))
    def get(f,q,t):
        k=fixture_key(f)
        context=sources.context(f,q,t,prices,stamp,info,lineups)
        context.update(auxiliary(f,t,optional))
        context['demand']=demand(games.get(k,{}),t,kickoff(k),max(q['1X2'],key=q['1X2'].get))
        try:
            records=player_absence.load(f,t,kickoff(k))
            context['injury']=sum(x['kind']=='injury' for x in records)
            context['suspension']=sum(x['kind']=='suspension' for x in records)
        except (ValueError,TypeError,AttributeError):
            context.update(injury=None,suspension=None)
        return context
    return get
