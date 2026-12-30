"""RC14 prospective evaluation. No production model, training or pick writes."""
from pathlib import Path
from datetime import datetime,timedelta
from collections import Counter,defaultdict
from math import log
import json
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS
from rc5_daily import DOC,read,sha,atomic,dump,csvout,fixture_key,encode,upcoming
from rc5_data import TR,read_history
from rc6_daily import digest,kickoff,production
from rc10_daily import once,verify_snapshot
from rc10_metrics import bootstrap
from rc11_daily import integrity
from rc13_daily import archive as prior_archive,LEGACY_PROTOCOLS
from rc14_model import run,pick
from rc14_sources import load
from rc14_page import render

ARCH=Path('rc14_shadow')
FILES=('rc14_model.py','rc14_daily.py','rc14_sources.py')
NAMES={'1X2':'Maç sonucu','HTFT':'İY/MS','BTTS':'KG','OU 1.5':'1,5 gol','OU 2.5':'2,5 gol','OU 3.5':'3,5 gol',
       'CORNER 8.5':'8,5 korner','CORNER 9.5':'9,5 korner','CORNER 10.5':'10,5 korner'}

def checksum(row):
    return digest({k:v for k,v in row.items() if k!='checksum'})

def store_once(path,r):
    if path.exists():
        return False
    once(path,json.dumps(dict(r,checksum=digest(r)),ensure_ascii=False,allow_nan=False).encode())
    return True

def capture(record,match,now):
    key=fixture_key(record['fixture'])
    if (key!=match['key'] or record['package3']!=match['p'] or key[0]!=str(now.astimezone(TR).date())
        or not datetime.fromisoformat(match['cap'])<=now<kickoff(key) or record.get('example')):
        return False
    integrity(record['q'])
    return store_once(ARCH/(digest(key)+'.json'),dict(record,captured=now.isoformat(),parent_time=match['cap']))

def previous(matches,day,states):
    groups=[]
    for id_ in (*LEGACY_PROTOCOLS,states[13]['protocol']):
        events,_,counts=prior_archive(matches,day,states,id_)
        groups.append(dict(protocol=id_,fixtures=counts['fixtures'],settled=len(events),
            pending=counts['pending'],hits=sum(e['models']['RC13']==e['actual'] for e in events)))
    return groups

def audit(matches,now,id_,parent):
    today={}
    events=defaultdict(list)
    cache=set()
    counts=Counter()
    for path in sorted(ARCH.glob('*.json')):
        r=read(path)
        if checksum(r)!=r['checksum']:
            raise ValueError('RC14 checksum mismatch')
        k=fixture_key(r['fixture'])
        match=matches.get(k[:4])
        if (not match or path.stem!=digest(k) or k!=match['key'] or r['parent_time']!=match['cap']
            or r['package3']!=match['p'] or r.get('example')):
            raise ValueError('RC14 fixture mismatch')
        cap=datetime.fromisoformat(r['captured'])
        if not datetime.fromisoformat(match['cap'])<=cap<kickoff(k) or str(cap.astimezone(TR).date())!=k[0] or cap>now:
            raise ValueError('RC14 time mismatch')
        integrity(r['q'])
        verify_snapshot(r['snapshot'],k[0],r['inputs'],r['parent_protocol'],cache)
        if r['protocol']!=id_:
            counts['other']+=1
            continue
        if r['parent_protocol']!=parent:
            raise ValueError('RC14 parent mismatch')
        counts['fixtures']+=1
        if k[0]==str(now.date()):
            today[k]=r
        for m,labels in LABELS.items():
            y=match['results'].get(m)
            if y is None:
                counts['waiting' if now<kickoff(k)+timedelta(hours=3) else 'overdue']+=1
                continue
            if now<kickoff(k):
                raise ValueError('Premature result')
            a,b=r['package3'][m],r['q'][m]
            events[m].append(dict(day=k[0],truth=y,base=a,model=b,choice=r['choices'][m],
                odds=r['context']['odds'] if m=='1X2' else None))
    return today,events,dict(counts)

def evaluate(events,day,overdue):
    live={}
    for m,labels in LABELS.items():
        items=events[m]
        if not items:
            continue
        def matrix(name):
            return np.array([[x[name][k] for k in labels] for x in items])
        a,b=matrix('base'),matrix('model')
        y=np.array([labels.index(x['truth']) for x in items])
        days=[x['day'] for x in items]
        score=bootstrap(days,a,b,y)
        selected=np.array([x['choice']['listed'] for x in items])
        bh=b.argmax(1)==y
        ah=a.argmax(1)==y
        recent=selected & np.array([str(datetime.fromisoformat(day).date()-timedelta(days=30))<=d<day for d in days])
        delta=int(bh[recent].sum())-int(ah[recent].sum())
        blocked=bool(recent.sum()>=30 and delta<0)
        review=bool(len(y)>=500 and score['weeks']>=12 and score['verified'] and
                    score['lo']>0 and not overdue and not blocked)
        live[m]=dict(n=len(items),active=int(ah.sum()),hits=int(bh.sum()),selected=int(selected.sum()),
            correct=int(bh[selected].sum()),selected_active=int(ah[selected].sum()),
            recent=int(recent.sum()),net=delta,blocked=blocked,review=review,**score)
    # A separate fixed-weight ablation. Only first, time-stamped prices are eligible.
    gains=[]
    for r in events['1X2']:
        if r['odds']:
            i=LABELS['1X2'].index(r['truth'])
            p=r['model'][r['truth']]
            gains.append(log(max(1e-12,.8*p+.2*r['odds']['rate'][i])/max(1e-12,p)))
    return live,dict(n=len(gains),gain=sum(gains)/len(gains) if gains else None)

def observe(row,ctx,now):
    k=fixture_key(row['fixture'])
    if now>=kickoff(k) or now<datetime.fromisoformat(row['captured']):
        return
    folder=ARCH/'observations'/digest(k)
    folder.mkdir(parents=True,exist_ok=True)
    r=dict(key=list(k),protocol=row['protocol'],context=ctx,observed=now.isoformat())
    store_once(folder/(digest(r)+'.json'),r)

def changes(row,now):
    k=fixture_key(row['fixture'])
    items=[]
    for p in (ARCH/'observations'/digest(k)).glob('*.json'):
        r=read(p)
        t=datetime.fromisoformat(r['observed'])
        if (p.stem!=checksum(r) or r['checksum']!=p.stem or tuple(r['key'])!=k
            or not datetime.fromisoformat(row['captured'])<=t<kickoff(k) or t>now):
            raise ValueError('Context snapshot mismatch')
        if r['protocol']==row['protocol']:
            items.append((t,r['context']))
    items.sort(key=lambda x:x[0])
    odds=[v['odds'] for t,v in items if v.get('odds')]
    shift=None
    if len(odds)>=2 and odds[-1]['source']==odds[0]['source'] and odds[-1]['observed']!=odds[0]['observed']:
        shift=[b-a for a,b in zip(odds[0]['rate'],odds[-1]['rate'])]
    return dict(first=odds[0] if odds else None,shift=shift,
                latest=items[-1][1] if items else row['context'],observations=len(items))

def execute(engine=run):
    now=datetime.now(TR)
    day=str(now.date())
    states={i:read(DOC/f'rc{i}-status.json') for i in range(10,14)}
    history,_,hashes=read_history(day)
    identity=digest(hashes)
    if any(s['day']!=day or s['promotion'] or s['active']!='Package3' or s['inputs']!=identity for s in states.values()):
        raise ValueError('Stale shadow input')
    parent=states[10]['protocol']
    snap=states[10]['snapshot']
    verify_snapshot(snap,day,identity,parent,set())
    matches=production(day)
    games=upcoming(day,now)
    groups=previous(matches,day,states)
    version=digest(['rc14.1',states[12]['protocol'],{p:sha(Path(p)) for p in FILES+('rc13_model.py','rc13_policy.py')}])
    ARCH.mkdir(exist_ok=True)
    old,events,counts=audit(matches,now,version,parent)
    live,odds=evaluate(events,day,counts.get('overdue',0))
    blocked={m for m,r in live.items() if r['blocked']}
    rows,q,indices,meta=engine(history,hashes,sorted(games))
    if any(sha(Path('data')/k)!=v for k,v in hashes.items()):
        raise ValueError('Inputs changed')
    fit=digest([version,snap,meta['routes'],meta['rules'],meta['draw']['cut']])
    get=load(datetime.now(TR))
    if {rows[i][:4] for i in indices}!=set(games) or len(indices)!=len(games):
        raise ValueError('Incomplete RC14 fixture coverage')
    for i in indices:
        k=rows[i][:4]
        match=matches[k]
        key=match['key']
        if k not in games or match['results'] or key!=fixture_key(games[k]['fixture']):
            raise ValueError('Unexpected prediction key')
        t=datetime.now(TR)
        if t>=kickoff(key):
            continue
        pred=old[key]['q'] if key in old else encode(q,i)
        f=match['fixture']
        ctx=get(f,pred,t)
        choices=pick(pred,meta['rules'],blocked)
        signal=bool(meta['draw']['enabled'] and pred['1X2']['X']>=meta['draw']['cut'])
        record=dict(fixture=f,protocol=version,fit_id=fit,inputs=identity,snapshot=snap,parent_protocol=parent,
            package3=match['p'],q=pred,choices=choices,draw=signal,context=ctx)
        capture(record,match,datetime.now(TR))
        path=ARCH/(digest(key)+'.json')
        if path.exists():
            saved=read(path)
            if saved['protocol']==version:
                observe(saved,ctx,datetime.now(TR))
    current=datetime.now(TR)
    if str(current.date())!=day:
        raise ValueError('Day changed')
    today,events,counts=audit(matches,current,version,parent)
    active=[r for k,r in sorted(today.items(),key=lambda x:x[0][4]) if kickoff(k)>current]
    missing=sum(matches[k]['key'] not in today for k in games if kickoff(matches[k]['key'])>current)
    live,odds=evaluate(events,day,counts.get('overdue',0)+missing)
    cards=[]; flat=[]
    for r in active:
        f=r['fixture']
        for m,v in r['choices'].items():
            flat.append(dict(time=f['time'],league=f['league_code'],home=f['home'],away=f['away'],market=m,**v))
        cards.append(dict(**r,updates=changes(r,current)))
    chosen=[v for v in flat if v['listed']]
    data=dict(day=day,generated=current.isoformat(),active='Package3',promotion=False,protocol=version,
        fit_id=fit,inputs=identity,snapshot=snap,counts=counts,missing=missing,previous=groups,
        legacy=states[13]['legacy'],gate=states[10]['gate'],meta=meta,live=live,price_test=odds,
        today=cards,picks=chosen,directions={m:dict(Counter(v['top'] for v in flat if v['market']==m)) for m in LABELS})
    page=render(data,NAMES)
    flat_csv=[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
                for k,v in row.items()} for row in flat]
    csvout('rc14-choices.csv',flat_csv,'time league home away market top prob reason listed')
    dump(DOC/'rc14-status.json',data)
    atomic(DOC/'rc14.html',page)
    print('RC14',len(active),'matches,',len(chosen),'picks,',missing,'missing. Package3 active.')
    if missing:
        print('::warning::RC14 missing archive',missing)
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
