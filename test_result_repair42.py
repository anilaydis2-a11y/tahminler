import unittest
from result_repair42 import half,complete,enrich,candidates
class Tests(unittest.TestCase):
 def test_half(self):
  self.assertEqual(half({'score_home_ht':0,'score_away_ht':1},[2,1]),[0,1]);self.assertIsNone(half({},[2,1]));self.assertIsNone(half({'score_home_ht':3,'score_away_ht':0},[2,1]))
 def test_retry(self):
  r={'status':'finished','score':[2,1],'corners':[4,5],'half':None,'match_id':'m_a'};self.assertFalse(complete(r));m={'id':'m_a','status':'finished','score_home':2,'score_away':1,'score_home_ht':1,'score_away_ht':0};self.assertEqual(enrich(r,m,None,0),('complete',0));self.assertTrue(complete(r))
 def test_conflict(self):
  r={'score':[2,1]};self.assertEqual(enrich(r,{'status':'finished','score_home':3,'score_away':1},None,0),('score_conflict',0));self.assertEqual(r,{'score':[2,1]})
 def test_match(self):
  from results_engine import LEAGUES
  f=dict(league_code='E0',date='2026-12-19',time='15:00',home='Liverpool',away='Tottenham');m=dict(id='m_a',league={'id':LEAGUES['E0']},time_utc='2026-12-19T14:00:00Z',home_team={'name':'Liverpool'},away_team={'name':'Tottenham'});self.assertEqual(candidates(f,[m],''),[m]);self.assertEqual(len(candidates(f,[m,dict(m,id='m_b')],'')),2);self.assertEqual(candidates(f,[m,dict(m,id='m_b')],'m_a'),[m])
