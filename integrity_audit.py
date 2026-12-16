"""Read-only experiment audit; baseline manifest is append-only by convention, not immutable."""
import csv, json, hashlib, math, html, subprocess
from pathlib import Path
from datetime import datetime, timezone, date
from collections import defaultdict
A=Path('prospective_archive'); D=Path('docs'); F=A/'protocol.json'; M=A/'integrity-manifest.json'
# Manifest is deliberately outside the archive glob (frozen reader treats all JSON as matches).
M=Path('audit_manifest.json')
LABELS={'1X2':set('1X2'),'BTTS':{'yes','no'},'HTFT':{a+'/'+b for a in '1X2' for b in '1X2'}}
LABELS.update({m:{'over','under'} for m in ('OU1.5','OU2.5','OU3.5','CORNER8.5','CORNER9.5','CORNER10.5')})
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readcsv(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def run():
    checks=[]
    def check(name,ok,detail='',warn=False):checks.append(dict(check=name,status='PASS' if ok else 'WARN' if warn else 'FAIL',detail=str(detail)))
    p=json.loads(F.read_text()); now=datetime.now(timezone.utc); start=datetime.fromisoformat(p['created']); files=sorted(A.glob('*.json')); current={x.name:digest(x) for x in files}; old=json.loads(M.read_text()) if M.exists() else None
    changed=[k for k,v in (old or {}).get('hashes',{}).items() if current.get(k)!=v];check('Previous manifest',old is not None and not changed,changed,old is None);check('Prior baseline available',old is not None,'First run establishes baseline only',True)
    bad=[k for k,v in p['hashes'].items() if not Path(k).is_file() or digest(Path(k))!=v];check('Frozen code',not bad,f'{len(p["hashes"])} files; {bad}')
    check('Promotion disabled',p.get('promotion') is False)
    # Compare against earliest available Git version, including deleted paths.
    histbad=[]; history_available=False
    try:
        commits=subprocess.check_output(['git','log','--format=%H','--reverse','--',str(A)],text=True).splitlines(); first={}
        for c in commits:
            names=subprocess.check_output(['git','diff-tree','--root','--no-commit-id','--name-only','-r',c,'--',str(A)],text=True).splitlines()
            for n in names:
                if n.endswith('.json') and n not in first:
                    r=subprocess.run(['git','show',c+':'+n],capture_output=True)
                    if r.returncode==0:first[n]=hashlib.sha256(r.stdout).hexdigest()
        history_available=bool(first);histbad=[n for n,h in first.items() if current.get(Path(n).name)!=h]
    except (OSError,subprocess.CalledProcessError):pass
    check('Git history baseline',history_available,'Available history only; force-push not detectable',True);check('Git historical bytes',history_available and not histbad,histbad,not history_available)
    archives={}; invalid=[]; missing=0; gaps=[]; monotone=[]; times=[]
    for x in files:
        if x==F:continue
        a=json.loads(x.read_text()); f=a['fixture']; k=tuple(f[z] for z in ('league_code','date','home','away')); cap=datetime.fromisoformat(a['captured']); kick=datetime.fromisoformat(a['kickoff']); expected=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=__import__('zoneinfo').ZoneInfo('Europe/Istanbul'))
        if k in archives or x.stem!=hashlib.sha256('|'.join(k).encode()).hexdigest() or a['protocol']!=current[F.name]:invalid.append(str(k)+' identity')
        if not start<=cap<kick or kick!=expected or cap>now:times.append(str(k))
        archives[k]=a
        for model in ('champion','challenger'):
            q=a[model]
            for m,v in q.items():
                if m not in LABELS or set(v)!=LABELS[m] or not all(isinstance(z,(int,float)) and math.isfinite(z) and 0<=z<=1 for z in v.values()) or abs(sum(v.values())-1)>1e-7:invalid.append(str((k,model,m)))
            for family in [('OU1.5','OU2.5','OU3.5'),('CORNER8.5','CORNER9.5','CORNER10.5')]:
                if all(m in q for m in family) and any(q[u]['over']+1e-7<q[v]['over'] for u,v in zip(family,family[1:])):monotone.append(str((k,model,family)))
            if 'HTFT' in q and '1X2' in q:gaps.append(max(abs(sum(v for z,v in q['HTFT'].items() if z[-1]==t)-q['1X2'][t]) for t in '1X2'))
        missing+=len(set(a['champion'])-set(a['challenger']))
    check('Archive identity and probabilities',not invalid,invalid);check('Pre-kickoff timestamps',not times,times);check('Threshold monotonicity',not monotone,monotone);check('HTFT marginal consistency',not any(g>1e-7 for g in gaps),f'{sum(g>1e-7 for g in gaps)} mismatches; max={max(gaps,default=0):.6f}',True);check('Missing challengers',missing==0,missing,True)
    check('Historical input provenance',False,'Training snapshots were not archived; timestamps and hashes do not prove absence of leakage',True)
    seen=set(); errors=[]; groups=defaultdict(list)
    for r in readcsv(D/'prospective.csv'):
        k=tuple(r[z] for z in ('league','date','home','away')); m=r['market']; key=(k,m)
        if key in seen or k not in archives or m not in archives[k]['champion']:errors.append(str(key));continue
        seen.add(key);a=archives[k]
        if r['status']!='paired':continue
        try:
            y=r['actual']; vals=[]
            for model in ('champion','challenger'):
                v=a[model][m]; ll=-math.log(max(1e-15,v[y])); b=sum((z-(t==y))**2 for t,z in v.items())/(2 if len(v)==2 else 1); correct=int(max(v,key=v.get)==y)
                if any(abs(float(r[model+'_'+n])-x)>1e-7 for n,x in [('ll',ll),('brier',b),('correct',correct)]):raise ValueError('metric mismatch')
                vals.append(ll)
            for lg in ('ALL',k[0]):groups[lg,m].append((k[1],vals[0]-vals[1]))
        except (KeyError,ValueError,TypeError) as e:errors.append(str(key)+str(e))
    expected={(k,m) for k,a in archives.items() for m in a['champion']};check('Paired rows and recomputed metrics',not errors and seen==expected,f'{len(seen)} rows; {errors}; missing={len(expected-seen)}')
    rules=p['original']; summary=readcsv(D/'prospective-summary.csv'); stats=[]; eligible=[]; sk=set()
    for r in summary:
        k=(r['league'],r['market']); rs=groups[k]; n=len(rs); weeks=len({date.fromisoformat(d).isocalendar()[:2] for d,_ in rs}); ready=(now-start).days>=rules['minimum_days'] and n>=rules['minimum_matches'] and weeks>=rules['minimum_weeks']; tested=bool(r['p']);
        if k in sk or int(r['paired'])!=n or int(r['weeks'])!=weeks or ready!=tested:stats.append(str(k)+' eligibility')
        sk.add(k)
        if n and abs(float(r['delta'])-sum(v for _,v in rs)/n)>1e-7:stats.append(str(k)+' delta')
        if tested:
            lo,hi,pv=map(float,(r['ci_low'],r['ci_high'],r['p']));
            if not (math.isfinite(lo) and math.isfinite(hi) and lo<=hi and 0<=pv<=1):stats.append(str(k)+' bounds')
            eligible.append(r)
        elif any(r[z] for z in ('ci_low','ci_high','holm')):stats.append(str(k)+' premature inference')
    if not set(k for k,v in groups.items() if v)<=sk:stats.append('missing summary group')
    for scope,total in [(True,9),(False,198)]:
        prev=0
        for i,r in enumerate(sorted((r for r in eligible if (r['league']=='ALL')==scope),key=lambda r:float(r['p']))):
            prev=max(prev,min(1,(total-i)*float(r['p']))); expected_decision='Olumlu sinyal; manuel inceleme' if prev<.05 and float(r['ci_low'])>0 else 'Ustunluk kanitlanmadi'
            if abs(float(r['holm'])-prev)>1e-7 or r['decision']!=expected_decision:stats.append(str((r['league'],r['market']))+' Holm/decision')
    check('Statistical eligibility and Holm',not stats,f'{len(eligible)} eligible; {stats}');check('Bootstrap numerical reproduction',False,'Bounds and eligibility checked; independent resampling not implemented',True)
    D.mkdir(exist_ok=True); fail=sum(r['status']=='FAIL' for r in checks)
    with (D/'integrity-audit.csv').open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=['check','status','detail']);w.writeheader();w.writerows(checks)
    (D/'integrity-audit.html').write_text('<!doctype html><meta charset="utf-8"><title>V3.8.9-F</title><style>body{font:16px system-ui;margin:24px;color:#20354a}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:left;overflow-wrap:anywhere}table{width:100%}</style><a href="reports.html">Raporlar</a><h1>V3.8.9-F — Arşiv ve istatistik denetimi</h1><p>'+str(len(archives))+' maç; '+str(fail)+' kritik hata. Otomatik model geçişi yok.</p><p><a href="integrity-audit.csv">CSV</a></p><table><tr><th>Kontrol</th><th>Durum</th><th>Açıklama</th></tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in r.values())+'</tr>' for r in checks)+'</table>',encoding='utf-8')
    if not fail:M.write_text(json.dumps({'created':(old or {}).get('created',now.isoformat()),'hashes':current},indent=2),encoding='utf-8')
    print('Integrity audit:',len(archives),'matches;',fail,'failures;',sum(r['status']=='WARN' for r in checks),'warnings')
    if fail:raise SystemExit(1)
if __name__=='__main__':run()
