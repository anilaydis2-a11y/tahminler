"""Read-only fixture audit; no changes to predictions or frozen models."""
import csv,json,html,sys
from pathlib import Path
from datetime import datetime,date
from collections import Counter,defaultdict
import fixture_engine as fe
import markets,rc1

def audit(day, raw, published, now, notes=()):
    rows=[]; roster=[]; groups=defaultdict(list)
    for code in sorted(rc1.CODES):
        history=[m for m in markets.load_history('data',code) if m['date']<day and m['season']=='2627']
        names={m[s] for m in history for s in ('home','away')}; idx=defaultdict(set)
        for n in names: idx[fe.norm(n)].add(n)
        def resolve(n):
            found=idx[fe.norm(fe.ALIASES.get(code,{}).get(n,n))];return next(iter(found)) if len(found)==1 else ''
        for n in sorted(names): roster.append(dict(league=code,team=n,kind='history',resolved=resolve(n)))
        for n in sorted(fe.ALIASES.get(code,{})): roster.append(dict(league=code,team=n,kind='alias',resolved=resolve(n)))
        for m in raw:
            if m.get('league')!=code:continue
            try: dt=datetime.fromisoformat(m['time'].replace('Z','+00:00')).astimezone(markets.TR)
            except (ValueError,TypeError,KeyError):
                rows.append(dict(league=code,home=m.get('home',''),away=m.get('away',''),source='PitchAPI',status='invalid_time'));continue
            if dt.date()!=day:continue
            h,a=resolve(m['home']),resolve(m['away']); reason=m['reason']
            status='unmatched_team' if not h or not a or h==a else 'candidate' if reason=='candidate_before_team_matching' else reason
            r=dict(league=code,home=m['home'],away=m['away'],canonical_home=h,canonical_away=a,time=dt.strftime('%H:%M'),source='PitchAPI',status=status)
            rows.append(r)
            if h and a and h!=a:groups[(code,h,a)].append(r)
        for f in markets.load_fixtures('data/fixtures.csv',code,1,day):
            if f['date']!=day.isoformat():continue
            h,a=resolve(f['home']),resolve(f['away']);r=dict(league=code,home=f['home'],away=f['away'],canonical_home=h,canonical_away=a,time=f['time'],source='Football-data',status='candidate' if h and a and h!=a else 'unmatched_team');rows.append(r)
            if h and a and h!=a:groups[(code,h,a)].append(r)
    counts=Counter(); details=[]
    for key,rs in sorted(groups.items()):
        api=[r for r in rs if r['source']=='PitchAPI']; active=api or rs
        times={r['time'] for r in active}; sources={r['source'] for r in rs}
        status='time_conflict' if len(times)>1 else 'provider_status_excluded' if any(r['status']=='provider_not_started_false' for r in api) else 'published' if key in published else 'started' if any(r['status']=='started' for r in active) or (day==now.date() and max(times)<=now.strftime('%H:%M')) else 'not_published'
        counts[status]+=1;details.append(dict(league=key[0],home=key[1],away=key[2],time='|'.join(sorted(times)),sources=' + '.join(sorted(sources)),status=status,duplicate_records=len(rs)-len(sources),cross_source_time_conflict=len({r['time'] for r in rs})>1))
    unresolved=sum(r['status']=='unmatched_team' and (day!=now.date() or r.get('time','')>now.strftime('%H:%M')) for r in rows)
    return rows,roster,details,dict(counts),unresolved

def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)

def run(day=None):
    now=datetime.now(markets.TR);day=day or now.date();docs=Path('docs'); raw=list(csv.DictReader((docs/'rc2-fixtures.csv').open(encoding='utf-8-sig')))
    # Current page publication is captured by wrapper, not inferred from historical archive.
    snap=json.loads((docs/'fixture-publication.json').read_text());assert snap['date']==day.isoformat(),'publication date mismatch'
    published={tuple(x) for x in snap['matches']};rows,roster,details,counts,unresolved=audit(day,raw,published,now)
    eligible=counts.get('published',0)+counts.get('not_published',0); missing=counts.get('not_published',0)
    status=dict(date=day.isoformat(),generated=now.isoformat(),counts=counts,unresolved_future_source_records=unresolved,matched_candidate_coverage=counts.get('published',0)/eligible if eligible else None,warning=bool(missing or unresolved or counts.get('time_conflict') or not raw or snap.get('source_errors')),source_errors=snap.get('source_errors',[]),scope=sorted(rc1.CODES),external_completeness_verified=False)
    write_csv(docs/'fixture-source-audit.csv',rows,['league','home','away','canonical_home','canonical_away','time','source','status']);write_csv(docs/'fixture-roster.csv',roster,['league','team','kind','resolved']);write_csv(docs/'fixture-coverage.csv',details,['league','home','away','time','sources','status','duplicate_records','cross_source_time_conflict'])
    (docs/'fixture-reliability.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)); esc=html.escape
    (docs/'fixture-reliability.html').write_text('<meta charset="utf-8"><title>Fikstür güvenilirliği</title><h1>Fikstür güvenilirliği</h1><p>Kaynak kapsamı tüm gerçek fikstürün garantisi değildir. Eşleşmeyen kayıtlar ayrı sayılır.</p><a href="reports.html">Raporlar</a> · <a href="fixture-coverage.csv">Maçlar CSV</a> · <a href="fixture-source-audit.csv">Kaynaklar CSV</a> · <a href="fixture-roster.csv">Takımlar CSV</a><pre>'+esc(json.dumps(status,ensure_ascii=False,indent=2))+'</pre><table border="1"><tr><th>Lig</th><th>Ev</th><th>Deplasman</th><th>Saat</th><th>Durum</th></tr>'+''.join('<tr>'+''.join('<td>'+esc(str(r[k]))+'</td>' for k in ('league','home','away','time','status'))+'</tr>' for r in details)+'</table>')
    p=docs/'reports.html';s=p.read_text();link='<p><a href="fixture-reliability.html">Fikstür güvenilirliği ve eksik maç denetimi</a></p>';p.write_text(s.replace('</body>',link+'</body>') if link not in s else s)
    print('Fixture reliability:',json.dumps(status,ensure_ascii=False));
    if status['warning']:print('::warning::Fixture coverage requires review')

if __name__=='__main__':run()
