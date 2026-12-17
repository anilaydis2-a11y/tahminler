"""Scope switch without modifying frozen sources. Run from repository root."""
import csv,json,hashlib,os,io,urllib.request,subprocess,sys,html
from pathlib import Path
from datetime import datetime,timezone
CODES=set('T1 D1 D2 I1 I2 E0 E1 E2 SP1 SP2 F1 F2 P1 N1'.split())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def audit():
    checks=[]
    for folder in ('prospective_archive','beta4_archive','package3_archive','package4_archive'):
        p=Path(folder)/'protocol.json'
        if not p.exists():raise RuntimeError(f'Missing {p}')
        d=json.loads(p.read_text()); refs=d.get('sources',d.get('hashes',{})).copy()
        if 'model_sha' in d:refs[str(p.parent/'models.joblib')]=d['model_sha']
        if folder=='package4_archive':refs.update({'package4.py':d['source'],'package4-policy.json':d['policy'],'package3_archive/protocol.json':d['parent']})
        for k,v in refs.items():
            if sha(k)!=v:raise RuntimeError('Frozen hash mismatch: '+k)
        checks.append({'protocol':str(p),'verified':len(refs)})
    return checks
def download(name,url,required):
    p=Path('data')/name
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=40) as r:b=r.read()
        rows=list(csv.DictReader(io.StringIO(b.decode('utf-8-sig',errors='strict'))))
        if not rows or not required.issubset(rows[0]):raise ValueError('invalid schema')
        if name!='fixtures.csv':
            code=name.split('_')[0]; valid=lambda rs:sum(r.get('Div')==code and str(r.get('FTHG','')).isdigit() and str(r.get('FTAG','')).isdigit() for r in rs)
            if not valid(rows):raise ValueError('no scores')
            if p.exists() and valid(rows)<valid(list(csv.DictReader(io.StringIO(p.read_text(encoding='utf-8-sig',errors='replace'))))):raise ValueError('score count decreased')
        t=p.with_suffix('.rc1tmp');t.write_bytes(b);t.replace(p);return 'updated'
    except Exception as e:
        if not p.exists():raise
        return 'cached: '+type(e).__name__
def main():
    checks=audit(); cfg=json.loads(Path('config.rc1.json').read_text());assert {x['code'] for x in cfg['leagues']}==CODES
    for c in CODES:
        for s in cfg['seasons']:
            if not Path(f'data/{c}_{s}.csv').exists():raise RuntimeError(f'Missing history {c} {s}')
    status={}
    if '--audit-only' not in sys.argv:
        for c in sorted(CODES):status[c]=download(c+'_2627.csv',f'https://www.football-data.co.uk/mmz4281/2627/{c}.csv',{'Div','Date','HomeTeam','AwayTeam','FTHG','FTAG'})
        status['fixtures']=download('fixtures.csv','https://www.football-data.co.uk/fixtures.csv',{'Div','Date','HomeTeam','AwayTeam'})
        subprocess.run([sys.executable,'main.py','--config','config.rc1.json'],check=True)
    d={'utc':datetime.now(timezone.utc).isoformat(),'scope':sorted(CODES),'checks':checks,'downloads':status,'audit_only':'--audit-only' in sys.argv,'promotion':False}
    Path('docs/rc1-status.json').write_text(json.dumps(d,indent=2));Path('docs/rc1.html').write_text('<meta charset="utf-8"><h1>V4.0 RC1</h1><p>14 lig; mevcut motor korunuyor.</p><pre>'+html.escape(json.dumps(d,indent=2))+'</pre><p><a href="package3.html">Paralel performans</a> · <a href="package4.html">Optimizasyon</a></p>')
if __name__=='__main__':main()
