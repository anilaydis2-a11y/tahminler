"""Fill missing results only; never change archived forecasts."""
import json, os
from pathlib import Path
from datetime import datetime,timedelta
from alternate_results import TR,get,enrich,pair,ProviderError

def incomplete(r):
    return r.get('status') in ('unmatched','source_error','not_finished','missing_score','ambiguous') or (r.get('status')=='finished' and (not pair(r.get('half')) or not pair(r.get('corners'))))

def refresh(root='results', fetch=get, today=None, date_limit=5, stats_limit=5):
    today=today or datetime.now(TR).date()
    paths=[]
    for p in Path(root).glob('*.json'):
        try: day=datetime.fromisoformat(p.stem).date()
        except ValueError: continue
        if today-timedelta(days=30)<=day<=today: paths.append((day,p))
    # Rotate older dates using last attempt, avoiding starvation.
    queue=[]
    for day,p in paths:
        payload=json.loads(p.read_text()); rows=payload['rows']
        if any(incomplete(r) for r in rows): queue.append((payload.get('alternate_attempt',''),-day.toordinal(),p,payload))
    for _,__,p,payload in sorted(queue)[:date_limit]:
        subset=dict(payload,rows=[r for r in payload['rows'] if incomplete(r)])
        try:
            batch=fetch('fixtures',date=p.stem,timezone='Europe/Istanbul')
            out,diag,calls=enrich(subset,batch,fetch,limit=stats_limit)
        except Exception as e:
            payload['alternate_error']=str(e) if isinstance(e,ProviderError) else type(e).__name__
            payload['alternate_attempt']=datetime.now(TR).isoformat()
            temp=p.with_suffix('.tmp'); temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)); temp.replace(p)
            print(p.stem,'alternate unavailable:',payload['alternate_error']); continue
        payload.pop('alternate_error',None)
        payload['alternate_diagnostics']=diag
        stats_limit-=calls
        updates={r['key']:r for r in out['rows']}
        payload['rows']=[updates.get(r['key'],r) for r in payload['rows']]
        payload['alternate_attempt']=datetime.now(TR).isoformat()
        temp=p.with_suffix('.tmp'); temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2)); temp.replace(p)
        print(p.stem,'alternate matched',sum(d['status']=='matched' for d in diag),'stats calls',calls,'remaining',sum(incomplete(r) for r in payload['rows']))

if __name__=='__main__':
    if os.getenv('API_FOOTBALL_KEY'): refresh()
    else: print('Missing API_FOOTBALL_KEY; cache preserved')
