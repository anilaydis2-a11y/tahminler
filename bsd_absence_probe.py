import os,json,urllib.request,urllib.parse,datetime,collections
BASE='https://sports.bzzoiro.com/api/v2/'
KEY=os.environ['BSD_API_KEY']
counts=collections.Counter(); errors=[]; fields=collections.Counter(); statuses=collections.Counter()
def get(path,params=None):
    if counts['requests']>=45: raise RuntimeError('request budget exhausted')
    counts['requests']+=1
    url=BASE+path+('?' + urllib.parse.urlencode(params) if params else '')
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'Authorization':'Token '+KEY,'Accept':'application/json'}),timeout=25) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        errors.append({'path':path,'status':e.code})
        if e.code in (401,403,429): raise RuntimeError('Access denied or rate limited: '+str(e.code)) from None
    except (OSError,ValueError) as e: errors.append({'path':path,'error':type(e).__name__})
    return None
def rows(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('results','data','events','leagues'):
            if isinstance(x.get(k),list): return x[k]
    return []
def inspect(x,path=''):
    if isinstance(x,dict):
        for k,v in x.items():
            p=path+'/'+k
            if any(t in k.lower() for t in ('unavailable','injur','suspend','absence','sidelined','excluded')):
                fields[p]+=1
                statuses[p+':'+('null' if v is None else 'empty' if v==[] or v=={} else 'present')]+=1
            inspect(v,p)
    elif isinstance(x,list):
        for v in x: inspect(v,path+'[]')
def main():
    report={}; day=datetime.datetime.now(datetime.timezone.utc).date()
    try:
        leagues=get('leagues/',{'limit':200}); report['league_catalog_count']=len(rows(leagues))
        report['league_catalog']=[{k:v for k,v in x.items() if k in ('id','name','country','country_name')} for x in rows(leagues) if isinstance(x,dict)]
        for status,start,end in [('upcoming',day,day+datetime.timedelta(days=2)),('finished',day-datetime.timedelta(days=7),day-datetime.timedelta(days=1))]:
            events=rows(get('events/',{'status':status,'date_from':str(start),'date_to':str(end),'limit':200})); report[status+'_list_count']=len(events); inspect(events,status+'/list')
            selected=[]; seen=set()
            for x in events:
                if not isinstance(x,dict) or not isinstance(x.get('id'),int): continue
                league=str(x.get('league_id',x.get('league')))
                if league not in seen: selected.append(x); seen.add(league)
            for x in events:
                if isinstance(x,dict) and isinstance(x.get('id'),int) and x not in selected: selected.append(x)
            for x in selected[:10]:
                detail=get('events/'+str(x['id'])+'/'); inspect(detail,status+'/detail'); counts[status+'_detail']+=detail is not None
    except RuntimeError as e: report['blocked']=str(e)
    finally:
        report.update(counts=dict(counts),errors=errors,absence_fields=dict(fields),field_states=dict(statuses),production_modified=False,raw_player_data_saved=False)
        os.makedirs('bsd_probe',exist_ok=True); open('bsd_probe/report.json','w').write(json.dumps(report,ensure_ascii=False,indent=2)); print(json.dumps({k:v for k,v in report.items() if k!='league_catalog'},ensure_ascii=False))
if __name__=='__main__': main()
