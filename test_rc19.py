import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from datetime import datetime
import numpy as np
from rc19_model import MARKETS,dynamic,monthly,distribution
from rc19_eval import consensus,select,active_archive,summary
import rc19_daily as d

def game(day='2026-04-10',h='A',a='B',y=(2,1,1,0,5,3),lg='E0'):
    return (day,lg,h,a,'2526' if y else 'future',y)

def markets():
    rec={}
    for m,labels in MARKETS.items():
        t=labels[0]
        rec[m]=dict(q=dict.fromkeys(labels,1/len(labels)),top=t,rc17=t,rc18=t,package3=t,agree=True,
            candidate=t,pick=t,threshold=.09,validation_block=False,recent_block=False)
    return rec

class TestRC19(unittest.TestCase):
    def test_day_barrier(self):
        rows=[game(),game(a='C'),game('2026-04-12',a='C',y=None)]
        a,_=dynamic(rows,{})
        rows[0]=game(y=(0,4,0,2,0,0))
        b,_=dynamic(rows,{})
        np.testing.assert_array_equal(a[:2],b[:2])
        self.assertFalse(np.allclose(a[2],b[2]))

    def test_unplayed_has_no_effect(self):
        rows=[game(),game('2026-04-12',y=None),game('2026-04-14',y=None)]
        a,_=dynamic(rows,{})
        b,_=dynamic([rows[0],rows[-1]],{})
        np.testing.assert_allclose(a[-1],b[-1])

    def test_team_draw_shrinkage(self):
        r=game('2026-04-12',y=None)
        x,info=dynamic([game(y=(1,1,0,0,5,5)),r],{})
        self.assertTrue(.26<info[r[:4]]['draw'][0]<1)

    def test_league_isolation(self):
        r=game('2026-04-12',lg='E1',y=None)
        _,info=dynamic([game(),r],{})
        np.testing.assert_allclose(info[r[:4]]['attack'],0.)

    def test_opponent_strength(self):
        r=game('2026-04-12',h='C',a='A',y=None)
        a,_=dynamic([game(),r],{})
        b,_=dynamic([game(y=(0,3,0,1,4,4)),r],{})
        self.assertLess(a[-1,2],b[-1,2])

    def test_decay(self):
        near=game('2026-04-14',y=None)
        far=game('2026-12-14',y=None)
        _,info=dynamic([game(),near,far],{})
        self.assertGreater(info[near[:4]]['attack'][0],info[far[:4]]['attack'][0])

    def test_invalid_transition(self):
        with self.assertRaises(ValueError):
            dynamic([game(y=(1,1,2,0,3,2))],{})

    def test_joint(self):
        z=np.arange(1.,10.)[None,:]/45.
        p=distribution(z)
        np.testing.assert_allclose(p['1X2'][0],np.array([12,15,18])/45)
        np.testing.assert_allclose(p['HT'][0],np.array([6,15,24])/45)

    def test_month_cutoff(self):
        keys=[('2026-09-01','E0'),('2026-09-21','E0'),('2026-10-01','E0'),('2026-10-01','E1')]
        p=np.full((4,9),1/9.)
        a,n=monthly(keys,p,np.array([3,3,0,1]),np.zeros(4,bool))
        np.testing.assert_allclose(a[[0,1,3]],p[[0,1,3]])
        self.assertGreater(a[2,3],p[2,3])
        self.assertEqual(n,{'E0':2,'E1':0})
        np.testing.assert_allclose(a.sum(1),1)

    def test_month_order(self):
        with self.assertRaises(ValueError):
            monthly([('2026-11','A'),('2026-10','A')],np.full((2,9),1/9),np.array([1,2]),np.zeros(2,bool))

    def test_future_not_counted(self):
        keys=[('2026-09','E0'),('2026-10','E0')]
        _,n=monthly(keys,np.full((2,9),1/9),np.array([-1,-1]),np.ones(2,bool))
        self.assertEqual(n['E0'],0)

    def test_holdout_not_used_for_weights(self):
        a=np.full((12,9),1./9)
        b=np.tile([.6]+[.05]*8,(12,1))
        y={k:np.zeros(12,int) for k in MARKETS}
        def run():
            return select(a,b,y,np.arange(12)<5,(np.arange(12)>=5)&(np.arange(12)<10))[1]
        s=run()
        for k in y:y[k][-2:]=2
        self.assertEqual(s,run())
        self.assertEqual(s['weight'],1.)
        y['HT'][5:10]=2
        self.assertEqual(run()['weight'],0.)

    def test_consensus(self):
        old=np.array([1,0,0,1])
        last=np.array([1,1,0,1])
        current=np.array([1,0,2,1])
        same,pick=consensus('1X2',old,last,old,current,np.array([.8,.9,.8,.3]),.5,False)
        self.assertEqual(same.tolist(),[True,False,True,True])
        self.assertEqual(pick.tolist(),[True,False,False,False])
        self.assertFalse(consensus('1X2',old,old,old,old,np.ones(4),.5,True)[1].any())

    def test_conflict_excluded(self):
        k=('2026-12-12','E0','A','B')
        a,n=active_archive('HT',list('1X2'),[k],np.array([0]),np.array([True]),np.array([False]),
                            {k:{'results':{'HTFT':'X/1'}}})
        self.assertEqual((n,a[0]),(1,-1))

    def test_missing_active_forecast(self):
        with self.assertRaises(ValueError):
            active_archive('HT',list('1X2'),[('a',)],np.array([-1]),np.array([False]),np.array([True]),{})

    def test_same_subset(self):
        summary1=summary(np.array([1,0,2]),np.array([False,True,True]),a=np.array([0,0,1]),b=np.array([1,0,2]))
        self.assertEqual(summary1,dict(n=2,a=1,b=2))

    def test_invalid_agreement(self):
        m=markets()
        m['HT']['rc17']='X'
        with self.assertRaises(ValueError):d.integrity(m)

    def test_invalid_probability(self):
        m=markets()
        m['HTFT']['q']['2/2']=float('nan')
        with self.assertRaises(ValueError):d.integrity(m)

    def test_no_overwrite(self):
        row=dict(fixture=dict(date='2027-01-02',time='17:00',league_code='E0',home='A',away='B'),
                 parent_time='2027-01-02T14:00:00+03:00',markets=markets())
        with TemporaryDirectory() as tmp,patch.object(d,'ARCH',Path(tmp)):
            for hr,ok in [(17,False),(13,False),(15,True),(16,False)]:
                self.assertEqual(d.save(row,datetime(2027,1,2,hr,tzinfo=d.TR)),ok)

    def test_rolling(self):
        x=dict(captured='01',markets=markets())
        self.assertFalse(d.rolling([x]*29)['HTFT']['blocked'])
        self.assertTrue(d.rolling([x]*30)['HTFT']['blocked'])

    def test_live_pas(self):
        c=Counter()
        m=markets()['HT']
        m['pick']=None
        d.tally(c,m,'1')
        self.assertEqual((c['n'],c['top'],c['selected'],c['same_top']),(1,1,0,0))

if __name__=='__main__':
    unittest.main()
