"""Read-only pre-kickoff observations. These values are never training labels."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from urllib.request import urlopen
from math import isfinite
import json
from rc8_results import identity,team,summary,LEAGUES,fetch
from rc5_daily import fixture_key
from rc6_daily import kickoff

FPL='https://fantasy.premierleague.com/api/'
def get(path):
    with urlopen(FPL+path+'/',timeout=7) as r:
        return json.load(r)

def stamp(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise ValueError('Timezone required')
    return t

def pl(s):
    return team('E0','Tottenham' if s=='Spurs' else s)

def aggregate(f,side,live):
    # Take player IDs from this specific fixture, never from today's transfers.
    bps,=[r for r in f['stats'] if r['identifier']=='bps']
    ids=[x['element'] for x in bps[side]]
    if len(ids)!=len(set(ids)) or not 11<=len(ids)<=20:
        raise ValueError('Unverified player count')
    starters=[]
    xg=0.
    members={v['id'] for v in live.values() if any(x['fixture']==f['id'] for x in v['explain']) and v['stats']['minutes']>0}
    if not members.issubset({x['element'] for k in ('h','a') for x in bps[k]}):
        raise ValueError('Incomplete player list')
    for i in ids:
        v=live[i]
        if [x['fixture'] for x in v['explain']]!=[f['id']]:
            raise ValueError('Double week or fixture mismatch')
        val=float(v['stats']['expected_goals'])
        if not isfinite(val) or not 0<=val<=12:
            raise ValueError('Invalid xG')
        xg+=val
        if v['stats']['starts']==1:
            starters.append(i)
    if len(starters)!=11 or xg>15:
        raise ValueError('Incomplete XI')
    return xg,starters

def fpl(games,now,read=get):
    boot=read('bootstrap-static')
    fixtures=read('fixtures')
    players={p['id']:p for p in boot['elements']}
    teams={pl(t['name']):t['id'] for t in boot['teams']}
    if len(teams)!=len(boot['teams']):
        raise ValueError('Ambiguous teams')
    past=[v for v in fixtures if v['finished'] is True and v['event'] and v['kickoff_time']
          and now-timedelta(days=80)<stamp(v['kickoff_time'])<now-timedelta(hours=2)]
    rounds=sorted({v['event'] for v in past},reverse=True)[:9]
    def data(e):
        try:
            return {r['id']:r for r in read('event/'+str(e)+'/live')['elements']}
        except (OSError,KeyError,TypeError,ValueError):
            return {}
    with ThreadPoolExecutor(3) as pool:
        by_week=dict(zip(rounds,pool.map(data,rounds)))
    def roster(tid):
        flags=[]
        for p in players.values():
            if p['team']!=tid or p['status'] not in ('i','s','d') or not p.get('news_added'):
                continue
            if now-timedelta(days=90)<=stamp(p['news_added'])<=now:
                flags.append(dict(name=p['web_name'],code=p['status'],reported=p['news_added']))
        samples=[]
        xi=Counter()
        for v in sorted(past,key=lambda r:r['kickoff_time'],reverse=True):
            if v['event'] not in by_week or tid not in (v['team_h'],v['team_a']):
                continue
            side='h' if tid==v['team_h'] else 'a'
            try:
                xg,starters=aggregate(v,side,by_week[v['event']])
            except (ValueError,KeyError,TypeError):
                continue
            samples.append(dict(id=v['id'],time=v['kickoff_time'],xg=round(xg,3)))
            xi.update(starters)
            if len(samples)==5:
                break
        n=len(samples)
        core=[players[i]['web_name'] for i,k in xi.most_common() if n>=3 and k*2>n and i in players
              and players[i]['team']==tid and players[i]['status']=='a']
        return dict(flags=flags,regulars=core,samples=samples,
                    xg=round(sum(v['xg'] for v in samples)/n,3) if n>=3 else None)
    out={}
    for f in games:
        k=fixture_key(f)
        h,a=[teams.get(pl(f[t])) for t in ('home','away')]
        hits=[v for v in fixtures if v['team_h']==h and v['team_a']==a and v['started'] is False
              and v['kickoff_time'] and stamp(v['kickoff_time'])==kickoff(k)]
        if len(hits)==1 and h!=a and h and a and now<kickoff(k):
            out[k]=dict(event=hits[0]['id'],home=roster(h),away=roster(a))
    return out

def eleven(f,eid,d):
    header=d['header']
    c,=header['competitions']
    if (str(header['id'])!=eid or str(c['id'])!=eid or header['league']['slug']!=LEAGUES[f['league_code']]
        or c['status']['type']['state']!='pre' or not identity(c,f)):
        raise ValueError('ESPN identity mismatch')
    result={}
    for side in ('home','away'):
        group,=[x for x in d['rosters'] if x['homeAway']==side]
        t,=[x for x in c['competitors'] if x['homeAway']==side]
        if group['team']['id']!=t['team']['id']:
            raise ValueError('Team mismatch')
        players=[p['athlete'] for p in group['roster'] if p.get('starter') is True]
        if len(players)==len({x['id'] for x in players})==11 and all(p['displayName'].strip() for p in players):
            result[side]=[p['displayName'] for p in players]
    return result

def collect(games,now):
    games=[f for f in games if now<kickoff(fixture_key(f))]
    info={fixture_key(f):dict(fpl=None,espn={},status='Kadro saati bekleniyor') for f in games}
    eng=[f for f in games if f['league_code']=='E0']
    status='Kapsam dışı'
    if eng:
        try:
            data=fpl(eng,now)
            for k,v in data.items():
                info[k]['fpl']=v
            status=f'{len(data)}/{len(eng)} eşleşme'
        except Exception as e:
            status='Erişilemedi · '+type(e).__name__
    def process(job):
        code,day=job
        slug=LEAGUES[code]
        try:
            board=fetch(slug,day)
        except Exception:
            board={}
        for f in batches[job]:
            item=info[fixture_key(f)]
            try:
                eid,=[str(e['id']) for e in board['events'] if identity(e['competitions'][0],f)]
                if not eid.isdigit():
                    raise ValueError()
                item['espn']=eleven(f,eid,summary(slug,eid))
                item.update(status='ESPN · '+str(len(item['espn']))+'/2',event=eid)
            except Exception:
                item['status']='ESPN · doğrulanmış kadro alınamadı'
    batches={}
    for f in games:
        t=kickoff(fixture_key(f))
        if t-now<=timedelta(minutes=100):
            from datetime import timezone
            batches.setdefault((f['league_code'],t.astimezone(timezone.utc).date()),[]).append(f)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(process,batches))
    return info,status
