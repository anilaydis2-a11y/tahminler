"""Run after RC17. Append pre-kickoff decisions, never promote or edit parent models."""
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
from rc17_daily import parent as prior_parent, integrity as prior_integrity, prediction
from rc17_model import MARKETS
from rc18_eval import run
from rc18_model import monitor,severe

ARCH=Path('rc18_shadow')
FILES=['rc18_model.py','rc18_eval.py','rc18_daily.py','rc17_model.py','rc17_daily.py','rc17_policy.py']

def integrity(markets):
    if set(markets)!=set(MARKETS):
        raise ValueError('Incomplete market set')
    for m,labels in MARKETS.items():
        v=markets[m]
        q=v['q']
        for obj in (q,v['signal_p']):
            if set(obj)!=set(labels) or any(not isfinite(x) or not 0<=x<=1 for x in obj.values()):
                raise ValueError('Probability range')
        if abs(sum(q.values())-1)>1e-8 or v['top'] not in labels or q[v['top']]!=max(q.values()):
            raise ValueError('Invalid top choice')
        if any(v[k] not in labels for k in ('proposal','decision','baseline')) or not set(v['alerts'])<=set(labels):
            raise ValueError('Unknown class')
        if v['pick'] is not None and (v['pick'] not in v['alerts'] or v['pick']!=v['decision']):
            raise ValueError('Unsupported selection')
        if v['candidate'] is not None and (v['candidate']!=v['decision'] or v['candidate'] not in v['alerts']):
            raise ValueError('Unsupported candidate')
        if v['pick'] is not None and v['pick']!=v['candidate']:
            raise ValueError('Selection changed')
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
    p=read(Path('rc17_shadow')/(digest(k)+'.json'))
    prior=prior_parent(k,match)
    prior_integrity(p["markets"])
    if (checksum(p)!=p['checksum'] or p['parent']!=prior['checksum'] or p['parent_time']!=prior['captured']
            or not datetime.fromisoformat(prior['captured'])<=datetime.fromisoformat(p['captured'])<kickoff(k)
            or fixture_key(p['fixture'])!=k):
        raise ValueError('RC17 parent mismatch')
    return p

def tally(counts,v,truth,p,active):
    counts['n']+=1
    for k,x in [('rc17',p['top']),('rc18',v['decision']),('top',v['top']),('package3',active)]:
        counts[k]+=int(x==truth)
        if v['pick'] is not None:
            counts['same_'+k]+=int(x==truth)
    if v['pick'] is not None:
        counts['selected']+=1
        if p['pick'] is not None:
            counts['common']+=1
            counts['common17']+=int(p['pick']==truth)
            counts['common18']+=int(v['pick']==truth)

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
            raise ValueError('RC18 identity')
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
        for m,v in r['markets'].items():
            if p['markets'][m]['top']!=v['baseline']:
                raise ValueError('Changed baseline')
        if 'HTFT' in results:
            results['HT']=results['HTFT'].split('/')[0]
        for m,v in r['markets'].items():
            if m not in results:
                continue
            if now<kickoff(k):
                raise ValueError('Premature result')
            tally(totals[m],v,results[m],p['markets'][m],prediction(match['p'],m))
    return today,totals,rolling(past)

def rolling(past):
    recent=sorted(past,key=lambda row:row['captured'])[-60:]
    info={}
    for m,labels in MARKETS.items():
        info[m]={}
        for key in ('top','decision','candidate'):
            vals=[labels.index(row['markets'][m][key]) for row in recent if row['markets'][m][key] is not None]
            info[m][key]=monitor(m,vals)
        info[m]['blocked']=severe(m,info[m]['candidate'])
    return info

def reference(meta,prev):
    if any(meta[k]!=prev['meta'][k] for k in ('n','start','end','fit','check')):
        raise ValueError('Different comparison period')
    for m,stats in meta['markets'].items():
        p=prev['meta']['markets'][m]
        r=p['reports']['RC17']
        a=stats['pairs']['all']
        if (a['rc17']!=r['hits'] or a['n17']!=p['picked'] or a['pick17']!=p['correct']
                or abs(stats['rc17']['loss']-r['loss'])>1e-8):
            raise ValueError('Different RC17 reference '+m)

def execute(engine=run):
    from rc18_page import render
    now=datetime.now(TR)
    day=str(now.date())
    prev=read(DOC/'rc17-status.json')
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
            raise ValueError('Different RC17 model')
        markets=predictions[k[:4]]
        for m,v in markets.items():
            if v['baseline']!=p['markets'][m]['top'] or inp!=p['inputs']:
                raise ValueError('Changed parent data')
            v.update(candidate=v['pick'])
            if recent[m]['blocked']:
                v['pick']=None
        save(dict(fixture=p['fixture'],markets=markets,version=version,parent=p['checksum'],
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
                    market=m,label=label,probability=prob,top=int(v['top']==label),proposal=int(v['proposal']==label),decision=int(v['decision']==label),
                    signal_p=v['signal_p'][label],signal=int(label in v['alerts']),selected=int(v['pick']==label),rc17=int(v['baseline']==label)))
    data=dict(day=day,generated=end.isoformat(),active='Package3',promotion=False,version=version,
        today=cards,meta=meta,live=live,recent=recent,picked=sum(x['selected'] for x in rows))
    html=render(data)
    csvout('rc18-directions.csv',[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        for k,v in r.items()} for r in rows],'day time league home away market label probability top proposal decision signal_p signal selected rc17')
    dump(DOC/'rc18-status.json',data)
    atomic(DOC/'rc18.html',html)
    print('RC18',len(cards),'matches,',data['picked'],'filtered choices. Package3 active.')
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
