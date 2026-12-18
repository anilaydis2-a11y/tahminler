import os,json,urllib.request,urllib.error,datetime,unicodedata,re
from pathlib import Path
from collections import Counter
BASE='https://sportapi.ai/api'
LEAGUES={'T1':'Turkey Super Lig','D1':'Germany Bundesliga','D2':'Germany 2 Bundesliga','I1':'Italy Serie A','I2':'Italy Serie B','E0':'England Premier League','E1':'England Championship','E2':'England League One','SP1':'Spain La Liga','SP2':'Spain Segunda Division','F1':'France Ligue 1','F2':'France Ligue 2','P1':'Portugal Primeira Liga','N1':'Netherlands Eredivisie'}
def norm(s):
    return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',str(s).casefold().replace('ı','i')).encode('ascii','ignore').decode())
def get(path):
    global calls, stopped
    if stopped or calls>=60: return {'error':'budget_or_stop'}
    calls+=1
    try:
        req=urllib.request.Request(BASE+path,headers={'X-Api-Key':os.environ['SPORTAPI_KEY'],'Accept':'application/json'})
        with urllib.request.urlopen(req,timeout=20) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (401,403,429): stopped=True
        return {'error':'HTTP '+str(e.code)}
    except Exception as e: return {'error':type(e).__name__}
def data(x): return x.get('data') if isinstance(x,dict) else x
def fields(x):
    if isinstance(x,dict): return {k:fields(v) for k,v in x.items()}
    if isinstance(x,list): return {'count':len(x),'sample':fields(x[0]) if x else None}
    return type(x).__name__
def main():
    global calls,stopped
    calls=0; stopped=False
    if not os.environ.get('SPORTAPI_KEY'): raise SystemExit('SPORTAPI_KEY missing')
    now=datetime.datetime.now(datetime.timezone.utc); day=(now+datetime.timedelta(hours=3)).date().isoformat()
    out=Path('player_probe_output');out.mkdir(exist_ok=True)
    league=get('/leagues'); fixtures=get('/fixtures/date/'+day)
    pub=json.loads(Path('docs/fixture-publication.json').read_text())
    rows=data(fixtures); rows=rows if isinstance(rows,list) else []
    results=[]; samples=[]
    for key in pub.get('matches',[]) if pub.get('date')==day else []:
        code,h,a=key
        matches=[r for r in rows if isinstance(r,dict) and norm(r.get('home_team'))==norm(h) and norm(r.get('away_team'))==norm(a)]
        entry={'key':key,'matches':len(matches),'status':'unmatched'}
        if len(matches)==1 and str(matches[0].get('id','')).isdigit():
            r=matches[0]; ident=str(r['id']); line=get('/fixtures/'+ident+'/lineups'); detail=get('/fixtures/'+ident)
            entry.update(status='matched',provider_league=r.get('league_name'),fixture_status=r.get('status'),lineup_schema=fields(line),detail_schema=fields(detail))
            samples.append({'key':key,'fixture':r,'lineups':line,'detail':detail,'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat()})
        results.append(entry)
    report={'observed_at':now.isoformat(),'date':day,'publication_date':pub.get('date'),'calls':calls,'league_schema':fields(league),'fixture_schema':fields(fixtures),'expected_leagues':LEAGUES,'matches':results,'matched':sum(r['status']=='matched' for r in results),'injury_endpoint_verified':False,'probability_adjustment':False,'errors':{k:v.get('error') for k,v in [('leagues',league),('fixtures',fixtures)] if isinstance(v,dict) and v.get('error')}}
    for name,obj in [('report',report),('leagues',league),('samples',samples)]: (out/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Requests:',calls,'Matched:',report['matched'],'/',len(results),'Errors:',report['errors'])
if __name__=='__main__': main()
