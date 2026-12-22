"""Field-level repair; never alter forecasts or invent scores."""
import json, re, os, csv, html
from pathlib import Path
from datetime import datetime,timedelta
from collections import Counter
import results_engine as api
from alternate_results import canonical,pair
from result_coverage import history,key,merge,atomic

def candidates(f,batch,previous):
    out={}; conflict=False
    for m in batch:
        try:
            dt=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00')).astimezone(api.TR)
            code=f['league_code']; mid=m['id']
            if m['league']['id']!=api.LEAGUES.get(code) or str(dt.date())!=f['date']:continue
            if any(canonical(code,m[s+'_team']['name'])!=canonical(code,f[s]) for s in ('home','away')):continue
            if not re.fullmatch(r'm_[A-Za-z0-9_-]+',mid):continue
            if mid in out and out[mid]!=m:conflict=True
            out[mid]=m
        except (KeyError,TypeError,ValueError,AttributeError):continue
    if conflict:return []
    if previous and previous.startswith('m_'):return [out[previous]] if previous in out else []
    return list(out.values())

def half(m,ft):
    # Only explicitly labelled halftime score fields; no inference from final score.
    vals=[]
    for a,b in [('score_home_ht','score_away_ht'),('half_time_score_home','half_time_score_away'),('halftime_score_home','halftime_score_away'),('score_home_halftime','score_away_halftime')]:
        v=[api.number(m.get(a)),api.number(m.get(b))]
        if pair(v):vals.append(v)
    for k in ('halftime','half_time','halftime_score','score_halftime'):
        v=m.get(k)
        if isinstance(v,dict):
            p=[api.number(v.get(s)) for s in ('home','away')]
            if pair(p):vals.append(p)
    return vals[0] if vals and all(v==vals[0] for v in vals) and all(a<=b for a,b in zip(vals[0],ft)) else None

def complete(r):return r.get('status')=='finished' and all(pair(r.get(k)) for k in ('score','half','corners')) and all(a<=b for a,b in zip(r['half'],r['score']))

def enrich(r,m,get,budget):
    if m.get('status')!='finished':return 'not_finished',0
    ft=[api.number(m.get('score_'+s)) for s in ('home','away')]
    if not pair(ft):return 'missing_score',0
    if pair(r.get('score')) and r['score']!=ft:return 'score_conflict',0
    mid=m['id']; old=r.get('match_id')
    if isinstance(old,str) and old.startswith('m_') and old!=mid:return 'id_conflict',0
    ht=half(m,ft)
    if pair(r.get('half')) and ht and r['half']!=ht:return 'half_conflict',0
    r.update(status='finished',score=ft,match_id=mid,provider_status='finished');r.setdefault('source','PitchAPI');r.setdefault('score_source','PitchAPI')
    if not pair(r.get('half')) and ht:r.update(half=ht,half_source='PitchAPI')
    calls=0
    if not pair(r.get('corners')) and budget>0:
        calls=1
        try:
            c=api.corners(get('/v1/matches/'+mid+'/stats'),mid)
            if pair(c):r.update(corners=c,corners_source='PitchAPI')
        except Exception: return 'stats_error',calls
    return 'complete' if complete(r) else 'missing_fields',calls

def run(root=Path('.'),now=None,get=None):
    now=now or datetime.now(api.TR); idx=history(root/'data'); report=[]; budget=25; date_budget=8; batches={}
    for p in sorted((root/'predictions').glob('*.json'), key=lambda p: (p.stem != str(now.date()-timedelta(days=1)), p.stem != str(now.date()), p.stem), reverse=False):
        day=datetime.fromisoformat(p.stem).date()
        if not now.date()-timedelta(days=30)<=day<=now.date():continue
        dest=root/'results'/p.name;dest.parent.mkdir(exist_ok=True); payload=json.loads(dest.read_text()) if dest.exists() else {'date':p.stem,'rows':[]}
        before=json.dumps(payload,sort_keys=True)
        for k,item in json.loads(p.read_text()).items():
            f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=api.TR)
            if now<kick+timedelta(hours=3):continue
            matches=[r for r in payload['rows'] if r['key']==k]
            if len(matches)>1:continue
            r=matches[0] if matches else dict(key=k,fixture=f,status='unmatched',score=None,half=None,corners=None)
            if any(r['fixture'].get(x)!=f.get(x) for x in ('league_code','date','time','home','away')):continue
            from rc3_results import postponed
            if postponed(r):
                report.append(dict(date=p.stem,key=k,state='postponed',missing_score=True,missing_half=True,missing_corners=True,pending=0))
                continue
            state,_=merge(r,idx.get(key(f),[]))
            if not complete(r) and get:
                if day not in batches and date_budget>=2:
                    batch=[];ok=True
                    for d in (day-timedelta(days=1),day):
                        date_budget-=1
                        try:batch.extend(get('/v1/date/'+str(d)+'?status=all')['matches'])
                        except Exception:ok=False
                    batches[day]=batch if ok else None
                batch=batches.get(day)
                if batch is not None:
                    c=candidates(f,batch,str(r.get('match_id') or ''))
                    if len(c)==1:state,n=enrich(r,c[0],get,budget);budget-=n
                    else:state='ambiguous' if c else 'unmatched_or_conflict'
                else:state='date_budget_or_source_error'
            if not matches:payload['rows'].append(r)
            valid=r.get('status')=='finished' and pair(r.get('score')); ht=valid and pair(r.get('half')) and all(a<=b for a,b in zip(r['half'],r['score'])); co=valid and pair(r.get('corners'))
            report.append(dict(date=p.stem,key=k,state='complete' if complete(r) else state,missing_score=not valid,missing_half=not ht,missing_corners=not co,pending=9 if not valid else int(not ht)+3*int(not co)))
        if json.dumps(payload,sort_keys=True)!=before:atomic(dest,payload)
    d=root/'docs';d.mkdir(exist_ok=True); fields=['date','key','state','missing_score','missing_half','missing_corners','pending']
    with (d/'result-repair42.csv').open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(report)
    (d/'result-repair42.html').write_text('<meta charset="utf-8"><h1>Sonuç eksikleri</h1><a href="live-audit.html">Gerçekleşen tahminler</a> · <a href="result-repair42.csv">CSV</a><p>Bekleyen kategori sayısı (sonuç önbelleği): '+str(sum(r['pending'] for r in report))+'</p><table border="1"><tr>'+''.join('<th>'+x+'</th>' for x in fields)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(r[x]))+'</td>' for x in fields)+'</tr>' for r in report)+'</table>',encoding='utf-8')
    print('Result repair:',dict(Counter(r['state'] for r in report)))
    return report
if __name__=='__main__':run(get=api.get if os.getenv('PITCHAPI_KEY') else None)
