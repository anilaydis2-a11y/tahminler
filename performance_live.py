"""Read-only performance dashboard from the published audit snapshot."""
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter

def build():
    docs=Path('docs')
    rows=json.loads((docs/'live-audit.json').read_text(encoding='utf-8'))['details']
    fields=('date','league','market','version','status')
    counts=Counter(tuple(r[k] for k in fields) for r in rows)
    data=[dict(zip(fields,k),n=v) for k,v in sorted(counts.items())]
    payload=json.dumps(data,ensure_ascii=False).replace('<','\\u003c')
    page=Path('performance_live_template.html').read_text(encoding='utf-8')
    page=page.replace('__DATA__',payload).replace('__TODAY__',datetime.now(timezone(timedelta(hours=3))).date().isoformat())
    (docs/'performance-live.html').write_text(page,encoding='utf-8')
    print('Performance rows:',len(rows), 'groups:',len(data))
if __name__=='__main__': build()
