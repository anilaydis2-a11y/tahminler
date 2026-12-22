"""Conservative local result enrichment; no forecast or training writes."""
import csv,json,html
from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict,Counter
from alternate_results import canonical,pair,TR
import result_lookup

def read_pair(r,a,b):
    v=[str(r.get(k,'')).strip() for k in (a,b)]
    return [int(x) for x in v] if all(x.isascii() and x.isdigit() for x in v) else None

def key(f):
    return (f['league_code'],f['date'],canonical(f['league_code'],f['home']),canonical(f['league_code'],f['away']))

def history(root):
    idx=defaultdict(list)
    for p in sorted(root.glob('*_*.csv')):
        code=p.stem.split('_')[0]
        with p.open(encoding='utf-8-sig',errors='replace',newline='') as stream:
            for r in csv.DictReader(stream):
                try:
                    day=datetime.strptime(r['Date'],'%d/%m/%Y').date().isoformat()
                    if r.get('Div')!=code: continue
                    f=dict(league_code=code,date=day,home=r['HomeTeam'],away=r['AwayTeam'])
                    ft=read_pair(r,'FTHG','FTAG'); ht=read_pair(r,'HTHG','HTAG')
                    if not ft: continue
                    if ht and any(a>b for a,b in zip(ht,ft)): ht=None
                    idx[key(f)].append(dict(score=ft,half=ht,corners=read_pair(r,'HC','AC'),file=p.name,home=f['home'],away=f['away']))
                except (KeyError,ValueError,TypeError): continue
    return idx

def merge(row,candidates):
    if row.get('status')=='postponed':return 'postponed',[]
    if len(candidates)!=1: return 'ambiguous_csv' if candidates else 'no_csv_match',[]
    c=candidates[0]; changed=[]
    if row.get('status')=='finished' and row.get('score')!=c['score']: return 'score_conflict',[]
    if row.get('status') in ('ambiguous','not_finished'): return 'provider_status_conflict',[]
    if any(pair(row.get(k)) and pair(c[k]) and row[k]!=c[k] for k in ('score','half','corners')): return 'field_conflict',[]
    for k in ('score','half','corners'):
        if not pair(row.get(k)) and pair(c[k]):
            row[k]=c[k];row[k+'_source']='Football-data.co.uk';changed.append(k)
    if changed:
        row['status']='finished';row.setdefault('source','Football-data.co.uk');row['coverage_csv_file']=c['file']
    return 'unique_csv_match',changed

def atomic(p,obj):
    t=p.with_suffix('.coverage.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');t.replace(p)

def main(root=Path('.'),now=None):
    now=now or datetime.now(TR); idx=history(root/'data'); out=[]; fixtures=defaultdict(dict)
    for p in (root/'prospective_archive').glob('*.json'):
        if p.stem=='protocol':continue
        f=json.loads(p.read_text())['fixture']; k='|'.join(f[x] for x in ('league_code','date','home','away'));fixtures[f['date']][k]=f
    for day,fs in sorted(fixtures.items()):
        p=root/'results'/(day+'.json'); payload=json.loads(p.read_text()) if p.exists() else {'date':day,'rows':[]}; rows=payload['rows']; dirty=False
        for k,f in fs.items():
            matches=[r for r in rows if r['fixture']==f or all(r['fixture'].get(x)==f.get(x) for x in ('league_code','date','time','home','away'))]
            if len(matches)>1 or (not matches and any(r['key']==k for r in rows)): out.append(dict(key=k,date=day,league=f['league_code'],state='duplicate_cache',csv_status='not_checked',added='',score=False,half=False,corners=False,score_source='',half_source='',corners_source='',api_error=payload.get('alternate_error','')));continue
            row=matches[0] if matches else dict(key=k,fixture=f,status='unmatched',score=None,half=None,corners=None)
            kick=datetime.fromisoformat(day+'T'+f['time']).replace(tzinfo=TR)
            before=now<kick+timedelta(hours=3)
            status,added=('not_due',[]) if before else merge(row,idx.get(key(f),[]))
            if added:
                if not matches:rows.append(row)
                dirty=True
            valid=row.get('status')=='finished' and pair(row.get('score'))
            half=valid and pair(row.get('half')) and all(a<=b for a,b in zip(row['half'],row['score']))
            corners=valid and pair(row.get('corners'))
            state='postponed' if row.get('status')=='postponed' else 'complete' if half and corners else 'partial' if valid else 'not_due' if before else 'awaiting_result'
            out.append(dict(key=k,date=day,league=f['league_code'],state=state,csv_status=status,added='|'.join(added),score=valid,half=half,corners=corners,score_source=row.get('score_source',row.get('source','')) if valid else '',half_source=row.get('half_source',row.get('source','')) if half else '',corners_source=row.get('corners_source',row.get('source','')) if corners else '',api_error=payload.get('alternate_error','')))
        if dirty:atomic(p,payload)
    d=root/'docs';d.mkdir(exist_ok=True); fields=['key','date','league','state','csv_status','added','score','half','corners','score_source','half_source','corners_source','api_error']
    with (d/'result-coverage.csv').open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(out)
    counts=Counter(r['state'] for r in out); esc=lambda x:html.escape(str(x)); page='<meta charset="utf-8"><title>Sonuç kapsamı</title><a href="reports.html">Raporlar</a><h1>V3.8.9-D — Sonuç kapsamı</h1><p>Yerel Football-data CSV, tekil lig/tarih/takım eşleşmesi. Başlama + 3 saat bekleme eşiği; kesin bitiş kanıtı değildir. Çelişkiler değiştirilmez.</p><a href="result-coverage.csv">CSV</a><p>'+esc(dict(counts))+'</p><table border="1"><tr>'+''.join('<th>'+x+'</th>' for x in fields)+'</tr>'+''.join('<tr>'+''.join('<td>'+esc(r[x])+'</td>' for x in fields)+'</tr>' for r in out)+'</table>'
    (d/'result-coverage.html').write_text(page,encoding='utf-8');print('Result coverage:',len(out),dict(counts),'fields added',sum(len(r['added'].split('|')) for r in out if r['added']))
if __name__=='__main__':main()
