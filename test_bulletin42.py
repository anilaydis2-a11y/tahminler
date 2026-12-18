import unittest
from datetime import date,datetime
import bulletin42 as b
class Test(unittest.TestCase):
 def test_window(self):
  for i,n in enumerate([4,3,2,1,1,1,1]):self.assertEqual(len(b.days(date(2026,12,18+i))),n)
 def test_key(self):
  f=dict(date='2026-12-19',league_code='E0',home='A',away='B',time='20:00');self.assertEqual(b.key(f)[0],f['date']);self.assertEqual(b.kickoff(f).utcoffset().total_seconds(),10800)
