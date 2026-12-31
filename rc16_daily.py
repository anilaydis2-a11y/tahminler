"""Daily RC16 shadow. Keep earlier protocols and all existing selections unchanged."""
from datetime import datetime
from pathlib import Path
from collections import Counter
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS
from rc5_daily import DOC,fixture_key,read,dump,sha,atomic,csvout,upcoming
from rc5_data import TR,read_history
from rc6_daily import kickoff,production,digest
from rc10_daily import verify_snapshot
from rc11_daily import integrity
from rc14_daily import checksum,store_once
from rc15_daily import FILES as BASE
from rc16_model import run,decide,concentration
from rc16_effects import observe,evaluate

ARCH=Path('rc16_shadow')
FILES=BASE+['rc16_daily.py','rc16_model.py','rc16_scores.py','rc16_effects.py']
def save(row,now):
    k=fixture_key(row['fixture'])
    if (not datetime.fromisoformat(row['parent_time'])<=now<kickoff(k)
        or k[0]!=str(now.astimezone(TR).date()) or row.get('example')):
        return False
    integrity(row['q'])
    return store_once(ARCH/(digest(k)+'.json'),dict(row,captured=now.isoformat()))

def parent_pair(k,match):
    path=digest(k)+'.json'
    a,b=[read(Path(f'rc{j}_shadow')/path) for j in (14,15)]
    if (any(checksum(r)!=r['checksum'] or fixture_key(r['fixture'])!=k for r in (a,b))
        or b['parent']!=a['checksum'] or b['parent_time']!=a['captured']
        or a['package3']!=match['p'] or not datetime.fromisoformat(match['cap'])<=
        datetime.fromisoformat(a['captured'])<=datetime.fromisoformat(b['captured'])<kickoff(k)):
        raise ValueError('Parent identity')
    return a,b

def blocks(history):
    out={}
    recent=sorted(history,key=lambda r:r['captured'])[-60:]
    for m,labels in LABELS.items():
        top=[labels.index(r['choices'][m]['top']) for r in recent]
        if len(top)>=30 and concentration(m,top)>=(.90 if m=='HTFT' else .95):
            out[m]=len(top)
    return out

def audit(matches,now,version):
    totals={m:Counter() for m in LABELS}
    effects=Counter()
    today={}
    cache=set()
    past=[]
    for path in sorted(ARCH.glob('*.json')):
        row=read(path)
        k=fixture_key(row['fixture'])
        match=matches[k[:4]]
        a,b=parent_pair(k,match)
        t=datetime.fromisoformat(row['captured'])
        if (path.stem!=digest(k) or k!=match['key'] or checksum(row)!=row['checksum'] or
            b['checksum']!=row['parent'] or b['captured']!=row['parent_time'] or
            not datetime.fromisoformat(b['captured'])<=t<kickoff(k) or t>now
            or k[0]!=str(t.astimezone(TR).date())):
            raise ValueError('RC16 archive mismatch')
        integrity(row['q'])
        verify_snapshot(row['snapshot'],k[0],row['inputs'],row['snapshot_protocol'],cache)
        if row['version']!=version:
            continue
        if k[0]==str(now.date()):
            today[k]=row
        else:
            past.append(row)
        for m,y in match['results'].items():
            if now<kickoff(k):
                raise ValueError('Premature result')
            v=totals[m]
            v['n']+=1
            c=row['choices'][m]
            v['picked']+=int(c['pick'] is not None)
            for tag,model in [('Package3',match['p']),('RC14',a['q']),('RC15',b['q']),('RC16',row['q']),('Skor',row['raw'])]:
                if m not in model:
                    continue
                hit=int(max(model[m],key=model[m].get)==y)
                v[tag]+=hit
                if c['pick']:
                    v['same_'+tag]+=hit
            for title in c['alerts']:
                v['alert_'+title]+=1
                v['hit_'+title]+=int(title==y)
            if m=='1X2':
                evaluate(effects,row['effect'],y)
    return today,totals,effects,blocks(past)

def execute(engine=run,provider=observe):
    from rc16_page import render
    now=datetime.now(TR)
    day=str(now.date())
    prev=read(DOC/'rc15-status.json')
    src=read(DOC/'rc10-status.json')
    if any(s['day']!=day or s['promotion'] or s['active']!='Package3' for s in (src,prev)):
        raise ValueError('Stale or incompatible report')
    history,_,files=read_history(day)
    inp=digest(files)
    if inp!=src['inputs']:
        raise ValueError('Different inputs')
    version=digest([prev['version'],{k:sha(Path(k)) for k in FILES}])
    parents={fixture_key(r['fixture']):r for r in prev['today']}
    matches=production(day)
    keys=[matches[k]['key'] for k in sorted(upcoming(day,now))]
    if any(k not in parents or matches[k[:4]]['results'] for k in keys):
        raise ValueError('Missing pre-game fixture')
    ARCH.mkdir(exist_ok=True)
    today,_,_,blocked=audit(matches,now,version)
    verify_snapshot(src['snapshot'],day,inp,src['protocol'],set())
    models,meta=engine(history,files,[k[:4] for k in keys])
    if set(models)!={k[:4] for k in keys} or any(sha(Path('data')/k)!=v for k,v in files.items()):
        raise ValueError('Input or output mismatch')
    fresh=[parents[k] for k in keys if k not in today]
    trials,status=provider(fresh,models,meta['rho']['full'],datetime.now(TR))
    for k in keys:
        if k in today:
            continue
        a,b=parent_pair(k,matches[k[:4]])
        if b['checksum']!=parents[k]['checksum'] or b['version']!=prev['version']:
            raise ValueError('Different RC15 forecast')
        item=models[k[:4]]
        choices=decide(item['q'],meta['markets'])
        for m in blocked:
            choices[m].update(pick=None,reason='Son maçlarda yön yoğunluğu')
        row=dict(**item,fixture=b['fixture'],choices=choices,version=version,parent=b['checksum'],
            parent_time=b['captured'],inputs=inp,snapshot=src['snapshot'],snapshot_protocol=src['protocol'],
            effect=trials.get(k),source=status)
        save(row,datetime.now(TR))
    end=datetime.now(TR)
    if str(end.date())!=day:
        raise ValueError('Day changed')
    today,totals,effects,blocked=audit(matches,end,version)
    cards=[today[k] for k in sorted(keys,key=lambda x:x[4]) if end<kickoff(k)]
    rows=[]
    for r in cards:
        f=r['fixture']
        for m,c in r['choices'].items():
            rows.append(dict(date=day,time=f['time'],league=f['league_code'],home=f['home'],away=f['away'],
                market=m,top=c['top'],prob=c['prob'],pick=c['pick'] or 'PAS',
                signals=' '.join(c['alerts']),reason=c['reason']))
    d=dict(day=day,generated=end.isoformat(),active='Package3',promotion=False,version=version,
        today=cards,meta=meta,live=totals,effects=effects,blocked=blocked,
        picked=sum(r['pick']!='PAS' for r in rows),coverage=sum(r['effect'] is not None for r in cards))
    page=render(d)
    csvout('rc16-choices.csv',[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        for k,v in r.items()} for r in rows],'date time league home away market top prob pick signals reason')
    dump(DOC/'rc16-status.json',d)
    atomic(DOC/'rc16.html',page)
    print('RC16',len(cards),'matches,',d['picked'],'choices, FPL',d['coverage'],'Package3 active')
    return d

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
