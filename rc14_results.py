"""Verified final scores. Only fill null fields for these four reviewed events."""
from datetime import datetime
from pathlib import Path
import json
import markets
from rc5_daily import read,dump
from rc8_results import url,summary

DAY="2026-12-29"
# TR kickoff, provider id, ESPN event, home/away team ids, FT, corners.
EVENTS={
    ("E0","Tottenham","Brighton"):("22:30","m_4ZQFCF","401879186",["367","331"],[1,1],[3,4]),
    ("E0","Hull","Leeds"):("22:30","m_0lC93S","401879190",["306","357"],[0,5],[2,7]),
    ("E1","Burnley","Lincoln"):("22:45","m_0nOexJ","401879675",["379","314"],[1,0],[4,3]),
    ("E1","Norwich","Charlton"):("22:45","m_261zqM","401879671",["381","372"],[1,0],[8,6])
}

def verify(k,data):
    time,_,eid,ids,score,corners=EVENTS[k]
    header=data['header']
    game,=header['competitions']
    dt=datetime.fromisoformat(game['date'].replace('Z','+00:00'))
    if (str(game['id'])!=eid or str(header['id'])!=eid or
        header['league']['slug']!=('eng.1' if k[0]=='E0' else 'eng.2') or
        not dt.tzinfo or dt.astimezone(markets.TR).strftime('%Y-%m-%d %H:%M')!=DAY+' '+time
        or game['status']['type']['name']!='STATUS_FULL_TIME'):
        raise ValueError('Final fixture mismatch')
    for i,side in enumerate(('home','away')):
        a,=[t for t in game['competitors'] if t['homeAway']==side]
        b,=[t for t in data['boxscore']['teams'] if t['homeAway']==side]
        v,=[s['displayValue'] for s in b['statistics'] if s['name']=='wonCorners']
        if (a['team']['id']!=ids[i] or b['team']['id']!=ids[i] or
            int(a['score'])!=score[i] or int(v)!=corners[i]):
            raise ValueError('Corner verification mismatch')

def repair(folder=Path('results'),online=False):
    path=folder/(DAY+'.json')
    if not path.exists():
        return []
    data=read(path)
    if data['date']!=DAY:
        raise ValueError('Wrong result date')
    report=[]
    changed=False
    for k,(time,mid,eid,ids,ft,corners) in EVENTS.items():
        league,h,a=k
        slug='eng.1' if league=='E0' else 'eng.2'
        if online:
            verify(k,summary(slug,eid))
        key='|'.join((league,DAY,h,a))
        candidates=[r for r in data['rows'] if r['key']==key]
        status='missing_or_duplicate'
        if len(candidates)==1:
            r=candidates[0]
            f=r['fixture']
            status='conflict'
            if (tuple(f.get(t) for t in ('league_code','date','time','home','away'))==(league,DAY,time,h,a)
                and r.get('score')==ft and r.get('match_id')==mid and r['status']=='finished'):
                if r.get('corners') is None:
                    r.update(corners=corners,corners_source='ESPN',corners_url=url(slug,eid))
                    changed=True
                    status='repaired'
                elif r['corners']==corners:
                    status='confirmed'
        report.append(dict(key=key,status=status,source=url(slug,eid),corners=corners))
    if changed:
        dump(path,data)
    return report

if __name__=='__main__':
    import sys
    rows=repair(online='--verify' in sys.argv)
    dump(Path('docs/rc14-corners.json'),rows)
    for row in rows:
        print(row['key'],row['status'])
