"""Daily parallel replay. Production stays on Package3."""
from datetime import datetime
from pathlib import Path
import json
import numpy as np
from threadpoolctl import threadpool_limits
from rc4_daily import LABELS
from rc5_daily import read,sha,DOC,dump,atomic,csvout,encode,upcoming,fixture_key
from rc5_data import TR,read_history
from rc6_daily import production,digest,kickoff
import rc12_daily as parent
import rc12_sources as sources
import player_absence
from rc12_metrics import signal
from rc13_model import prepare
from rc13_policy import policy,decide,explain,monitor,recent
from rc13_audit import evaluate,legacy

ARCH=Path('rc13_shadow')
FILES=('rc13_daily.py','rc13_model.py','rc13_policy.py','rc13_audit.py')
ten=parent.prev.ten

LEGACY_PROTOCOLS=(
    "59f1f59dd7f1d3f80eba7aa4afb2f9691160f58cbc29e7991b5ab49f10388feb",
    "5cfb39ae80d3d60dcf02a427eece89508e05ea4314910fa45f8270d83e75297f",
)

def policy_id(parent_id,files,rules,method):
    # Identity describes the algorithm. Each fit has its own fingerprint and input snapshot.
    routing={m:(v['model'],bool(v['enabled'])) for m,v in rules.items()}
    return digest(['RC13-policy-v2',parent_id,files,routing,method])

def capture(row,now):
    key=fixture_key(row['fixture'])
    path=ARCH/(digest(key)+'.json')
    if (path.exists() or row.get('example') or not datetime.fromisoformat(row['parent_time'])<=now<kickoff(key)
        or key[0]!=str(now.astimezone(TR).date())):
        return False
    parent.prev.integrity(row['q'])
    payload=dict(row,captured=now.isoformat())
    ten.once(path,json.dumps(dict(payload,checksum=digest(payload)),ensure_ascii=False,allow_nan=False).encode())
    return True

def archive(matches,day,states,protocol):
    events,today=[],[]
    counts=dict(fixtures=0,other=0,pending=0)
    cache=set()
    for path in sorted(ARCH.glob('*.json')):
        r=read(path)
        if ten.v8.digest_without_checksum(r)!=r['checksum']:
            raise ValueError('RC13 checksum mismatch')
        if r['protocol']!=protocol:
            counts['other']+=1
            continue
        key=fixture_key(r['fixture'])
        match=matches.get(key[:4])
        objs={n:ten.checked(Path(f'rc{n}_shadow')/path.name,states[n]['protocol'],key) for n in (10,11,12)}
        p=objs[12]
        cap=datetime.fromisoformat(r['captured'])
        if (r.get('example') or not match or key!=match['key'] or path.stem!=digest(key) or
            r['parent_sha']!=sha(parent.ARCH/path.name) or r['parent_time']!=p['captured'] or
            r['inputs']!=p['inputs'] or r['snapshot']!=p['snapshot'] or
            not datetime.fromisoformat(p['captured'])<=cap<kickoff(key) or key[0]!=str(cap.astimezone(TR).date())):
            raise ValueError('RC13 archive identity mismatch')
        ten.verify_snapshot(r['snapshot'],key[0],r['inputs'],states[10]['protocol'],cache)
        parent.prev.integrity(r['q'])
        objs[13]=r
        counts['fixtures']+=1
        counts['pending']+=len(LABELS)-len(match['results'])
        if key[0]==day:
            today.append(r)
        for m,y in match['results'].items():
            preds={'RC'+str(n):max(LABELS[m],key=obj['q'][m].get) for n,obj in objs.items()}
            selection=r['choices'][m]
            events.append(dict(day=key[0],market=m,actual=y,models=preds,listed=selection['listed'],
                pick=selection['pick'],trial=r['trial'][m],draw=r['draw']))
    return events,sorted(today,key=lambda r:r['fixture']['time']),counts

def health(f,now):
    key=fixture_key(f)
    try:
        data=player_absence.load(f,now,kickoff(key))
    except (ValueError,TypeError,AttributeError):
        data=[]
    lineups=sources.load_optional(Path('rc12_lineups.json'))
    return dict(lineups=sources.lineups(f,now,lineups),
        **{k:sum(v['kind']==k for v in data) for k in player_absence.KINDS},adjusted=False)

def lists(today,now):
    picks,candidates,allrows=[],[],[]
    for row in today:
        f=row['fixture']
        if kickoff(fixture_key(f))<=now:
            continue
        info=dict(time=f['time'],league=f['league_code'],home=f['home'],away=f['away'])
        for m,v in row['choices'].items():
            item=dict(info,market=m,**v)
            allrows.append(item)
            if v['listed']:
                picks.append(item)
        if row['draw']:
            candidates.append(dict(info,prob=row['draw_p'],method=row['method']))
    return (sorted(picks,key=lambda x:-x['rank']),sorted(candidates,key=lambda x:-x['prob']),allrows)

def export(d):
    from rc13_page import render
    page=render(d)
    index=(DOC/'index.html').read_text(encoding='utf8')
    if 'href="rc13.html"' not in index:
        mark='<a href="rc12.html">'
        if mark not in index:
            raise ValueError('Missing RC12 link')
        index=index.replace(mark,'<a href="rc13.html">RC13 maç analizi</a> · '+mark,1)
    for k in ('scores','classes','audit'):
        rows=d['test'][k]
        csvout('rc13-'+k+'.csv',rows,' '.join(rows[0]))
    for k,cols in dict(checks='market model cut ok fit confirm net10 net12 edge loss_a loss_b',
            ranked='time league home away market model top prob pick listed rank reason',
            choices='time league home away market model top prob pick listed rank reason',
            candidates='time league home away prob method',recent='days market mode model n hits accuracy').items():
        csvout('rc13-'+k+'.csv',d[k],cols)
    dump(DOC/'rc13-status.json',d)
    atomic(DOC/'rc13.html',page)
    atomic(DOC/'index.html',index)

def execute():
    now=datetime.now(TR)
    day=str(now.date())
    states={i:read(DOC/f'rc{i}-status.json') for i in range(8,13)}
    if (any(r['day']!=day or r['promotion'] or r['active']!='Package3' for r in states.values()) or
        any(read(DOC/k)['date']!=day for k in ('fixture-publication.json','production4-status.json'))):
        raise ValueError('Stale upstream data')
    history,_,hashes=read_history(day)
    if any(r['inputs']!=digest(hashes) for r in states.values()):
        raise ValueError('Input mismatch')
    ten.verify_snapshot(states[10]['snapshot'],day,digest(hashes),states[10]['protocol'],set())
    matches=production(day)
    pending=upcoming(day,now)
    parent.prev.nine.assert_unsettled(matches,pending)
    parent.prev.archive(matches,day,states[11]['protocol'],states,states[11]['rules'])
    old=states[12]
    _,verified,_=parent.archive(matches,day,states,old['protocol'])
    if verified!=old['today']:
        raise ValueError('Parent archive mismatch')
    parents={fixture_key(r['fixture'])[:4]:r for r in verified if fixture_key(r['fixture'])[:4] in pending}
    rows,days,lg,y,w,models,xd,offsets,xd12=prepare(history,hashes,list(parents))
    learn,a,b,test,future=w
    q,rules,checks,masks=policy(models,y,w)
    trial=signal(xd,y['1X2']==1,learn,a,b,test)
    method='RC13' if trial['enabled'] else 'RC12'
    draw=trial if trial['enabled'] else signal(xd12,y['1X2']==1,learn,a,b,test)
    rates=xd if trial['enabled'] else xd12
    protocol=policy_id(old['protocol'],{f:sha(Path(f)) for f in FILES},rules,method)
    fit_id=digest([protocol,old['snapshot'],rules,method,draw['cut'],offsets])
    ARCH.mkdir(exist_ok=True)
    before,_,_=archive(matches,day,states,protocol)
    watch=monitor(before,day)
    blocked={m for m,v in watch.items() if v['blocked']}
    raw,best,_=decide(q,rules,masks)
    result=evaluate(models,q,y,days,test,raw,best)
    live=decide(q,rules,masks,blocked)
    if any(sha(Path('data')/k)!=v for k,v in hashes.items()):
        raise ValueError('Input changed')
    added=0
    for i in np.flatnonzero(future):
        k=rows[i][:4]
        p=parents[k]
        f=p['fixture']
        key=fixture_key(f)
        path=parent.ARCH/(digest(key)+'.json')
        if p!=read(path) or key!=matches[k]['key'] or p['snapshot']!=old['snapshot'] or p['inputs']!=old['inputs']:
            raise ValueError('RC12 archive changed or stale')
        seen=datetime.now(TR)
        if seen>=kickoff(key):
            continue
        choices=explain(i,q,rules,masks,blocked,*live)
        trial_picks={m:labels[int(raw[m][i])] if raw[m][i]>=0 else 'PAS' for m,labels in LABELS.items()}
        row=dict(fixture=f,protocol=protocol,fit_id=fit_id,parent_sha=sha(path),parent_time=p['captured'],inputs=p['inputs'],
            snapshot=p['snapshot'],q=encode(q,i),trial=trial_picks,choices=choices,health=health(f,seen),
            draw=bool(draw['enabled'] and rates[i]>=draw['cut']),draw_p=float(rates[i]),method=method)
        added+=int(capture(row,datetime.now(TR)))
    events,today,counts=archive(matches,day,states,protocol)
    groups={}
    for prior in LEGACY_PROTOCOLS:
        prior_events,prior_today,prior_counts=archive(matches,day,states,prior)
        groups[prior]=dict(fixtures=prior_counts['fixtures'],settled=len(prior_events),
                           pending=prior_counts['pending'],today=len(prior_today))
        today.extend(prior_today)
    today.sort(key=lambda r:fixture_key(r['fixture'])[4])
    visible={fixture_key(r['fixture'])[:4] for r in today}
    if len(visible)!=len(today):
        raise ValueError("Duplicate RC13 daily fixture")
    current=datetime.now(TR)
    if str(current.date())!=day:
        raise ValueError('Day changed')
    ranked,candidates,allrows=lists(today,current)
    data=dict(day=day,generated=current.isoformat(),fit_id=fit_id,prior_groups=groups,protocol=protocol,active='Package3',promotion=False,
        inputs=old['inputs'],snapshot=old['snapshot'],counts=counts,settled=len(events),monitor=watch,
        missing=len(set(pending)-visible),
        today=today,ranked=ranked,candidates=candidates,choices=allrows,recent=recent(events,day),
        test=result,draw=draw,method=method,draw_trial=trial,offsets=offsets,rules=rules,checks=checks,
        blocks=old['blocks'],legacy=legacy(),draw_live=[e for e in events if e['market']=='1X2' and e['draw']])
    export(data)
    if data['missing']:
        print('::warning::RC13 missing archive',data['missing'])
    print('RC13 added',added,counts,'settled',len(events),'ranked',len(ranked),'promotion=False')
    return data

if __name__=='__main__':
    with threadpool_limits(limits=1):
        execute()
