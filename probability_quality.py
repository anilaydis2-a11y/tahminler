"""Read-only probability diagnostics from prospective validation exports."""
import csv, json, math, html
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

def metrics(rows):
    n=len(rows); bins=defaultdict(list)
    for p,y in rows:
        label=max(p,key=p.get); confidence=p[label]; bins[min(9,int(confidence*10))].append((confidence,int(label==y)))
    b=[dict(bin=k,n=len(v),pred=sum(x for x,_ in v)/len(v),obs=sum(y for _,y in v)/len(v)) for k,v in sorted(bins.items())]
    return dict(n=n,accuracy=sum(max(p,key=p.get)==y for p,y in rows)/n,brier=sum(sum((v-int(k==y))**2 for k,v in p.items())/(2 if len(p)==2 else 1) for p,y in rows)/n,loss=sum(-math.log(max(1e-15,p[y])) for p,y in rows)/n,ece=sum(x['n']*abs(x['pred']-x['obs']) for x in b)/n,bins=b)

def build():
    docs=Path('docs'); cfg=json.loads(Path('config.json').read_text()); names={x['code']:x['name'] if 'name' in x else x['code'] for x in cfg['leagues']}; today=datetime.now(timezone(timedelta(hours=3))).date(); groups=defaultdict(list); seen=set(); rejected=0
    with (docs/'validation-matches.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['market']=='AH -0.5': continue
            try:
                p=json.loads(r['probabilities']); y=r['actual']; cap=datetime.fromisoformat(r['captured_at']); kick=datetime.fromisoformat(r['kickoff']); day=datetime.fromisoformat(r['date']).date()
                if not cap<kick<=datetime.now(timezone.utc) or day>today or y not in p or len(p) not in (2,3,9) or not all(math.isfinite(v) and 0<=v<=1 for v in p.values()) or abs(sum(p.values())-1)>1e-6: raise ValueError()
                key=tuple(r[k] for k in ('date','league','home','away','market','cohort','model'))
                if key in seen: raise ValueError()
                seen.add(key)
            except (ValueError,TypeError,KeyError): rejected+=1; continue
            for period in (7,14,30,0):
                if period and day<today-timedelta(days=period-1): continue
                for league in ('ALL',r['league']): groups[period,league,r['market'],r['cohort'],r['model']].append((p,y))
    data=[dict(period=k[0],league=k[1],market=k[2],cohort=k[3],model=k[4],**metrics(v)) for k,v in sorted(groups.items())]
    fields=['period','league','market','cohort','model','n','accuracy','brier','loss','ece']
    with (docs/'probability-quality.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(data)
    payload=json.dumps(dict(rows=data,names=names),ensure_ascii=False).replace('<','\\u003c')
    page=Path('probability_quality_template.html').read_text(encoding='utf-8').replace('__DATA__',payload).replace('__REJECTED__',str(rejected)).replace('__DATE__',str(today));(docs/'probability-quality.html').write_text(page,encoding='utf-8');print('Probability quality groups:',len(data),'rejected:',rejected)
if __name__=='__main__': build()
