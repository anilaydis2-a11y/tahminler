"""V3.8.9-E: read-only visualization of the frozen prospective experiment."""
import csv, json, hashlib, math
from pathlib import Path
from datetime import datetime, timezone
D=Path('docs'); A=Path('prospective_archive')
def read(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def run():
    protocol=json.loads((A/'protocol.json').read_text()); digest=hashlib.sha256((A/'protocol.json').read_bytes()).hexdigest()
    for p,h in protocol['hashes'].items():
        if hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h:raise ValueError('Frozen file changed: '+p)
    archives={}
    for p in A.glob('*.json'):
        if p.name=='protocol.json':continue
        a=json.loads(p.read_text()); f=a['fixture']; k=tuple(f[x] for x in ('league_code','date','home','away'))
        if k in archives or a['protocol']!=digest or not datetime.fromisoformat(protocol['created'])<=datetime.fromisoformat(a['captured'])<datetime.fromisoformat(a['kickoff']):raise ValueError('Invalid archive '+p.name)
        archives[k]=a
    rows=read('prospective.csv'); seen=set()
    for r in rows:
        k=tuple(r[x] for x in ('league','date','home','away')); m=r['market']; a=archives[k]
        if (k,m) in seen:raise ValueError('Duplicate row')
        seen.add((k,m))
        for model in ('champion','challenger'):
            q=a[model].get(m); r[model]=q
            if q is not None and (not all(math.isfinite(x) and 0<=x<=1 for x in q.values()) or abs(sum(q.values())-1)>1e-7):raise ValueError('Invalid probability')
            if r['status']=='paired':
                y=r['actual']; z=max(q,key=q.get); r[model+'_correct']=int(z==y);r[model+'_ll']=-math.log(max(q[y],1e-15));r[model+'_brier']=sum((v-(x==y))**2 for x,v in q.items())/(2 if len(q)==2 else 1)
    if seen!={(k,m) for k,a in archives.items() for m in a['champion']}:raise ValueError('Archive/report mismatch')
    rules=protocol['original']; payload=dict(rows=rows,coverage=read('result-coverage.csv'),summary=read('prospective-summary.csv'),created=protocol['created'],generated=datetime.now(timezone.utc).isoformat(),rules={k:rules[k] for k in ('minimum_days','minimum_matches','minimum_weeks')})
    data=json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
    page=Path('performance_explorer_template.html').read_text(encoding='utf-8').replace('__PAYLOAD__',data)
    (D/'performance-explorer.html').write_text(page,encoding='utf-8');print('Performance explorer:',len(archives),'matches;',len(rows),'rows;',sum(r['status']=='paired' for r in rows),'paired')
if __name__=='__main__':run()
