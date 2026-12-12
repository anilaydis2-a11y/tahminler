"""Independent result collection pilot. Does not modify forecasts or training data."""
import argparse, json, os, re, urllib.request
from pathlib import Path
from datetime import datetime, timedelta
from fixture_engine import norm, LEAGUES, ALIASES, TR

def number(v):
    return int(v) if type(v) in (str,int) and re.fullmatch(r'\d+',str(v)) else None

def corners(data, mid):
    if data.get('match_id') != mid: return None
    pairs=[(number(i.get('home')),number(i.get('away'))) for p in data.get('periods',[]) if p.get('period')=='All' for g in p.get('groups',[]) for i in g.get('items',[]) if i.get('key')=='corners']
    return list(pairs[0]) if len(pairs)==1 and None not in pairs[0] else None

def match(f, batch):
    code=f['league_code']; lid=LEAGUES.get(code)
    if not lid: return []
    def name(n): return norm(ALIASES.get(code,{}).get(n,n))
    out={}
    for m in batch:
        try:
            dt=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00')).astimezone(TR)
            if m['league']['id']!=lid or dt.strftime('%Y-%m-%d %H:%M')!=f['date']+' '+f['time']: continue
            if name(m['home_team']['name'])!=norm(f['home']) or name(m['away_team']['name'])!=norm(f['away']): continue
            mid=m['id']
            if not re.fullmatch(r'm_[A-Za-z0-9_-]+',mid): continue
            if mid in out and out[mid]!=m: return []
            out[mid]=m
        except (KeyError,TypeError,ValueError): continue
    return list(out.values())

def run(day, get, archive='predictions', output='results', limit=25):
    date=datetime.strptime(day,'%Y-%m-%d').date()
    forecasts=json.loads((Path(archive)/(day+'.json')).read_text())
    batch=[]; errors=[]; calls=0
    for d in (date-timedelta(days=1),date):
        try: batch.extend(get('/v1/date/'+str(d)+'?status=all')['matches'])
        except Exception as e: errors.append(f'{d}: {type(e).__name__}')
    rows=[]
    for key,item in forecasts.items():
        f=item['fixture']; row={'key':key,'fixture':f,'status':'unmatched','score':None,'half':None,'corners':None}
        rows.append(row); candidates=match(f,batch)
        if len(candidates)!=1:
            row['status']='ambiguous' if candidates else ('source_error' if errors else 'unmatched'); continue
        m=candidates[0]; mid=m['id']; row.update(match_id=mid,source='PitchAPI',provider_status=m.get('status'))
        if m.get('status')!='finished': row['status']='not_finished'; continue
        score=[number(m.get('score_home')),number(m.get('score_away'))]
        if None in score: row['status']='missing_score'; continue
        row.update(status='finished',score=score)
        if calls>=limit: row['stats_status']='budget_limit'; continue
        calls+=1
        try:
            row['corners']=corners(get('/v1/matches/'+mid+'/stats'),mid)
            row['stats_status']='ok' if row['corners'] is not None else 'missing'
        except Exception as e: row['stats_status']=type(e).__name__
    dest=Path(output); dest.mkdir(parents=True,exist_ok=True)
    payload={'date':day,'date_errors':errors,'stats_calls':calls,'rows':rows}
    (dest/(day+'.json')).write_text(json.dumps(payload,ensure_ascii=False,indent=2))
    print(json.dumps({'matches':len(rows),'finished':sum(r['status']=='finished' for r in rows),'corners':sum(r['corners'] is not None for r in rows),'half':0,'date_errors':errors,'stats_calls':calls},ensure_ascii=False))
    for r in rows: print(r['key'],r['status'],r['score'],r['corners'],r.get('stats_status',''))
    return payload

def get(path):
    key=os.environ['PITCHAPI_KEY']
    if not key: raise RuntimeError('Missing secret')
    req=urllib.request.Request('https://api.pitchapi.dev'+path,headers={'X-API-KEY':key,'Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)['data']

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--date',required=True); p.add_argument('--limit',type=int,default=25,choices=range(0,26)); a=p.parse_args(); run(a.date,get,limit=a.limit)
