"""Run after RC16. Append pre-kickoff decisions, never promote or edit parent models."""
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
from rc16_daily import parent_pair
from rc17_model import MARKETS
from rc17_policy import run

ARCH=Path('rc17_shadow')
FILES=['rc17_model.py','rc17_policy.py','rc17_daily.py','rc16_scores.py','rc5_engine.py','rc5_data.py',
       'rc12_model.py','rc13_model.py','rc15_model.py','rc6_engine.py','rc11_model.py']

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
        if v['alt'] not in labels or v['score_top'] not in labels or not set(v['alerts'])<=set(labels):
            raise ValueError('Unknown class')
        if v['pick'] is not None and (v['pick'] not in v['alerts'] or v['pick'] not in [v['top'],v['alt']]):
            raise ValueError('Unsupported selection')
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
    p=read(Path('rc16_shadow')/(digest(k)+'.json'))
    _,prior=parent_pair(k,match)
    if (checksum(p)!=p['checksum'] or p['parent']!=prior['checksum'] or p['parent_time']!=prior['captured']
            or not datetime.fromisoformat(prior['captured'])<=datetime.fromisoformat(p['captured'])<kickoff(k)
            or fixture_key(p['fixture'])!=k):
        raise ValueError('RC16 parent mismatch')
    return p

def prediction(q,m):
    values=q[m] if m!='HT' else {l:sum(q['HTFT'][l+'/'+k] for k in '1X2') for l in '1X2'}
    return max(values,key=values.get)

def tally(counts,directions,v,truth,baseline,active):
    counts['n']+=1
    for k in ('top','alt','score_top','pick'):
        counts[k]+=int(v[k]==truth)
    counts['rc16']+=int(baseline==truth)
    counts['package3']+=int(active==truth)
    if v['pick'] is not None:
        counts['selected']+=1
        counts['same16']+=int(baseline==truth)
        counts['same3']+=int(active==truth)
    directions[truth]['actual']+=1
    for k in ('top','alt','pick','alert'):
        for label in (v['alerts'] if k=='alert' else [v[k]]):
            if label is not None:
                directions[label][k]+=1
                directions[label][k+'_hits']+=int(label==truth)

def audit(matches,now,version):
    totals={m:Counter() for m in MARKETS}
    by={m:{l:Counter() for l in labels} for m,labels in MARKETS.items()}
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
            raise ValueError('RC17 identity')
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
        if 'HTFT' in results:
            results['HT']=results['HTFT'].split('/')[0]
        for m,v in r['markets'].items():
            if m not in results:
                continue
            if now<kickoff(k):
                raise ValueError('Premature result')
            tally(totals[m],by[m],v,results[m],prediction(p['q'],m),prediction(match['p'],m))
    return today,totals,by,rolling_blocks(past)

def rolling_blocks(past):
    # Use the last eligible candidates, even while blocked, so the guard can recover.
    blocked=[]
    recent=sorted(past,key=lambda r:r['captured'])[-60:]
    for m in MARKETS:
        counts=Counter(r['markets'][m]['candidate'] for r in recent if r['markets'][m]['candidate'])
        n=sum(counts.values())
        if n<30:
            continue
        share=(counts['1/1']+counts['2/2'] if m=='HTFT' else max(counts.values()))/n
        if share>=(.90 if m=='HTFT' else .95):
            blocked.append(m)
    return blocked

def reference(meta,prev):
    if any(meta[k]!=prev['meta'][k] for k in ('n','start','end')):
        raise ValueError('Different comparison period')
    for m in ('1X2','HTFT'):
        hist=prev['meta']['markets'][m]
        if hist['report']['Skor']['hits']!=meta['markets'][m]['reports']['Skor']['hits']:
            raise ValueError('Unexpected score reference')
        meta['markets'][m]['reports']['RC16']=dict(hist['report']['RC16'])
        if m=='1X2':
            v=hist['equal']['RC16']
            meta['markets'][m]['reports']['RC16'].update(equal_n=v['n'],equal_hits=v['hits'],brier=v['brier'])

def execute(engine=run):
    from rc17_page import render
    now=datetime.now(TR)
    day=str(now.date())
    prev=read(DOC/'rc16-status.json')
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
    today,_,_,blocked=audit(matches,now,version)
    predictions,meta=engine(history,files,[k[:4] for k in keys])
    reference(meta,prev)
    if set(predictions)!={k[:4] for k in keys} or any(sha(Path('data')/k)!=v for k,v in files.items()):
        raise ValueError('Input change or missing prediction')
    for k in keys:
        if k in today:
            continue
        p=parent(k,matches[k[:4]])
        if p['checksum']!=parents[k]['checksum'] or p['version']!=prev['version']:
            raise ValueError('Different RC16 model')
        markets=predictions[k[:4]]
        for m,v in markets.items():
            v.update(candidate=v['pick'],baseline=prediction(p['q'],m))
            if m in blocked:
                v['pick']=None
        save(dict(fixture=p['fixture'],markets=markets,version=version,parent=p['checksum'],
            parent_time=p['captured'],inputs=inp,snapshot=src['snapshot'],snapshot_protocol=src['protocol']),
            datetime.now(TR))
    end=datetime.now(TR)
    if str(end.date())!=day:
        raise ValueError('Day changed')
    today,live,by,blocked=audit(matches,end,version)
    cards=[today[k] for k in sorted(keys,key=lambda x:x[4]) if end<kickoff(k)]
    rows=[]
    for r in cards:
        f=r['fixture']
        for m,v in r['markets'].items():
            for label,prob in v['q'].items():
                rows.append(dict(day=day,time=f['time'],league=f['league_code'],home=f['home'],away=f['away'],
                    market=m,label=label,probability=prob,top=int(v['top']==label),balanced=int(v['alt']==label),
                    signal=int(label in v['alerts']),selected=int(v['pick']==label),rc16=int(v['baseline']==label)))
    data=dict(day=day,generated=end.isoformat(),active='Package3',promotion=False,version=version,
        today=cards,meta=meta,live=live,by=by,blocked=blocked,picked=sum(x['selected'] for x in rows))
    html=render(data)
    csvout('rc17-directions.csv',[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        for k,v in r.items()} for r in rows],'day time league home away market label probability top balanced signal selected rc16')
    dump(DOC/'rc17-status.json',data)
    atomic(DOC/'rc17.html',html)
    print('RC17',len(cards),'matches,',data['picked'],'filtered choices. Package3 active.')
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
