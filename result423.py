"""Conservative supplementary result ingestion; no forecast writes."""
import os,json,csv,urllib.request,urllib.parse,urllib.error
from pathlib import Path
from datetime import datetime,timedelta
from collections import Counter
from alternate_results import canonical,pair,TR
from result_coverage import atomic
BSD=dict(zip('T1 D1 D2 I1 I2 E0 E1 E2 SP1 SP2 F1 F2 P1 N1'.split(),[11,5,94,4,100,1,12,86,3,38,6,89,2,10]))
SPORT=dict(zip(BSD,[16,2,68103,3,68104,24,53,54,1,68102,9,68105,13,8]))
def candidate(f,m,provider):
    try:
        code=f['league_code']; b=provider=='BSD'
        if m['league_id']!=(BSD if b else SPORT).get(code):return False
        dt=datetime.fromisoformat(m['event_date' if b else 'kickoff_utc'].replace('Z','+00:00'))
        if dt.tzinfo is None or str(dt.astimezone(TR).date())!=f['date']:return False
        if abs((dt-datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR)).total_seconds())>7200:return False
        return all(canonical(code,m[s+'_team'])==canonical(code,f[s]) for s in ('home','away'))
    except (KeyError,TypeError,ValueError,AttributeError):return False

def extract(m,provider):
    if str(m.get('status','')).lower() not in ('finished','ft','full_time','full time','completed'):return None
    if any(m.get(k) is not None for k in ('extra_time_score','penalty_shootout','penalty_home','penalty_away')):return None
    ft=[m.get('home_score'),m.get('away_score')]; ht=[m.get('home_score_ht'),m.get('away_score_ht')]
    if not pair(ft):return None
    return ft,ht if pair(ht) and all(a<=b for a,b in zip(ht,ft)) else None

def apply(r,batches):
    found=[]
    for provider,rows in batches.items():
        c=[m for m in rows if candidate(r['fixture'],m,provider)]
        if len(c)>1:return 'ambiguous_'+provider
        if not c:continue
        v=extract(c[0],provider)
        if v is None:return 'unconfirmed_finish_'+provider
        mid=c[0].get('id')
        if not isinstance(mid,(str,int)) or isinstance(mid,bool) or not str(mid).strip():return 'missing_id_'+provider
        found.append((provider,mid,*v))
    if not found:return 'unmatched'
    ft=found[0][2]; halves=[x[3] for x in found if x[3] is not None]
    if any(x[2]!=ft for x in found) or (pair(r.get('score')) and r['score']!=ft):return 'score_conflict'
    if halves and (any(h!=halves[0] for h in halves) or (pair(r.get('half')) and r['half']!=halves[0])):return 'half_conflict'
    if pair(r.get('half')) and any(a>b for a,b in zip(r['half'],ft)):return 'half_conflict'
    if r.get('status') not in ('finished','unmatched','ambiguous','source_error','not_finished','missing_score'):return 'status_conflict'
    changed=[]
    if not pair(r.get('score')) or r.get('status')!='finished':
        r.update(score=ft,status='finished',score_source=found[0][0]);changed.append('score')
    if halves and not pair(r.get('half')):r.update(half=halves[0],half_source=next(x[0] for x in found if x[3] is not None));changed.append('half')
    if changed:r['supplementary_ids']={x[0]:x[1] for x in found}
    return '+'.join(changed) or 'unchanged'

def pending(r):
    from rc3_results import postponed
    if postponed(r):return 0
    if r.get('status')!='finished' or not pair(r.get('score')):return 9
    return int(not pair(r.get('half')) or any(a>b for a,b in zip(r['half'],r['score'])))+3*int(not pair(r.get('corners')))

class Fetch:
    def __init__(self):self.calls=Counter();self.stopped=set();self.errors=[]
    def __call__(self,provider,day):
        b=provider=='BSD'; key=os.getenv('BSD_API_KEY' if b else 'SPORTAPI_KEY')
        if not key or provider in self.stopped or self.calls[provider]>=12:return []
        self.calls[provider]+=1
        url=('https://sports.bzzoiro.com/api/v2/events/?'+urllib.parse.urlencode(dict(status='finished',date_from=day,date_to=day,limit=200))) if b else 'https://sportapi.ai/api/fixtures/date/'+day
        try:
            req=urllib.request.Request(url,headers={('Authorization' if b else 'X-Api-Key'):('Token ' if b else '')+key,'Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=20) as response:d=json.load(response)
            rows=d['results' if b else 'data']
            if not isinstance(rows,list) or (b and (d.get('next') or d.get('count')!=len(rows))) or (not b and d.get('success') is not True):raise ValueError('incomplete response')
            return rows
        except urllib.error.HTTPError as e:
            self.errors.append([provider,day,e.code]);self.stopped.add(provider);return []
        except Exception as e:self.errors.append([provider,day,type(e).__name__]);return []

def run(root=Path('.'),now=None,fetch=None):
    now=now or datetime.now(TR);fetch=fetch or Fetch();report=[]; cache={}; daily_cache={}
    paths=sorted((root/'results').glob('*.json'),reverse=True)
    for p in paths:
        try:day=datetime.fromisoformat(p.stem).date()
        except ValueError:continue
        if not now.date()-timedelta(days=30)<=day<=now.date():continue
        data=json.loads(p.read_text());before=json.dumps(data,sort_keys=True)
        keys=Counter(r['key'] for r in data['rows'])
        for r in data['rows']:
            f=r['fixture']; n=pending(r)
            if not n or keys[r['key']]!=1 or now<datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR)+timedelta(hours=3):continue
            if f['date']!=p.stem:continue
            # Only request supplementary scores when FT or HT is missing.
            if n==3:state='corners_only'
            else:
                if p.stem not in cache:
                    cache[p.stem]={}
                    for provider in ('BSD','SportAPI'):
                        batch=[]
                        for d in (day-timedelta(days=1),day):
                            k=(provider,str(d))
                            if k not in daily_cache:daily_cache[k]=fetch(*k)
                            batch.extend(daily_cache[k])
                        cache[p.stem][provider]=batch
                state=apply(r,cache[p.stem])
            report.append(dict(date=p.stem,key=r['key'],before=n,after=pending(r),state=state))
        if json.dumps(data,sort_keys=True)!=before:atomic(p,data)
    docs=root/'docs';docs.mkdir(exist_ok=True)
    with (docs/'result423.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['date','key','before','after','state']);w.writeheader();w.writerows(report)
    summary=dict(before=sum(r['before'] for r in report),after=sum(r['after'] for r in report),states=dict(Counter(r['state'] for r in report)),calls=dict(getattr(fetch,'calls',{})),errors=getattr(fetch,'errors',[]))
    atomic(docs/'result423.json',summary);print('Result423:',summary)
    return report
if __name__=='__main__':run()
