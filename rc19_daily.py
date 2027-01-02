"""Run after RC18. Append pre-kickoff decisions, never promote or edit parent models."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from math import isfinite
from threadpoolctl import threadpool_limits
from rc5_data import TR,read_history
from rc5_daily import DOC,read,sha,atomic,dump,fixture_key,upcoming,csvout
from rc6_daily import digest,kickoff,production
from rc10_daily import verify_snapshot
from rc14_daily import checksum,store_once
from rc18_daily import parent as prior_parent, integrity as prior_integrity, prediction
from rc17_model import MARKETS
from rc19_eval import run
from rc18_model import monitor,severe

ARCH=Path('rc19_shadow')
FILES=['rc19_model.py','rc19_eval.py','rc19_daily.py','rc18_daily.py','rc18_eval.py','rc18_model.py']

def integrity(markets):
    if set(markets)!=set(MARKETS):
        raise ValueError('Incomplete market set')
    for m,labels in MARKETS.items():
        v=markets[m]
        q=v['q']
        if set(q)!=set(labels) or any(not isfinite(x) or not 0<=x<=1 for x in q.values()):
            raise ValueError('Probability range')
        if abs(sum(q.values())-1)>1e-8 or v['top'] not in labels or q[v['top']]!=max(q.values()):
            raise ValueError('Invalid top choice')
        if any(v[k] not in labels for k in ('rc17','rc18','package3')) or not 0<=v['threshold']<=1:
            raise ValueError('Invalid reference')
        agree=v['rc17']==v['rc18']==v['package3']
        ok=(agree and v['top']==v['package3'] and q[v['top']]>=v['threshold'] and not v['validation_block'])
        if agree!=v['agree'] or v['candidate']!=(v['top'] if ok else None):
            raise ValueError('Invalid consensus')
        if v['pick']!=(None if v['recent_block'] else v['candidate']):
            raise ValueError('Invalid pick')
    matrix=markets['HTFT']['q']
    for l in '1X2':
        if (abs(sum(matrix[l+'/'+s] for s in '1X2')-markets['HT']['q'][l])>1e-8 or
            abs(sum(matrix[s+'/'+l] for s in '1X2')-markets['1X2']['q'][l])>1e-8):
            raise ValueError('Marginal inconsistency')

def save(row,t):
    k=fixture_key(row['fixture'])
    if (row.get('example') or str(t.astimezone(TR).date())!=k[0] or
            not datetime.fromisoformat(row['parent_time'])<=t<kickoff(k)):
        return False
    integrity(row['markets'])
    return store_once(ARCH/(digest(k)+'.json'),dict(row,captured=t.isoformat()))

def parent(k,match):
    p=read(Path('rc18_shadow')/(digest(k)+'.json'))
    prior=prior_parent(k,match)
    prior_integrity(p["markets"])
    if (checksum(p)!=p['checksum'] or p['parent']!=prior['checksum'] or p['parent_time']!=prior['captured']
            or not datetime.fromisoformat(prior['captured'])<=datetime.fromisoformat(p['captured'])<kickoff(k)
            or fixture_key(p['fixture'])!=k):
        raise ValueError('RC18 parent mismatch')
    return p

def tally(counts,v,truth):
    counts['n']+=1
    counts['selected']+=int(v['pick'] is not None)
    counts['agreed']+=int(v['agree'])
    for key in ('rc17','rc18','package3','top'):
        hit=int(v[key]==truth)
        counts[key]+=hit
        if v['pick'] is not None:
            counts['same_'+key]+=hit
        if v['agree']:
            counts['agree_'+key]+=hit

def validate_parent(markets,p,match):
    for m,v in markets.items():
        r=p['markets'][m]
        if (v['rc17']!=r['baseline'] or v['rc18']!=r['decision']
                or v['package3']!=prediction(match['p'],m)):
            raise ValueError('Changed parent forecasts')

def audit(matches,now,version):
    totals={m:Counter() for m in MARKETS}

    cache=set()
    today={}
    past=[]
    for path in sorted(ARCH.glob('*.json')):
        r=read(path)
        k=fixture_key(r['fixture'])
        match=matches[k[:4]]
        t=datetime.fromisoformat(r['captured'])
        if (k!=match['key'] or path.stem!=digest(k) or checksum(r)!=r['checksum'] or r.get('example')
            or t>now or t>=kickoff(k) or str(t.astimezone(TR).date())!=k[0]):
            raise ValueError('RC19 identity')
        p=parent(k,match)
        if p['checksum']!=r['parent'] or p['captured']!=r['parent_time'] or datetime.fromisoformat(p['captured'])>t:
            raise ValueError('Parent chronology')
        verify_snapshot(r['snapshot'],k[0],r['inputs'],r['snapshot_protocol'],cache)
        integrity(r['markets'])
        if r['version']!=version:
            continue
        if k[0]==str(now.date()):
            today[k]=r
        else:
            past.append(r)
        results=dict(match['results'])
        validate_parent(r['markets'],p,match)
        if 'HTFT' in results:
            results['HT']=results['HTFT'].split('/')[0]
        for m,v in r['markets'].items():
            if m not in results:
                continue
            if now<kickoff(k):
                raise ValueError('Premature result')
            tally(totals[m],v,results[m])
    return today,totals,rolling(past)

def rolling(past):
    recent=sorted(past,key=lambda row:row['captured'])[-60:]
    info={}
    for m,labels in MARKETS.items():
        info[m]={}
        for key in ('top','candidate'):
            vals=[labels.index(row['markets'][m][key]) for row in recent if row['markets'][m][key] is not None]
            info[m][key]=monitor(m,vals)
        info[m]['blocked']=severe(m,info[m]['candidate'])
    return info

def reference(meta,prev):
    if any(meta[k]!=prev['meta'][k] for k in ('n','start','end','fit','check')):
        raise ValueError('Different comparison period')
    for m,stats in meta['markets'].items():
        p=prev['meta']['markets'][m]
        for key in ('n','rc17','rc18'):
            if stats['all'][key]!=p['pairs']['all'][key]:
                raise ValueError('RC18 replay mismatch '+m)
        if stats['on18']['n']!=p['pairs']['on18']['n']:
            raise ValueError('RC18 selection mismatch')

def execute(engine=run):
    from rc19_page import render
    now=datetime.now(TR)
    day=str(now.date())
    prev=read(DOC/'rc18-status.json')
    src=read(DOC/'rc10-status.json')
    if any(s['day']!=day or s['promotion'] or s['active']!='Package3' for s in (src,prev)):
        raise ValueError('Stale input')
    history,_,files=read_history(day)
    inp=digest(files)
    if inp!=src['inputs']:
        raise ValueError('Training data changed')
    verify_snapshot(src['snapshot'],day,inp,src['protocol'],set())
    version=digest([prev['version'],{k:sha(Path(k)) for k in FILES}])
    matches=production(day)
    keys=[matches[k]['key'] for k in sorted(upcoming(day,now))]
    parents={fixture_key(r['fixture']):r for r in prev['today']}
    if any(k not in parents or matches[k[:4]]['results'] for k in keys):
        raise ValueError('Parent coverage')
    ARCH.mkdir(exist_ok=True)
    today,_,recent=audit(matches,now,version)
    predictions,meta=engine(history,files,[k[:4] for k in keys],matches)
    reference(meta,prev)
    if set(predictions)!={k[:4] for k in keys} or any(sha(Path('data')/k)!=v for k,v in files.items()):
        raise ValueError('Input change or missing prediction')
    for k in keys:
        if k in today:
            continue
        p=parent(k,matches[k[:4]])
        if p['checksum']!=parents[k]['checksum'] or p['version']!=prev['version']:
            raise ValueError('Different RC18 model')
        entry=predictions[k[:4]]
        markets=entry['markets']
        validate_parent(markets,p,matches[k[:4]])
        if inp!=p['inputs']:
            raise ValueError('Parent used a different dataset')
        for m,v in markets.items():
            v['recent_block']=recent[m]['blocked']
            v['pick']=None if recent[m]['blocked'] else v['candidate']
        save(dict(fixture=p['fixture'],profile=entry['profile'],markets=markets,version=version,parent=p['checksum'],
            parent_time=p['captured'],inputs=inp,snapshot=src['snapshot'],snapshot_protocol=src['protocol']),
            datetime.now(TR))
    end=datetime.now(TR)
    if str(end.date())!=day:
        raise ValueError('Day changed')
    today,live,recent=audit(matches,end,version)
    cards=[today[k] for k in sorted(keys,key=lambda x:x[4]) if end<kickoff(k)]
    rows=[]
    for r in cards:
        f=r['fixture']
        for m,v in r['markets'].items():
            for label,prob in v['q'].items():
                rows.append(dict(day=day,time=f['time'],league=f['league_code'],home=f['home'],away=f['away'],
                    market=m,label=label,probability=prob,top=int(v['top']==label),
                    rc17=int(v['rc17']==label),rc18=int(v['rc18']==label),package3=int(v['package3']==label),
                    agreement=int(v['agree'] and v['rc17']==label),draw_watch=int(label=='X' and v['draw_watch']),
                    selected=int(v['pick']==label)))
    data=dict(day=day,generated=end.isoformat(),active='Package3',promotion=False,version=version,
        today=cards,meta=meta,live=live,recent=recent,picked=sum(x['selected'] for x in rows))
    html=render(data)
    csvout('rc19-directions.csv',[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        for k,v in r.items()} for r in rows],'day time league home away market label probability top rc17 rc18 package3 agreement draw_watch selected')
    dump(DOC/'rc19-status.json',data)
    atomic(DOC/'rc19.html',html)
    print('RC19',len(cards),'matches,',data['picked'],'filtered choices. Package3 active.')
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
