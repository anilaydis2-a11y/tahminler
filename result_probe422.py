"""Bounded, read-only provider schema diagnostic; no credentials in reports."""
import os,json,urllib.request,urllib.error,urllib.parse
from pathlib import Path
from collections import Counter
import results_engine as pitch
from result_repair42 import candidates,half,complete
from alternate_results import pair

def schema(x,p='',out=None):
    if out is None:out=Counter()
    if isinstance(x,dict):
        for k,v in x.items():
            if isinstance(k,str) and k.isidentifier():schema(v,p+'/'+k,out)
    elif isinstance(x,list):
        for v in x:schema(v,p+'[]',out)
    else:out[p+':'+type(x).__name__]+=1
    return out

def run(day='2026-12-19',root=Path('.')):
    rows=json.loads((root/'results'/f'{day}.json').read_text())['rows']; pending=[r for r in rows if not complete(r)]
    report={'date':day,'pending_matches':len(pending),'providers':{},'production_modified':False}
    def probe(name,key,base,paths,header):
        d={'requests':0,'responses':[]};report['providers'][name]=d
        if not os.getenv(key):d['state']='missing_key';return
        for path in paths:
            d['requests']+=1
            try:
                req=urllib.request.Request(base+path,headers={header:('Token ' if name=='BSD' else '')+os.environ[key],'Accept':'application/json'})
                with urllib.request.urlopen(req,timeout=20) as r:x=json.load(r)
                d['responses'].append({'path':path,'schema':dict(schema(x))})
            except urllib.error.HTTPError as e:
                d['responses'].append({'path':path,'http':e.code})
                if e.code in (401,403,429):break
            except Exception as e:d['responses'].append({'path':path,'error':type(e).__name__})
    from datetime import date,timedelta
    prev=str(date.fromisoformat(day)-timedelta(days=1))
    ids=[r['match_id'] for r in pending if str(r.get('match_id','')).startswith('m_')][:5]
    probe('PitchAPI','PITCHAPI_KEY','https://api.pitchapi.dev',['/v1/date/'+d+'?status=all' for d in (prev,day)]+['/v1/matches/'+i+'/stats' for i in ids],'X-API-KEY')
    probe('SportAPI','SPORTAPI_KEY','https://sportapi.ai/api',['/fixtures/date/'+day],'X-Api-Key')
    probe('BSD','BSD_API_KEY','https://sports.bzzoiro.com/api/v2/',['events/?'+urllib.parse.urlencode({'status':'finished','date_from':day,'date_to':day,'limit':200})],'Authorization')
    dest=root/'result_probe422';dest.mkdir(exist_ok=True);(dest/'report.json').write_text(json.dumps(report,indent=2));print('Provider diagnostic:',{k:v['requests'] for k,v in report['providers'].items()})
if __name__=='__main__':run(os.getenv('PROBE_DATE','2026-12-19'))
