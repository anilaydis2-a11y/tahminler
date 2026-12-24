import unittest,json
from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import chdir
from datetime import datetime
import numpy as np
from rc13_model import profiles,league_calibration
from rc13_policy import LABELS,passes,choose,decide,explain,monitor,recent,NAMES
from rc13_daily import capture,archive,ARCH,lists,health
from rc13_page import table
from rc13_audit import legacy,interval

class Features(unittest.TestCase):
    row=('2026-12-01','E0','A','B','2627',(2,1,0,1,6,5))
    def test_same_day(self):
        a=profiles([self.row,self.row])
        np.testing.assert_equal(a[0],a[1])
    def test_venue(self):
        a=profiles([self.row,('2026-12-02',*self.row[1:])])
        self.assertGreater(a[1,0],a[0,0])
        self.assertGreater(a[1,7],a[0,7])
    def test_unplayed(self):
        x=(*self.row[:-1],None)
        a=profiles([x,('2026-12-02',*x[1:])])
        np.testing.assert_equal(a[0],a[1])
    def test_result_hidden(self):
        np.testing.assert_equal(profiles([self.row]),profiles([(*self.row[:-1],None)]))
    def test_league(self):
        p=np.full(12,.3)
        y=np.array([1,1,1,0,0,0,0,0,1,0,0,0])
        lg=np.array(list('AAAABBBBCCCC'))
        _,offsets=league_calibration(p,y,lg,np.arange(12)<8)
        self.assertGreater(offsets['A'],offsets['B'])
        self.assertNotIn('C',offsets)
    def test_validation_untouched(self):
        p=np.linspace(.1,.4,20)
        y=np.arange(20)%2
        l=np.array(['E0']*20)
        a=league_calibration(p,y,l,np.arange(20)<10)
        y[10:]=0
        b=league_calibration(p,y,l,np.arange(20)<10)
        np.testing.assert_equal(a[0],b[0])

class Gates(unittest.TestCase):
    def setUp(self):
        self.g=dict(binary=True,edge=3,n=50,lower=.6,baseline=.55,net={'RC10':1,'RC12':0})
        self.q={m:np.full((2,len(v)),1/len(v)) for m,v in LABELS.items()}
        self.rules={m:dict(model='RC12',cut=0.,enabled=True,confirm=self.g) for m in LABELS}
    def test_paired(self):
        self.assertTrue(passes(self.g))
    def test_net_loss(self):
        self.assertFalse(passes(dict(self.g,net={'RC10':2,'RC12':-1})))
    def test_sample(self):
        self.assertFalse(passes(dict(self.g,n=39)))
    def test_edge(self):
        self.assertFalse(passes(dict(self.g,edge=-1)))
    def test_tie(self):
        self.assertTrue(passes(dict(self.g,edge=0)))
        self.assertFalse(passes(dict(self.g,edge=0,binary=False)))
    def test_tie_low_bound(self):
        self.assertFalse(passes(dict(self.g,edge=0,lower=.54)))
    def test_confirmation(self):
        n=np.arange(300)
        y=n%2
        p=np.eye(2)[y]*.6+.2
        y[200:]=1-y[200:]
        rule=choose(p,y,n<100,(n>=100)&(n<200),n>=200,{'RC10':p})
        self.assertFalse(rule['enabled'])
    def test_single(self):
        self.q['1X2'][:]=[.8,.1,.1]
        args=decide(self.q,self.rules,{})
        rows=explain(0,self.q,self.rules,{},set(),*args)
        self.assertEqual(sum(v['listed'] for v in rows.values()),1)
    def test_suspension(self):
        items,idx,_=decide(self.q,self.rules,{},set(LABELS))
        self.assertTrue((idx==-1).all())
    def test_order(self):
        items,_,_=decide(self.q,self.rules,{'BTTS':np.array([True,False])})
        self.assertEqual(list(items['BTTS']),[-1,0])
    def test_cut(self):
        self.rules['1X2']['cut']=.9
        self.assertEqual(decide(self.q,self.rules,{})[0]['1X2'][0],-1)

class Live(unittest.TestCase):
    now=datetime.fromisoformat('2026-12-23T15:00:00+03:00')
    def setUp(self):
        self.f=dict(date='2026-12-23',league_code='E0',home='A',away='B',time='16:00')
        q={m:{k:1/len(labels) for k in labels} for m,labels in LABELS.items()}
        self.row=dict(fixture=self.f,parent_time=self.now.isoformat(),q=q)
        self.event=dict(day='2026-12-22',market='1X2',models={k:'1' for k in NAMES},trial='2',actual='1',pick='2',listed=True)
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(chdir(self.tmp.name))
        ARCH.mkdir()
    def test_once(self):
        self.assertTrue(capture(self.row,self.now))
        self.assertFalse(capture(self.row,self.now))
    def test_late(self):
        self.assertFalse(capture(self.row,self.now.replace(hour=16)))
    def test_example(self):
        self.assertFalse(capture(dict(self.row,example=True),self.now))
    def test_parent_time(self):
        self.assertFalse(capture(self.row,self.now.replace(hour=14)))
    def test_tamper(self):
        capture(self.row,self.now)
        f=next(ARCH.glob('*.json'))
        f.write_text(json.dumps(dict(json.loads(f.read_text()),example=True)))
        with self.assertRaises(ValueError):
            archive({},'2026-12-23',{},'test')
    def test_kicked(self):
        self.assertEqual(lists([self.row],self.now.replace(hour=17)),([],[],[]))
    def test_inconsistent(self):
        self.row['q']['1X2']=dict(zip('1X2',[.1,.2,.7]))
        with self.assertRaises(ValueError):
            capture(self.row,self.now)
    def test_health(self):
        self.assertEqual(health(self.f,self.now)['lineups'],0)
        self.assertFalse(health(self.f,self.now)['adjusted'])
    def test_minimum(self):
        self.assertFalse(monitor([self.event]*29,'2026-12-23')['1X2']['blocked'])
        self.assertTrue(monitor([self.event]*30,'2026-12-23')['1X2']['blocked'])
    def test_no_same_day(self):
        self.assertFalse(monitor([self.event]*30,'2026-12-22')['1X2']['blocked'])
    def test_recent(self):
        self.assertEqual(len(recent([self.event],'2026-12-23')),36)
    def test_90(self):
        self.assertEqual({r['days'] for r in recent([self.event],'2027-02-01')},{90})
    def test_html(self):
        self.assertNotIn('<script>',table('Test',[['<script>']]))
    def test_old(self):
        self.assertEqual(legacy()['records'],0)
    def test_week(self):
        self.assertIsNone(interval(['2026-01-01']*100,np.zeros(100))['lo'])
    def test_interval(self):
        d=[f'2026-{k:02d}-01' for k in range(1,10)]
        self.assertEqual(interval(d,np.ones(9))['lo'],1.)

if __name__=='__main__':
    unittest.main()
