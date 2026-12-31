import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime,timedelta
from collections import Counter
from pathlib import Path
import numpy as np
from rc4_daily import LABELS
from rc5_data import TR
from rc5_daily import fixture_key
from rc6_daily import kickoff
from rc5_engine import independent,dc
import rc16_scores as s
import rc16_model as m
import rc16_daily as d
import rc16_effects as e

class Scores(unittest.TestCase):
    def test_dc_zero(self):
        x=np.array([.1,2.9])
        p=independent(x,x)
        np.testing.assert_allclose(dc(p,x,x,0),p)
    def test_dc_mass(self):
        x=np.array([1.2,2.3])
        p=independent(x,x)
        v=dc(p,x,x,-.08)
        np.testing.assert_allclose(v.sum((1,2)),1)
        self.assertTrue(np.all(v[:,0,0]>p[:,0,0]))
    def test_transitions(self):
        p=independent(np.array([.8]),np.array([.6]))
        rates={i:(np.array([1.]),np.array([.8])) for i in range(-2,3)}
        j=s.transitions(p,rates)
        self.assertEqual(j.shape,(1,9))
        self.assertTrue((j>0).all())
        np.testing.assert_allclose(j.reshape(-1,3,3).sum(2),s.result(p))
    def test_state(self):
        np.testing.assert_allclose(s.state(np.array([-5,-2,2,5]))[:,0],[-2,-2,2,2])
    def test_day_block(self):
        rows=[('2026-01-01','E0','A','B','2526',z) for z in [(1,0,0,0,1,1),None]]
        np.testing.assert_array_equal(*s.history_features(rows,{}))
    def test_only_scores(self):
        p=m.encode_score({'1X2':np.array([[.4,.3,.3]])},0)
        self.assertEqual(set(p),{'1X2'})
        self.assertEqual(p['1X2']['X'],.3)

class Gates(unittest.TestCase):
    def test_pair(self):
        self.assertEqual(m.concentration('HTFT',[0,8,0,8]),1.)
        self.assertEqual(m.concentration('HTFT',[0,4,8,1]),.5)
    def test_single(self):
        self.assertEqual(m.concentration('1X2',[0,0,2,0]),.75)
    def test_fallback(self):
        a=np.tile([.6,.4],(20,1))
        b=np.tile([.9,.1],(20,1))
        y=np.arange(20)>=10
        _,v=m.route({'RC14':a,'trial':b},y.astype(int),~y,y)
        self.assertEqual(v['model'],'RC14')
    def test_heldout(self):
        n=np.arange(500)
        p=np.tile([.1,.9],(500,1))
        def rule(y):
            return m.choices('BTTS',p,y,n<200,(n>=200)&(n<400))
        r=rule(n%2)
        self.assertFalse(r['enabled'])
        self.assertEqual(r,rule(np.where(n<400,n%2,1-n%2)))
    def test_equal_count(self):
        p=np.tile([.1,.3,.6],(100,1))
        self.assertEqual(m.equal_draw({'t':p},np.zeros(100))['t']['n'],20)
    def test_rolling(self):
        v={'captured':'a','choices':{k:dict(top=t[0]) for k,t in LABELS.items()}}
        self.assertEqual(d.blocks([v]*29),{})
        self.assertIn('HTFT',d.blocks([v]*30))
    def test_signal_not_pick(self):
        meta={'1X2':dict(rule=dict(reasons=['PAS'],cut=.2),signals={'X':dict(enabled=True,cut=.2)})}
        c=m.decide({'1X2':{'1':.4,'X':.35,'2':.25}},meta)['1X2']
        self.assertEqual(c['alerts'],['X'])
        self.assertIsNone(c['pick'])

class Daily(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(d,'ARCH',Path(self.enterContext(TemporaryDirectory()))))
        self.f=dict(date='2026-12-30',time='22:30',league_code='E0',home='A',away='B')
        self.now=datetime(2026,12,30,14,tzinfo=TR)
        self.q={k:{x:1/len(v) for x in v} for k,v in LABELS.items()}
        self.row=dict(fixture=self.f,q=self.q,parent_time=self.now.isoformat())
    def test_immutable(self):
        self.assertTrue(d.save(self.row,self.now))
        self.assertFalse(d.save(self.row,self.now+timedelta(hours=1)))
    def test_clock(self):
        self.assertFalse(d.save(self.row,self.now-timedelta(minutes=1)))
        self.assertFalse(d.save(self.row,kickoff(fixture_key(self.f))))
    def test_example(self):
        self.assertFalse(d.save(dict(self.row,example=True),self.now))
    def test_missing_fpl(self):
        self.assertEqual(e.observe([],{},0,self.now)[0],{})
    def test_fpl_fail(self):
        card={'fixture':self.f,'context':{'fpl':{'event':1}}}
        with patch.object(e,'get',side_effect=TimeoutError) as get:
            self.assertEqual(e.observe([card],{},0,self.now,get)[0],{})
    def test_trials(self):
        team=dict(xg=1.,xga=1.,attack=0,defence=0,gk=0)
        r=e.experiment([team,dict(team,gk=1)],[1.,1.],0.)
        self.assertGreater(r['players']['1'],r['xg']['1'])
        z=Counter()
        e.evaluate(z,r,'1')
        self.assertEqual(z['n'],1)
        self.assertLess(z['players'],z['xg'])
