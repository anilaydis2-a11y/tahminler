"""Evaluate immutable pre-match snapshots against exact league/team/date matches."""
import json, glob, os, html
from datetime import datetime, timedelta
from collections import defaultdict
import markets, evaluation

def run(cfg, data='data', archive='predictions'):
    results={}
    for lg in cfg['leagues']:
        code=lg['code']
        for m in markets.load_history(data,code):
            results.setdefault((code,m['home'],m['away']),[]).append(m)
    acc=defaultdict(lambda:[0,0,0.,0.,[[0,0.,0] for _ in range(10)]])
    counts=defaultdict(int); seen=set()
    for path in sorted(glob.glob(archive+'/*.json')):
        for key,item in json.load(open(path,encoding='utf-8')).items():
            if key in seen: continue
            seen.add(key)
            f=item['fixture']; kickoff=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR)
            captured=datetime.fromisoformat(item['captured_at'])
            if captured.tzinfo is None or captured>=kickoff:
                counts['invalid']+=1; continue
            date=kickoff.astimezone(markets.UK).date()
            matches=[m for m in results.get((f['league_code'],f['home'],f['away']),[]) if m['date']==date]
            if len(matches)!=1:
                counts['pending_or_unmatched']+=1; continue
            counts['matched']+=1
            for market,p,y in evaluation.events(item['prediction'],matches[0]):
                evaluation.add(acc,(item.get('model_version','unknown'),market),p,y)
    rows=[dict(version=k[0],market=k[1],n=a[0],accuracy=a[1]/a[0],log_loss=a[2]/a[0],brier=a[3]/a[0]) for k,a in sorted(acc.items())]
    return dict(counts=dict(counts),rows=rows)

if __name__=='__main__':
    result=run(json.load(open('config.json',encoding='utf-8')))
    os.makedirs('docs',exist_ok=True)
    with open('docs/live-audit.json','w',encoding='utf-8') as f: json.dump(result,f,indent=2)
    with open('docs/live-audit.html','w',encoding='utf-8') as f:
        f.write('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>body{font:16px system-ui;margin:24px}td,th{padding:8px;border-bottom:1px solid #ddd}</style><a href="index.html">Günlük rapor</a><h1>Gerçekleşen günlük tahminler</h1><p>Yalnızca maç öncesi kaydedilmiş tahminler. Eşleşmeyen maçlar başarı hesabına katılmaz.</p>')
        c=result['counts']; f.write(f'<p>Eşleşen: {c.get("matched",0)} · Bekleyen/eşleşmeyen: {c.get("pending_or_unmatched",0)} · Geçersiz: {c.get("invalid",0)}</p><table><tr><th>Model</th><th>Pazar</th><th>N</th><th>İsabet</th><th>Log loss</th><th>Brier</th></tr>')
        for r in result['rows']: f.write('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in [r['version'],r['market'],r['n'],f"{r['accuracy']:.1%}",f"{r['log_loss']:.4f}",f"{r['brier']:.4f}"])+'</tr>')
        f.write('</table>')
