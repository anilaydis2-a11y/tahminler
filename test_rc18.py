import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import rc18_daily as d
from rc18_eval import pairs,archive,evaluate
from rc18_model import MARKETS,calibrated,route,gate,reconcile,choose,switches,severe,monitor


def markets():
    out={}
    for m,labels in MARKETS.items():
        v=dict.fromkeys(labels,1./len(labels))
        out[m]=dict(q=v,signal_p=v.copy(),top=labels[0],decision=labels[1],baseline=labels[0],
                    proposal=labels[1],pick=labels[1],candidate=labels[1],alerts=[labels[1]])
    return out

class TestRC18(unittest.TestCase):
    def setUp(self):
        i=np.arange(1000)
        self.fit=i<500
        self.val=(i>=500)&(i<800)
        self.v=np.random.default_rng(18).uniform(.01,.99,1000)
        self.hit=self.v>.7

    def test_calibration(self):
        p,ab=calibrated(self.v,self.hit,self.fit)
        self.assertTrue(ab[0]>0 and np.all((p>0)&(p<1)))
        self.assertTrue(np.all(np.diff(p[np.argsort(self.v)])>=0))

    def test_reject_bad_validation(self):
        v=np.where(self.val,1-self.v,self.v)
        b=np.full(1000,.3)
        x,r=route(b,{'trial':v},self.hit,self.fit,self.val)
        self.assertEqual(r['source'],'RC17')
        np.testing.assert_array_equal(x,b)

    def test_threshold(self):
        self.assertTrue(gate(self.v,self.hit,self.fit,self.val)['enabled'])
        self.assertFalse(gate(self.v,self.hit&self.fit,self.fit,self.val)['enabled'])

    def test_margins(self):
        a=np.array([[.2,.3,.5]])
        base={'HT':a,'1X2':a[:,::-1],'HTFT':(a[:,:,None]*a[:,None,::-1]).reshape(1,9)}
        y={m:np.array([0]) for m in base}
        q,ok,_=reconcile(base,base,y,np.array([True]))
        self.assertTrue(ok)
        np.testing.assert_allclose(q['HTFT'].reshape(3,3).sum(1),a[0])
        np.testing.assert_allclose(q['HTFT'].reshape(3,3).sum(0),a[0,::-1])

    def test_joint_veto(self):
        p={k:np.full((4,len(labels)),1/len(labels)) for k,labels in MARKETS.items()}
        bad=dict(p,HT=np.tile([.03,.12,.85],(4,1)))
        q,ok,_=reconcile(bad,p,{k:np.zeros(4,int) for k in p},np.ones(4,bool))
        self.assertFalse(ok)
        self.assertIs(q,p)

    def test_draw_can_win(self):
        q=np.array([[.38,.35,.27]])
        decision,_=choose('1X2',q,np.array([[False,True,False]]),np.ones(3)/3,1.)
        self.assertEqual(decision[0],1)

    def test_no_signal(self):
        _,choice=choose('HT',np.array([[.38,.35,.27]]),np.zeros((1,3),bool),np.ones(3)/3,1.)
        self.assertEqual(choice[0],-1)

    def test_per_direction_switch(self):
        p=np.tile([.36,.34,.3],(1000,1))
        new=np.ones(1000,int)
        old=np.zeros(1000,int)
        for y,expected in [(new,1),(self.fit.astype(int),0)]:
            chosen,r=switches(new,old,p,y,self.fit,self.val,'1X2')
            self.assertEqual(chosen[-1],expected)
            self.assertEqual(r['X']['enabled'],bool(expected))

    def test_frozen_holdout(self):
        rng=np.random.default_rng(1)
        keys=[(str(i+1000),'E0','H','A') for i in range(1000)]
        y={m:rng.integers(len(k),size=1000) for m,k in MARKETS.items()}
        model={m:rng.dirichlet(np.ones(len(k)),size=1000) for m,k in MARKETS.items()}
        masks=[self.fit,self.val,np.arange(1000)>=800,np.arange(1000)>=999]
        masks[2][-1]=False
        def run():
            result,meta=evaluate(keys,{'Skor':model},y,masks)
            return result,meta['validation'],[(v['gates'],v['rule']) for v in meta['markets'].values()]
        initial=run()
        for k,vals in y.items():
            vals[800:]=(vals[800:]+1)%len(MARKETS[k])
        self.assertEqual(initial,run())

    def test_bad_order(self):
        with self.assertRaises(ValueError):
            evaluate([('a',),('b',),('c',)],{}, {},np.eye(4,3,dtype=bool)[[1,0,2,3]])

    def test_shared_sample(self):
        a=np.array([0,1,2,0])
        b=np.array([1,1,0,0])
        r=pairs(a,a,b,a,b,np.array([True,True,False,False]))
        self.assertEqual((r['n'],r['rc17'],r['rc18'],r['only17']),(2,2,1,1))

    def test_archive_conflict(self):
        k=('2026-12-10','E0','A','B')
        a=np.array([0])
        r=archive('1X2',[k],np.array([True]),a,a,a,a,{k:{'results':{'1X2':'X'}}})
        self.assertEqual((r['conflicts'],r['all']['n']),(1,0))

    def test_concentration(self):
        self.assertTrue(severe('HTFT',monitor('HTFT',[0]*15+[8]*12+[4]*3)))
        self.assertFalse(severe('HTFT',monitor('HTFT',[0]*29)))
        self.assertIn('X yok',monitor('HT',[0,2]*20)['warnings'])

    def test_rolling_recovery(self):
        row={'captured':'01','markets':markets()}
        row['markets']['HTFT']['candidate']='1/1'
        self.assertTrue(d.rolling([row]*30)['HTFT']['blocked'])
        newer={'captured':'02','markets':markets()}
        self.assertFalse(d.rolling([row]*60+[newer]*30)['HTFT']['blocked'])

    def test_lock(self):
        row=dict(fixture=dict(date='2026-12-30',time='17:00',league_code='E0',home='A',away='B'),
                 parent_time='2026-12-30T14:00:00+03:00',markets=markets())
        with TemporaryDirectory() as tmp,patch.object(d,'ARCH',Path(tmp)):
            for hr,ok in [(17,False),(13,False),(15,True),(16,False)]:
                self.assertEqual(d.save(row,datetime(2026,12,30,hr,tzinfo=d.TR)),ok)

    def test_inconsistent(self):
        r=markets()
        r['HT']['q'].update({'1':.5,'X':.3,'2':.2})
        with self.assertRaises(ValueError):
            d.integrity(r)

    def test_invalid_pick(self):
        r=markets()
        r['HT']['pick']='2'
        with self.assertRaises(ValueError):
            d.integrity(r)

    def test_live(self):
        counts=Counter()
        d.tally(counts,{'pick':None,'decision':'X','top':'1'},'X',{'top':'X','pick':'X'},'X')
        d.tally(counts,{'pick':'2','decision':'2','top':'1'},'2',{'top':'1','pick':'1'},'2')
        self.assertEqual((counts['selected'],counts['same_rc17'],counts['same_package3'],counts['common18']),(1,0,1,1))

if __name__=='__main__':
    unittest.main()
