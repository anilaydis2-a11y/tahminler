"""Merge verified PitchAPI fixtures with existing CSV fixtures; never guess team identity."""
import json, os, urllib.request, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
TR=ZoneInfo('Europe/Istanbul')
ROOT=Path(__file__).resolve().parent
LEAGUES=json.loads((ROOT/'pitch_leagues.json').read_text())
ALIASES=json.loads((ROOT/'team_aliases.json').read_text())
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold().replace('ı','i')) if c.isascii() and c.isalnum())
def fetch(today):
    key=os.getenv('PITCHAPI_KEY'); rows=[]; notes=[]
    if not key: return rows,['PitchAPI anahtari yok; CSV kullaniliyor']
    for day in (today-timedelta(days=1),today):
        try:
            req=urllib.request.Request(f'https://api.pitchapi.dev/v1/date/{day}?status=all',headers={'X-API-KEY':key})
            with urllib.request.urlopen(req,timeout=40) as r: payload=json.load(r)
            batch=payload['data']['matches']
            if not isinstance(batch,list): raise ValueError('matches')
            rows.extend(batch); notes.append(f'{day}: {len(batch)} API kaydi')
        except Exception as e: notes.append(f'{day}: API hatasi ({type(e).__name__}); CSV yedek')
    return rows,notes

def merge(code, history, csv_rows, api_rows, today):
    names={m[s] for m in history if m['season']=='2627' for s in ('home','away')}
    index={}
    for n in names: index.setdefault(norm(n),set()).add(n)
    def resolve(n):
        alias=ALIASES.get(code,{}).get(n,n)
        found=index.get(norm(alias),set())
        return next(iter(found)) if len(found)==1 else None
    merged={(f['home'],f['away']):dict(f,source='Football-data.co.uk') for f in csv_rows if f['date']==today.isoformat()}
    issues=[]; blocked=set(); seen={}; conflicts=set()
    for m in api_rows:
        if m.get('league',{}).get('id')!=LEAGUES.get(code): continue
        try:
            dt=datetime.fromisoformat(m['time_utc'].replace('Z','+00:00')).astimezone(TR)
            h,a=m['home_team']['name'],m['away_team']['name']
            home,away=resolve(h),resolve(a)
            if dt.date()!=today: continue
            if not home or not away or home==away:
                issues.append(f'Eslesmedi: {h} - {a}'); continue
            k=(home,away)
            if m['status']!='not_started': blocked.add(k); continue
            time=dt.strftime('%H:%M')
            if k in seen and seen[k]!=time: conflicts.add(k); continue
            seen[k]=time
            merged[k]={'date':today.isoformat(),'time':time,'home':home,'away':away,'league_code':code,'source':'PitchAPI + Football-data.co.uk' if k in merged and 'Football-data' in merged[k]['source'] else 'PitchAPI'}
        except (KeyError,TypeError,ValueError,AttributeError): issues.append('Gecersiz API kaydi')
    for k in blocked|conflicts: merged.pop(k,None)
    issues.extend(f'Saat cakismasi: {h} - {a}' for h,a in sorted(conflicts))
    return list(merged.values()),issues
