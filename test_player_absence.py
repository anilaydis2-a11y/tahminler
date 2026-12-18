import unittest,tempfile,json
from pathlib import Path
from datetime import datetime,timezone,timedelta
from player_absence import load,attach
class Test(unittest.TestCase):
 def test_filter(self):
  now=datetime.now(timezone.utc); kick=now+timedelta(hours=1); f=dict(date='2026-12-18',league_code='T1',home='A',away='B'); r=dict(f,team='A',player='P',kind='injury',confirmed=True,source='https://example.org/news',observed_at=now.isoformat(),expires_at=kick.isoformat())
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.json'; p.write_text(json.dumps([r,r,dict(r,player='Q',confirmed=False),dict(r,player='R',observed_at=kick.isoformat())])); self.assertEqual(len(load(f,now,kick,p)),1); self.assertEqual(load(f,kick,kick,p),[])
 def test_no_change(self):
  now=datetime.now(timezone.utc); x={'fixture':{},'prediction':{'1x2':[.3,.3,.4]}}; self.assertEqual(attach(x,now,now+timedelta(hours=1))['prediction'],{'1x2':[.3,.3,.4]})
