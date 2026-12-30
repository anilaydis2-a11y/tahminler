"""Daily independent RC15 report. The first pre-match record is immutable."""
from datetime import datetime
from pathlib import Path
from collections import Counter
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS
from rc5_daily import DOC,fixture_key,read,dump,sha,atomic,csvout,upcoming
from rc5_data import TR,read_history
from rc6_daily import kickoff,production,digest
from rc10_daily import verify_snapshot
from rc11_daily import integrity
from rc14_daily import checksum,store_once
from rc15_model import run,decide
from rc15_sources import collect

ARCH=Path('rc15_shadow')
FILES=['rc15_daily.py','rc15_model.py','rc12_model.py','rc13_model.py','rc14_model.py','rc5_data.py','rc6_engine.py','rc5_engine.py','rc11_model.py']
def policy(q,rules,old):
    choices=decide(q,rules)
    for m,c in choices.items():
        if not rules[m]['enabled']:
            c['why']=' · '.join(rules[m]['reasons'])
        elif c['selection'] is None:
            c['why']='Sinyal eşiği karşılanmadı'
        elif max(old[m],key=old[m].get)!=c['top']:
            c.update(why='RC14 ile yön farklı',selection=None)
        else:
            c['why']='İki model aynı yönde'
    return choices

def save(row,now):
    k=fixture_key(row['fixture'])
    if not (datetime.fromisoformat(row['parent_time'])<=now<kickoff(k)) or k[0]!=str(now.astimezone(TR).date()):
        return False
    integrity(row['q'])
    return store_once(ARCH/(digest(k)+'.json'),dict(row,captured=now.isoformat()))

def audit(matches,now,version):
    totals={m:Counter() for m in LABELS}
    cache=set()
    today={}
    for path in ARCH.glob('*.json'):
        r=read(path)
        k=fixture_key(r['fixture'])
        match=matches[k[:4]]
        t=datetime.fromisoformat(r['captured'])
        parent=read(Path('rc14_shadow')/path.name)
        if (digest(k)!=path.stem or checksum(r)!=r['checksum'] or match['key']!=k or
            not datetime.fromisoformat(match['cap'])<=datetime.fromisoformat(r['parent_time'])<=t<kickoff(k)
            or t>now or str(t.astimezone(TR).date())!=k[0] or
            fixture_key(parent['fixture'])!=k or parent['captured']!=r['parent_time'] or
            parent['checksum']!=checksum(parent) or r['parent']!=parent['checksum'] or parent['package3']!=match['p']):
            raise ValueError('RC15 archive identity')
        verify_snapshot(r['snapshot'],k[0],r['inputs'],r['snapshot_protocol'],cache)
        integrity(r['q'])
        if r['version']!=version:
            continue
        if k[0]==str(now.date()):
            today[k]=r
        for m,y in match['results'].items():
            if now<kickoff(k):
                raise ValueError('Premature score')
            x=totals[m]
            c=r['choices'][m]
            x['n']+=1
            x['hits']+=int(c['top']==y)
            x['rc14']+=int(max(parent['q'][m],key=parent['q'][m].get)==y)
            x['active']+=int(max(match['p'][m],key=match['p'][m].get)==y)
            x['selected']+=int(c['selection'] is not None)
            x['correct']+=int(c['selection']==y)
            for v in c['signals']:
                x['alert_'+v]+=1
                x['hit_'+v]+=int(v==y)
    return today,totals

def execute(engine=run,provider=collect):
    from rc15_page import render
    now=datetime.now(TR)
    day=str(now.date())
    prev=read(DOC/'rc14-status.json')
    source=read(DOC/'rc10-status.json')
    history,_,files=read_history(day)
    inp=digest(files)
    if any(s['day']!=day or s['inputs']!=inp or s['promotion'] or s['active']!='Package3' for s in (prev,source)):
        raise ValueError('Stale reports')
    if prev['missing'] or prev['snapshot']!=source['snapshot']:
        raise ValueError('Incomplete parent')
    verify_snapshot(source['snapshot'],day,inp,source['protocol'],set())
    version=digest([prev['protocol'],{f:sha(Path(f)) for f in FILES}])
    matches=production(day)
    pending=upcoming(day,now)
    parents={fixture_key(r['fixture']):r for r in prev['today']}
    keys=[matches[k]['key'] for k in sorted(pending)]
    if any(k not in parents or matches[k[:4]]['results'] for k in keys):
        raise ValueError('RC14 fixture mismatch')
    qs,rules,periods=engine(history,files,sorted(pending))
    if set(qs)!=set(pending) or any(sha(Path('data')/k)!=v for k,v in files.items()):
        raise ValueError('Input mismatch')
    ARCH.mkdir(exist_ok=True)
    for k in keys:
        f=parents[k]['fixture']
        parent=read(Path('rc14_shadow')/(digest(k)+'.json'))
        if (parent['checksum']!=checksum(parent) or parent['checksum']!=parents[k]['checksum']
            or parent['q']!=parents[k]['q'] or parent['protocol']!=prev['protocol']
            or parent['package3']!=matches[k[:4]]['p'] or fixture_key(parent['fixture'])!=k):
            raise ValueError('Unverified RC14 forecast')
        q=qs[k[:4]]
        save(dict(fixture=f,version=version,inputs=inp,snapshot=source['snapshot'],
             snapshot_protocol=source['protocol'],parent_time=parent['captured'],parent=parent['checksum'],
             q=q,choices=policy(q,rules,parent['q'])),datetime.now(TR))
    context,status=provider([parents[k]['fixture'] for k in keys],datetime.now(TR))
    end=datetime.now(TR)
    if str(end.date())!=day:
        raise ValueError('Day changed')
    today,totals=audit(matches,end,version)
    cards=[]
    flat=[]
    for k in sorted(keys,key=lambda x:x[4]):
        if end>=kickoff(k):
            continue
        r=today[k]
        obs=context[k]
        aux=parents[k]['updates']['latest']
        obs=dict(obs,manual={key:aux.get(key) for key in ['xg','lineups','probable','absences']})
        cards.append(dict(**r,context=obs))
        for m,c in r['choices'].items():
            flat.append(dict(date=k[0],time=k[4],league=k[1],home=k[2],away=k[3],market=m,
                top=c['top'],p=r['q'][m][c['top']],selection=c['selection'] or 'PAS',
                signals=' '.join(c['signals']),reason=c['why']))
    data=dict(day=day,generated=end.isoformat(),active='Package3',promotion=False,version=version,
              rules=rules,periods=periods,baseline=prev['meta']['scores'],live=totals,
              fpl=status,today=cards,previous=prev['previous'],selected=sum(x['selection']!='PAS' for x in flat))
    report=render(data)
    csvout('rc15-choices.csv',[{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
        for k,v in x.items()} for x in flat],'date time league home away market top p selection signals reason')
    dump(DOC/'rc15-status.json',data)
    atomic(DOC/'rc15.html',report)
    print('RC15',len(cards),'matches, FPL',status,'Package3 active')
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
