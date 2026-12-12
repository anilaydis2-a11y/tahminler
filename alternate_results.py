import os,json,urllib.request,urllib.parse,unicodedata,re,copy
from pathlib import Path
from datetime import datetime,date
from zoneinfo import ZoneInfo
TR=ZoneInfo('Europe/Istanbul')
LEAGUES={'D2':79,'E0':39,'E1':40,'E2':41,'EC':43,'F2':62,'I2':136,'SC0':179,'SC1':180,'SC2':181,'SC3':182,'SP2':141,'E3':42,'T1':203,'D1':78,'SP1':140,'I1':135,'F1':61,'N1':88,'B1':144,'P1':94,'G1':197}
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold().replace('ı','i').replace('ß','ss')) if c.isalnum())
ALIASES={'T1':[('Corum','Corum FK'),('Amedspor','Amed SK','Amed Sportif')],'D2':[('Magdeburg','1. FC Magdeburg'),('Nurnberg','1. FC Nürnberg','FC Nurnberg'),('Bielefeld','Arminia Bielefeld'),('Kaiserslautern','1. FC Kaiserslautern')],'F2':[('Nancy','AS Nancy Lorraine','AS Nancy'),('Clermont','Clermont Foot')],'D1':[('Hamburg','Hamburger SV','Hamburger SV Hamburg'),('Schalke 04','FC Schalke 04')],'B1':[('Genk','KRC Genk'),('Oud-Heverlee Leuven','OH Leuven','Oud Heverlee Leuven')],'SC1':[('Partick','Partick Thistle')]}
def canonical(code,s):
    n=norm(s)
    for group in ALIASES.get(code,[]):
        if n in map(norm,group): return norm(group[0])
    return n

def pair(v): return isinstance(v,list) and len(v)==2 and all(type(x) is int and x>=0 for x in v)
def score(v):
    p=[v.get('home'),v.get('away')] if isinstance(v,dict) else None
    return p if pair(p) else None

def get(endpoint,**params):
    req=urllib.request.Request('https://v3.football.api-sports.io/'+endpoint+'?'+urllib.parse.urlencode(params),headers={'x-apisports-key':os.environ['API_FOOTBALL_KEY']})
    with urllib.request.urlopen(req,timeout=40) as r: d=json.load(r)
    if d.get('errors') or d.get('paging',{}).get('total',1)>1: raise RuntimeError('API error or incomplete pagination')
    return d['response']

def candidates(f,batch):
    code=f['league_code']; out=[]
    for m in batch:
        try:
            fx=m['fixture']; t=m['teams']; dt=datetime.fromisoformat(fx['date']);
            if dt.tzinfo is None or dt.astimezone(TR).strftime('%Y-%m-%d %H:%M')!=f['date']+' '+f['time']: continue
            if m['league']['id']!=LEAGUES.get(code): continue
            if any(canonical(code,t[k]['name'])!=canonical(code,f[k]) for k in ('home','away')): continue
            out.append(m)
        except (KeyError,TypeError,ValueError): continue
    return out

def enrich(payload,batch,fetch,limit=5):
    out=copy.deepcopy(payload); diagnostics=[]; calls=0
    for r in out['rows']:
        f=r['fixture']; c=candidates(f,batch); d={'key':r['key'],'candidates':len(c),'status':'unmatched'}; diagnostics.append(d)
        if len(c)!=1: continue
        m=c[0]; fx=m['fixture']; mid=fx['id']; d['id']=mid
        if fx['status']['short']!='FT': d['status']='not_finished'; continue
        ft=score(m['score'].get('fulltime')); ht=score(m['score'].get('halftime'))
        if not ft or (r.get('score') is not None and r['score']!=ft): d['status']='score_conflict_or_missing'; continue
        if r.get('status')=='finished' and not pair(r.get('score')): continue
        if r.get('status')!='finished' and r.get('status') not in ('unmatched','source_error'): continue
        if r.get('status')!='finished': r.update(status='finished',score=ft,source='API-Football',match_id=str(mid),provider_status='FT')
        r['api_football_id']=mid; d['status']='matched'
        if ht is not None and all(x<=y for x,y in zip(ht,ft)):
            if r.get('half') is None: r.update(half=ht,half_source='API-Football')
            elif r['half']!=ht: d['half_conflict']=True
        if r.get('corners') is None and calls<limit:
            calls+=1
            try:
                stats=fetch('fixtures/statistics',fixture=mid); vals=[]
                for side in ('home','away'):
                    teamid=m['teams'][side]['id']; v=[i['value'] for s in stats if s['team']['id']==teamid for i in s['statistics'] if i['type']=='Corner Kicks']; vals.append(v[0] if len(v)==1 else None)
                if pair(vals): r.update(corners=vals,corners_source='API-Football')
            except Exception as e: d['stats_error']=type(e).__name__
        d.update(half=r.get('half'),corners=r.get('corners'))
    return out,diagnostics,calls

def main():
    day=date.fromisoformat(os.environ['TEST_DATE']).isoformat(); p=Path('results')/(day+'.json'); payload=json.loads(p.read_text()); batch=get('fixtures',date=day,timezone='Europe/Istanbul'); out,diag,calls=enrich(payload,batch,get)
    report={'date':day,'fixtures':len(batch),'stats_calls':calls,'diagnostics':diag,'proposed':out}; Path('alternate-pilot.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)); print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
