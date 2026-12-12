import os,json,urllib.request,urllib.parse,unicodedata
from pathlib import Path
from datetime import date

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())

def pair(v):
    if not isinstance(v,dict): return None
    p=[v.get('home'),v.get('away')]
    return p if all(type(x) is int and x>=0 for x in p) else None

def main():
    day=date.fromisoformat(os.environ['TEST_DATE']).isoformat()
    rows=json.loads((Path('results')/(day+'.json')).read_text())['rows']
    key=os.environ.get('API_FOOTBALL_KEY')
    if not key: raise SystemExit('API_FOOTBALL_KEY missing')
    url='https://v3.football.api-sports.io/fixtures?'+urllib.parse.urlencode({'date':day,'timezone':'Europe/Istanbul'})
    req=urllib.request.Request(url,headers={'x-apisports-key':key})
    with urllib.request.urlopen(req,timeout=45) as r: data=json.load(r)
    errors=data.get('errors'); batch=data.get('response',[])
    out={'date':day,'errors':errors,'count':len(batch),'paging':data.get('paging'),'rows':[]}
    for row in rows:
        f=row['fixture']; candidates=[]
        for m in batch:
            teams=m.get('teams',{}); fx=m.get('fixture',{}); league=m.get('league',{}); score=m.get('score',{})
            h=teams.get('home',{}).get('name',''); a=teams.get('away',{}).get('name','')
            if norm(h)!=norm(f['home']) or norm(a)!=norm(f['away']): continue
            candidates.append({'id':fx.get('id'),'date':fx.get('date'),'status':fx.get('status',{}).get('short'),'league':league,'home':h,'away':a,'fulltime':pair(score.get('fulltime')),'halftime':pair(score.get('halftime'))})
        out['rows'].append({'key':row['key'],'fixture':f,'pitch_score':row.get('score'),'candidates':candidates})
    Path('half-pilot.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
    print(json.dumps(out,ensure_ascii=False,indent=2))
    if errors: raise SystemExit('API returned errors; see artifact')
if __name__=='__main__': main()
