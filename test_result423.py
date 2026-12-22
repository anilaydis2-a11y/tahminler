import unittest,copy
from result423 import apply,pending
class Tests(unittest.TestCase):
 def setUp(self):
  self.r=dict(fixture=dict(league_code='E0',date='2026-12-19',time='18:00',home='Arsenal',away='Chelsea'),status='finished',score=[2,1],half=None,corners=[5,4])
  self.m=dict(id=1,league_id=1,event_date='2026-12-19T15:00:00Z',home_team='Arsenal',away_team='Chelsea',status='finished',home_score=2,away_score=1,home_score_ht=0,away_score_ht=0)
 def test_half(self):
  self.assertEqual(apply(self.r,{'BSD':[self.m]}),'half');self.assertEqual(pending(self.r),0)
 def test_conflict(self):
  self.m['home_score']=3;old=copy.deepcopy(self.r);self.assertEqual(apply(self.r,{'BSD':[self.m]}),'score_conflict');self.assertEqual(self.r,old)
 def test_duplicate(self):self.assertEqual(apply(self.r,{'BSD':[self.m,self.m]}),'ambiguous_BSD')
 def test_wrong_league(self):
  self.m['league_id']=2;self.assertEqual(apply(self.r,{'BSD':[self.m]}),'unmatched')
 def test_not_finished(self):
  self.m['status']='live';self.assertEqual(apply(self.r,{'BSD':[self.m]}),'unconfirmed_finish_BSD')
 def test_invalid_half(self):
  self.m['home_score_ht']=3;self.assertEqual(apply(self.r,{'BSD':[self.m]}),'unchanged')
 def test_missing_score(self):
  self.r.update(status='unmatched',score=None,corners=None);self.assertEqual(apply(self.r,{'BSD':[self.m]}),'score+half');self.assertEqual(pending(self.r),3)
