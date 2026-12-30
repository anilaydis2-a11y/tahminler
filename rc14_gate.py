"""Recheck RC10 without altering its frozen source identity or past decisions."""
from datetime import datetime,timedelta
from pathlib import Path
from rc5_daily import read,DOC,fixture_key
from rc6_daily import kickoff,digest
from rc5_data import TR
import rc10_daily as ten

def pending_counts(matches,now,protocol):
    waiting=overdue=0
    for path in ten.ARCH.glob('*.json'):
        row=read(path)
        if row['protocol']!=protocol:
            continue
        k=fixture_key(row['fixture'])
        if path.stem!=digest(k) or matches[k[:4]]['key']!=k:
            raise ValueError('RC10 gate identity')
        missing=len(ten.LABELS)-len(matches[k[:4]]['results'])
        if now<kickoff(k)+timedelta(hours=3):
            waiting+=missing
        else:
            overdue+=missing
    return waiting,overdue

def refresh():
    d=read(DOC/'rc10-status.json')
    now=datetime.now(TR)
    if d['day']!=str(now.date()):
        raise ValueError('Stale RC10 status')
    matches=ten.production(d['day'])
    waiting,overdue=pending_counts(matches,now,d['protocol'])
    if waiting+overdue!=d['counts']['pending']:
        raise ValueError('RC10 pending count mismatch')
    d['gate']=ten.eligibility(d['live']['audit'],d['missing']+overdue+d['counts']['other'],
        d['counts']['gap']>1e-8,d['model']['guards'])
    d['gate'].update(waiting=waiting,overdue=overdue)
    ten.export(d)
    print('RC10 waiting',waiting,'overdue',overdue,'manual review',d['gate']['review'])

if __name__=='__main__':
    refresh()
