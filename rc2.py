"""Operational wrappers; frozen model sources remain untouched."""
import csv,json,os,sys,html
from pathlib import Path
from datetime import datetime,timedelta
from collections import Counter
import rc1

def daily():
    import fixture_engine,markets,runpy
    from unittest.mock import patch
    from datetime import datetime
    today=datetime.now(markets.TR).date(); rows=[]
    original=fixture_engine.fetch
    def fetch(day):
        batch,notes=original(day)
        for m in batch:
            league=m.get('league') or {}; lid=league.get('id'); codes=[c for c,v in fixture_engine.LEAGUES.items() if v==lid]
            try:
                dt=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00')).astimezone(markets.TR)
                reason='other_date' if dt.date()!=today else 'outside_scope' if not set(codes)&rc1.CODES else 'provider_not_started_false' if m.get('status')!='not_started' else 'started' if dt<=datetime.now(markets.TR) else 'candidate_before_team_matching'
            except (KeyError,ValueError,TypeError): reason='invalid_time'
            rows.append(dict(league='|'.join(codes),provider_league=lid,home=(m.get('home_team') or {}).get('name'),away=(m.get('away_team') or {}).get('name'),time=m.get('time_utc'),reason=reason))
        return batch,notes
    # Execute the unchanged main script in this process, with observational wrappers.
    import subprocess
    def execute(args,check=True):
        old=sys.argv; sys.argv=args[1:]
        try:
            with patch.object(fixture_engine,'fetch',fetch): runpy.run_path('main.py',run_name='__main__')
        finally: sys.argv=old
    with patch.object(subprocess,'run',execute): rc1.main()
    p=Path('docs/rc2-fixtures.csv')
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['league','provider_league','home','away','time','reason']);w.writeheader();w.writerows(rows)
    p=Path('docs/index.html'); s=p.read_text();s=s.replace('Seçim yapılabilecek yeterli veriyle eşleşen fikstür bulunamadı. Veri indirme iş akışını kontrol edin.','Bugün takip edilen 14 ligde analiz edilebilecek karşılaşma bulunamadı. Fikstür, veri yeterliliği ve maç başlangıç durumları kontrol edilmelidir.');p.write_text(s)
    print('RC2 raw fixture diagnostics:',dict(Counter(r['reason'] for r in rows)))

def local():
    import result_coverage as c
    idx=c.history(Path('data')); now=datetime.now(c.TR); added=0
    for p in Path('predictions').glob('*.json'):
        try: day=datetime.fromisoformat(p.stem).date()
        except ValueError: continue
        if not now.date()-timedelta(days=30)<=day<=now.date():continue
        dest=Path('results')/p.name; dest.parent.mkdir(exist_ok=True)
        payload=json.loads(dest.read_text()) if dest.exists() else {'date':p.stem,'rows':[]}; dirty=False
        for k,item in json.loads(p.read_text()).items():
            f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=c.TR)
            if now<kick+timedelta(hours=3):continue
            matches=[r for r in payload['rows'] if r['key']==k]
            if len(matches)>1:continue
            row=matches[0] if matches else dict(key=k,fixture=f,status='unmatched',score=None,half=None,corners=None)
            if any(row['fixture'].get(x)!=f.get(x) for x in ('league_code','date','home','away','time')):continue
            status,fields=c.merge(row,idx.get(c.key(f),[]))
            if fields:
                if not matches:payload['rows'].append(row)
                dirty=True;added+=len(fields)
        if dirty:c.atomic(dest,payload)
    print('RC2 local fields added:',added)

def alternate():
    if os.getenv('RC2_ENABLE_ALTERNATE','').lower()!='true':print('RC2 alternate disabled; existing cache preserved');return
    import refresh_alternate as a
    if os.getenv('API_FOOTBALL_KEY'):a.refresh(date_limit=1,stats_limit=2)

def weekly():
    # Inspect remote historical files without replacing any training inputs.
    import urllib.request,hashlib
    out=[]
    for code in sorted(rc1.CODES):
        for season in ('2223','2324','2425','2526'):
            p=Path(f'data/{code}_{season}.csv')
            try:
                with urllib.request.urlopen(f'https://www.football-data.co.uk/mmz4281/{season}/{code}.csv',timeout=20) as r:b=r.read()
                state='identical' if hashlib.sha256(b).hexdigest()==rc1.sha(p) else 'different_review_required'
            except Exception as e:state=type(e).__name__
            out.append(dict(file=str(p),status=state))
    Path('docs/rc2-history-check.json').write_text(json.dumps(out,indent=2))

def status():
    checks=rc1.audit(); d=dict(utc=datetime.now().astimezone().isoformat(),checks=checks,alternate_enabled=os.getenv('RC2_ENABLE_ALTERNATE','').lower()=='true',promotion=False)
    Path('docs/rc2-status.json').write_text(json.dumps(d,indent=2));Path('docs/rc2.html').write_text('<meta charset="utf-8"><h1>RC2</h1><a href="rc2-fixtures.csv">Fikstur denetimi</a><pre>'+html.escape(json.dumps(d,indent=2))+'</pre>')
if __name__=='__main__':{'daily':daily,'local':local,'alternate':alternate,'weekly':weekly,'status':status}[sys.argv[1]]()
