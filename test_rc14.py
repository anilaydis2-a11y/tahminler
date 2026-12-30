import unittest,json
from tempfile import TemporaryDirectory
from pathlib import Path
from contextlib import chdir
from datetime import datetime,timedelta
from collections import defaultdict
from unittest.mock import patch
import numpy as np
from rc5_data import TR
from rc5_daily import fixture_key
from rc4_daily import LABELS
from rc6_daily import digest,kickoff
from rc13_daily import policy_id
import rc14_results as repairs
import rc14_model as model
import rc14_daily as rc
import rc14_sources as src
from rc14_gate import pending_counts
import piyasa

T=datetime(2026,12,30,11,tzinfo=TR)
F=dict(date='2026-12-30',league_code='E0',home='Hull',away='Leeds',time='22:30')
K=fixture_key(F)
Q={m:{k:1/len(labels) for k in labels} for m,labels in LABELS.items()}

def put(p,d):
    p=Path(p)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(d))

class Archive(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        rc.ARCH.mkdir()
        self.match=dict(key=K,p=Q,cap=T.isoformat(),results={})
        self.record=dict(fixture=F,package3=Q,q=Q,protocol='p')
    def test_float_identity(self):
        def id_(cut,enabled=True):
            return policy_id('p',{'source':'a'},{'1X2':dict(cut=cut,enabled=enabled,model='m')},'m')
        self.assertEqual(id_(.6690488),id_(.6690489))
        self.assertNotEqual(id_(.6690488),id_(.6690488,False))
    def test_first_capture(self):
        self.assertTrue(rc.capture(self.record,self.match,T))
        self.assertFalse(rc.capture(self.record,self.match,T+timedelta(hours=1)))
    def test_late(self):
        self.assertFalse(rc.capture(self.record,self.match,kickoff(K)))
        self.assertFalse(rc.capture(self.record,self.match,T-timedelta(minutes=1)))
    def test_bad_prob(self):
        with self.assertRaises(ValueError):
            rc.capture(dict(self.record,q={**Q,'1X2':{'1':1.,'X':0.,'2':0.}}),self.match,T)
    def test_tamper(self):
        rc.capture(self.record,self.match,T)
        path=next(rc.ARCH.glob('*.json'))
        put(path,{**json.loads(path.read_text()),'protocol':'x'})
        with self.assertRaises(ValueError):
            rc.audit({},T,'p','p')
    def test_gate(self):
        put('rc10_shadow/'+digest(K)+'.json',self.record)
        self.assertEqual(pending_counts({K[:4]:self.match},T,'p'),(9,0))
        self.assertEqual(pending_counts({K[:4]:self.match},kickoff(K)+timedelta(hours=4),'p'),(0,9))
    def test_published_only(self):
        version='v4-package3-integrated-production'
        put('docs/production4-status.json',dict(date=K[0],model=version,published=1,candidates=2,skipped=[[['E0','A','B'],'started']]))
        put('docs/fixture-publication.json',dict(date=K[0],matches=[K[1:4],['E0','A','B']]))
        put('production4_archive/'+K[0]+'.json',{'|'.join(K[1:4]):dict(model_version=version,fixture=F,captured_at=T.isoformat())})
        self.assertEqual(piyasa.published(T),[F])
        with self.assertRaises(ValueError):
            piyasa.published(T+timedelta(days=1))
    def test_corner_idempotent(self):
        f=dict(F,date=repairs.DAY)
        row=dict(key='E0|2026-12-29|Hull|Leeds',fixture=f,status='finished',match_id='m_0lC93S',score=[0,5],corners=None)
        path=Path('results/2026-12-29.json')
        put(path,dict(date=repairs.DAY,rows=[row]))
        repairs.repair()
        saved=path.read_bytes()
        self.assertEqual(json.loads(saved)['rows'][0]['corners'],[2,7])
        repairs.repair()
        self.assertEqual(saved,path.read_bytes())
        for change in (dict(corners=[1,2]),dict(score=[1,1]),dict(match_id='different')):
            put(path,dict(date=repairs.DAY,rows=[dict(row,**change)]))
            old=path.read_bytes()
            repairs.repair()
            self.assertEqual(path.read_bytes(),old)

class Experiment(unittest.TestCase):
    def test_pooled_unseen(self):
        p=np.array([[.2,.8],[.4,.6]])
        v=model.calibrate(p,np.array([0,1]),np.array(['A','B']),np.array([True,False]))
        np.testing.assert_allclose(v[1],p[1])
    def test_reject_on_confirmation(self):
        p=np.full((4,2),.5)
        v=np.array([[.8,.2]]*4)
        out,info=model.mix(p,{'trial':v},np.array([0,0,1,1]),np.array([0,1]),np.array([2,3]))
        self.assertEqual(info['model'],'RC12')
    def test_empty_selection(self):
        q={'1X2':Q['1X2']}
        rules={'1X2':dict(enabled=False)}
        self.assertFalse(model.pick(q,rules)['1X2']['listed'])
    def test_single_pick(self):
        rules={m:dict(enabled=True,cut=.1,base=.2,confirm={'lower':.6}) for m in Q}
        self.assertEqual(sum(v['listed'] for v in model.pick(Q,rules).values()),1)
        self.assertFalse(any(v['listed'] for v in model.pick(Q,rules,set(Q)).values()))
    def test_direction(self):
        p=np.tile([.7,.3],(300,1))
        m=np.arange(300)
        d=model.selection(p,m%2,m<100,(m>=100)&(m<200),m>=200)
        self.assertFalse(d['enabled'])
    def test_day_block(self):
        rows=[(*K[:4],'2627',(1,1,0,0,1,1)),(*K[:4],'2627',None)]
        np.testing.assert_array_equal(*model.workload(rows))
    def test_review(self):
        obs=defaultdict(list)
        obs['1X2']=[dict(day='2026-12-28',truth='1',model=Q['1X2'],base=Q['1X2'],choice={'listed':True},odds=None)]
        self.assertFalse(rc.evaluate(obs,'2026-12-30',0)[0]['1X2']['review'])
    def test_context(self):
        x=dict(F,observed_at=T.isoformat(),kind='xg',source='https://example.org/data',home_xg=1.1,away_xg=.8)
        self.assertEqual(src.auxiliary(F,T,[x])['xg'],[1.1,.8])
        for v in [dict(home_xg='nan'),dict(source=''),dict(observed_at=kickoff(K).isoformat())]:
            self.assertIsNone(src.auxiliary(F,T,[dict(x,**v)])['xg'])
    def test_demand(self):
        x=dict(site='s',market='Maç sonucu',unit='sıra',option='2',value=2,observed=T.isoformat())
        out=src.demand(dict(rows=[x,dict(x,option='X',value=1)]),T,kickoff(K),'X')
        self.assertTrue(out[0]['same'])
        self.assertFalse(src.demand(dict(rows=[x,dict(x,option='1')]),T,kickoff(K),'1'))
