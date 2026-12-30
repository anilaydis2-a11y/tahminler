import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime,timedelta
import numpy as np
from rc4_daily import LABELS
from rc5_data import TR
from rc6_daily import kickoff
from rc5_daily import fixture_key
import rc15_model as m
import rc15_daily as daily
import rc15_sources as src

T=datetime(2026,12,30,13,tzinfo=TR)
F=dict(league_code='E0',date='2026-12-30',home='Newcastle',away='Chelsea',time='22:30')
Q={k:{v:1/len(labels) for v in labels} for k,labels in LABELS.items()}
def rules():
    return {k:dict(enabled=True,signals={v:dict(enabled=True,cut=.1) for v in labels}) for k,labels in LABELS.items()}

class Model(unittest.TestCase):
    def test_blocks(self):
        rows=[('2025-12-31','','','','2526'),('2026-01-01','','','','2526'),('2026-08-01','','','','2627')]
        _,a,b,t,_=m.windows(rows)
        for i,mask in enumerate([a,b,t]):
            self.assertEqual(np.flatnonzero(mask).tolist(),[i])
    def test_signal_never_replaces_top(self):
        q=dict(Q,**{'1X2':{'1':.44,'X':.36,'2':.20}})
        d=m.decide(q,rules())['1X2']
        self.assertEqual(d['top'],'1')
        self.assertIn('X',d['signals'])
    def test_agreement(self):
        q=dict(Q,**{'1X2':{'1':.19,'X':.32,'2':.49}})
        self.assertIsNone(daily.policy(q,rules(),Q)['1X2']['selection'])
    def test_concentration(self):
        i=np.arange(900)
        p=np.tile([.3,.7],(900,1))
        v=m.audit(p,i%2,i<300,(i>=300)&(i<600),i>=600,['no','yes'])
        self.assertFalse(v['enabled'])
        self.assertEqual(v['dominant'],1)
    def test_future_outcome_isolation(self):
        i=np.arange(900)
        p=np.column_stack((.1+.8*(i%2),.9-.8*(i%2)))
        v=[m.audit(p,y,i<300,(i>=300)&(i<600),i>=600,['no','yes']) for y in
            (1-i%2,np.where(i>=600,i%2,1-i%2))]
        self.assertNotEqual(v[0]['hits'],v[1]['hits'])
        self.assertEqual(v[0]['enabled'],v[1]['enabled'])
        self.assertEqual(v[0]['signals']['yes']['cut'],v[1]['signals']['yes']['cut'])
    def test_no_quota(self):
        r=rules()
        for v in r.values():v['enabled']=False
        self.assertTrue(all(x['selection'] is None for x in m.decide(Q,r).values()))
    def test_lock(self):
        with TemporaryDirectory() as tmp,patch.object(daily,'ARCH',Path(tmp)):
            r=dict(fixture=F,parent_time=T.isoformat(),q=Q)
            self.assertTrue(daily.save(r,T))
            self.assertFalse(daily.save(r,T+timedelta(hours=1)))
    def test_wrong_time(self):
        with TemporaryDirectory() as tmp,patch.object(daily,'ARCH',Path(tmp)):
            r=dict(fixture=F,parent_time=T.isoformat(),q=Q)
            self.assertFalse(daily.save(r,T-timedelta(hours=1)))
            self.assertFalse(daily.save(r,kickoff(fixture_key(F))))
    def test_margins(self):
        q=dict(Q,**{'1X2':{'1':.2,'X':.3,'2':.5}})
        with self.assertRaises(ValueError):daily.integrity(q)

class Sources(unittest.TestCase):
    def setUp(self):
        self.live={i:dict(id=i,stats=dict(minutes=90,starts=1,expected_goals='0.1'),explain=[dict(fixture=5)]) for i in range(11)}
        self.fixture=dict(id=5,stats=[dict(identifier='bps',h=[dict(element=i) for i in self.live],a=[])])
    def read(self):
        return src.aggregate(self.fixture,'h',self.live)
    def test_xg(self):
        self.assertAlmostEqual(self.read()[0],1.1)
    def test_partial(self):
        self.live[1]['stats']['starts']=0
        with self.assertRaises(ValueError):self.read()
    def test_double(self):
        self.live[0]['explain'].append(dict(fixture=6))
        with self.assertRaises(ValueError):self.read()
    def test_nan(self):
        self.live[0]['stats']['expected_goals']='nan'
        with self.assertRaises(ValueError):self.read()
    def test_timezone(self):
        with self.assertRaises(ValueError):src.stamp('2026-12-30T12:00')
    def test_outage(self):
        with patch.object(src,'fpl',side_effect=TimeoutError):
            data,s=src.collect([F],T)
            self.assertIsNone(data[fixture_key(F)]['fpl'])
            self.assertIn('TimeoutError',s)
    def test_started(self):
        self.assertFalse(src.collect([F],kickoff(fixture_key(F)))[0])
    def test_espn(self):
        c=dict(id='5',date='2026-12-30T19:30Z',status=dict(type=dict(state='pre')),
               competitors=[dict(homeAway=s,team=dict(id=s,displayName=F[s])) for s in ['home','away']])
        d=dict(header=dict(id='5',league=dict(slug='eng.1'),competitions=[c]),rosters=[
            dict(team=dict(id=s),homeAway=s,roster=[dict(starter=True,athlete=dict(id=s+str(i),displayName='name')) for i in range(11)]) for s in ['home','away']])
        self.assertEqual(len(src.eleven(F,'5',d)),2)
        c['status']['type']['state']='in'
        with self.assertRaises(ValueError):src.eleven(F,'5',d)
