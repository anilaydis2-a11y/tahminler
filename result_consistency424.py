"""Read-only comparison of active production report and result cache."""
import json,csv
from collections import Counter
from pathlib import Path
from result423 import pending
from result_coverage import history,key

def run(root=Path('.')):
    report=json.loads((root/'docs/live-audit.json').read_text())['details']
    idx=history(root/'data'); cache={}
    for p in (root/'results').glob('*.json'):
        for r in json.loads(p.read_text())['rows']:
            f=r['fixture']; k=tuple(f[x] for x in ('date','time','home','away'))
            cache.setdefault(k,[]).append(r)
    counts=Counter((r['date'],r['status']) for r in report); issues=[]
    for k,rows in sorted(cache.items()):
        for r in rows:
            n=pending(r)
            if not n:continue
            local=idx.get(key(r['fixture']),[])
            issues.append(dict(date=k[0],time=k[1],home=k[2],away=k[3],league=r['fixture']['league_code'],cache_status=r['status'],cache_pending=n,local_candidates=len(local),local_complete=len(local)==1 and all(local[0].get(x) is not None for x in ('score','half','corners'))))
    d=root/'docs'; fields=['date','time','home','away','league','cache_status','cache_pending','local_candidates','local_complete']
    with (d/'result-consistency424.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(issues)
    out={'active_report':[dict(date=k[0],status=k[1],count=v) for k,v in sorted(counts.items())],'cache_incomplete_rows':len(issues),'note':'Cache and report have different coverage; local CSV may settle report independently. No result modified.'}
    (d/'result-consistency424.json').write_text(json.dumps(out,ensure_ascii=False,indent=2));print(out)
if __name__=='__main__':run()
