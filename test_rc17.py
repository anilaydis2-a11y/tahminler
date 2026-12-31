import unittest
from unittest.mock import patch
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import numpy as np
import rc17_daily as daily
from rc17_model import MARKETS,rolling,align,experts
from rc17_policy import threshold,macro,confusion,rules_for,decisions,describe

def example():
    out={}
    for m,labels in MARKETS.items():
        p=dict.fromkeys(labels,1/len(labels))
        out[m]=dict(q=p,signal_p=p.copy(),top=labels[0],alt=labels[1],alerts=labels[:2],
                    pick=labels[0],score_top=labels[0],candidate=labels[0])
    return out

class TestRC17(unittest.TestCase):
    def setUp(self):
        self.rng=np.random.default_rng(17)
        self.fit=np.arange(1200)<600
        self.check=(np.arange(1200)>=600)&(np.arange(1200)<1000)
        self.v=self.rng.random(1200)

    def test_both_margins(self):
        a=self.rng.dirichlet(np.ones(3),20)
        b=a[:,::-1]
        joint=align(self.rng.random((20,9)),a,b).reshape(-1,3,3)
        np.testing.assert_allclose(joint.sum(2),a,atol=1e-8)
        np.testing.assert_allclose(joint.sum(1),b,atol=1e-8)

    def test_predictions_for_unplayed(self):
        rows=[('2026-01-01','E0','A','B','2526',None)]*2
        a=rolling(rows)
        np.testing.assert_array_equal(a[0],a[1])

    def test_no_same_day_leak(self):
        row=('2026-01-01','E0','A','B','2526',(3,1,1,1))
        x=rolling([row,row,('2026-01-02',*row[1:])])
        np.testing.assert_array_equal(x[0],x[1])
        self.assertFalse(np.allclose(x[1],x[2]))

    def test_nine_outputs(self):
        n=np.arange(1200)%9
        y={'1X2':n%3,'HT':n//3,'HTFT':n}
        for flag in (False,True):
            z=experts(self.rng.normal(size=(1200,5)),y,self.fit,self.check,flag)
            self.assertEqual(z['HTFT'].shape,(600,9))
            for p in z.values():
                np.testing.assert_allclose(p.sum(1),1.)

    def test_threshold(self):
        self.assertTrue(threshold(self.v,self.v>.7,self.fit,self.check)['enabled'])

    def test_unproven_threshold(self):
        self.assertFalse(threshold(self.v,(self.v>.7)&self.fit,self.fit,self.check)['enabled'])

    def test_future_ignored(self):
        p=self.rng.dirichlet(np.ones(3),1200)
        y=p.argmax(1)
        def choose():
            return rules_for('HT',p,y,self.fit,self.check,{'Skor':{'HT':p}})[0]
        r=choose()
        y[1000:]=(y[1000:]+1)%3
        self.assertEqual(r,choose())

    def test_missing_class(self):
        self.assertAlmostEqual(macro(confusion(np.array([0,1]),np.array([0,1]),3)),2/3)

    def test_multiple_alerts_one_choice(self):
        p=np.array([[.5,.3,.2]])
        rule=dict(balance=dict(prior=[1,1,1],power=0,passed=False),
                  cuts={k:dict(enabled=True,cut=.25) for k in '1X2'},blocked=False)
        z=describe('1X2',p,np.array([1]),rule,np.array([True]),p)
        self.assertEqual(z['directions']['1']['alert']['false'],1)
        self.assertEqual(z['directions']['X']['alert']['hits'],1)
        self.assertEqual((z['picked'],z['correct']),(1,0))
        rule['blocked']=True
        self.assertEqual(decisions(p,rule,'1X2',p)[2][0],-1)

    def test_guard(self):
        row=dict(markets=example(),captured='2026-01-01')
        self.assertFalse(daily.rolling_blocks([row]*29))
        self.assertEqual(set(daily.rolling_blocks([row]*30)),set(MARKETS))

    def test_invalid_joint(self):
        obj=example()
        obj['HTFT']['q'].update({'1/1':2/9,'X/1':0})
        with self.assertRaises(ValueError):
            daily.integrity(obj)

    def test_nonfinite(self):
        obj=example()
        obj['HT']['signal_p']['1']=float('nan')
        with self.assertRaises(ValueError):
            daily.integrity(obj)

    def test_alert_required(self):
        obj=example()
        obj['HT']['alerts']=[]
        with self.assertRaises(ValueError):
            daily.integrity(obj)

    def test_lock(self):
        row=dict(fixture=dict(date='2026-01-01',league_code='E0',time='17:00',home='A',away='B'),
                 markets=example(),parent_time='2026-01-01T14:00:00+03:00')
        with TemporaryDirectory() as folder,patch.object(daily,'ARCH',Path(folder)):
            for hr,ok in [(13,False),(17,False),(15,True),(16,False)]:
                self.assertEqual(daily.save(row,datetime(2026,1,1,hr,tzinfo=daily.TR)),ok)

    def test_half_time_reference(self):
        x=example()['HTFT']['q']
        x['X/1']+=.03
        x['1/1']-=.03
        self.assertEqual(daily.prediction({'HTFT':x},'HT'),'X')

    def test_live_pas(self):
        v=example()['HT']
        v['pick']=None
        c=Counter()
        by={k:Counter() for k in '1X2'}
        daily.tally(c,by,v,'X','X','X')
        self.assertEqual((c['rc16'],c['same16'],c['selected']),(1,0,0))
        self.assertEqual((by['X']['alert_hits'],by['1']['alert_hits']),(1,0))

if __name__=='__main__':
    unittest.main()
