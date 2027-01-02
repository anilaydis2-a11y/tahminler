import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,date
from collections import Counter
import numpy as np
from rc20_model import check_windows,choose,route,limits,experts,distribution,MARKETS
from rc20_eval import signals
from rc3_fixtures import compare
from fixture_engine import merge,LEAGUES
import rc20_daily as d

def markets():
    out={}
    for m,labels in MARKETS.items():
        t=labels[0]
        q=dict.fromkeys(labels,1./len(labels))
        out[m]=dict(q=q,top=t,rc17=t,rc18=t,rc19=t,package3=t,threshold=.1,validation_block=False,
              recent_block=False,votes=3,needed=3,candidate=t,pick=t,signals=[],expert=q if m=='HTFT' else {'X':q['X']})
    return out

class Fixtures(unittest.TestCase):
    def setUp(self):
        self.pairs=[('F1','Monaco','Nice','AS Monaco','Nice'),('F1','Lorient','Auxerre','Lorient','AJ Auxerre'),
            ('F1','Troyes','Rennes','Troyes','Stade Rennais'),('F2','Dijon','Nantes','Dijon FCO','Nantes'),
            ('F2','Rodez','Red Star','Rodez Aveyron','Red Star FC 93'),('I1','Roma','Frosinone','AS Roma','Frosinone'),
            ('I1','Monza','Milan','Monza','AC Milan'),('SP1','Espanol','Barcelona','Espanyol','Barcelona'),
            ('SP1','Sociedad','Osasuna','Real Sociedad','Osasuna'),('SP1','Vallecano','Ath Madrid','Rayo Vallecano','Atlético Madrid'),
            ('SP2','Eibar','Sociedad B','Eibar','Real Sociedad II'),('SP2','Girona','Sabadell','Girona','CD Sabadell'),
            ('SP2','Valladolid','Burgos','Real Valladolid','Burgos')]
        self.local=[(l,h,a,'16:00') for l,h,a,_,_ in self.pairs]
        self.external=[(l,h,a,'16:00') for l,_,_,h,a in self.pairs]

    def test_aliases(self):
        self.assertEqual(compare(self.local,self.external,[])['matched'],13)

    def test_kickoff(self):
        self.assertEqual(compare(self.local[:1],[(*self.external[0][:3],'17:00')],[])['rows'][0]['state'],'time_conflict')

    def test_reserves(self):
        self.assertFalse(compare([('SP2','Eibar','Real Sociedad','16:00')],[self.external[10]],[])['matched'])

    def test_duplicates(self):
        self.assertFalse(compare(self.local[:1],self.external[:1]*2,[])['all_agree'])

    def test_scope(self):
        self.assertFalse(compare([('E0',*self.local[0][1:])],[('E0',*self.external[0][1:])],[])['all_agree'])

    def test_pitch_api(self):
        for l,h,a,u,v in [*self.pairs[7:10],self.pairs[-1]]:
            raw=dict(league=dict(id=LEAGUES[l]),time_utc='2027-01-02T13:00:00Z',status='not_started',
                     home_team=dict(name=u),away_team=dict(name='Burgos CF' if v=='Burgos' else v))
            rows,errors=merge(l,[dict(season='2627',home=h,away=a)],[],[raw],date(2027,1,2))
            self.assertFalse(errors)
            self.assertEqual((rows[0]['home'],rows[0]['away']),(h,a))

class Decisions(unittest.TestCase):
    def setUp(self):
        self.i=np.arange(200)
        self.fit=self.i<100
        self.check=(self.i>=100)&(self.i<160)
        self.base=np.full((200,9),1./9)
        self.trial=np.tile([.6]+[.05]*8,(200,1))
        self.pool={'RC19':distribution(self.base),'test':distribution(self.trial)}
        self.y={m:np.zeros(200,int) for m in MARKETS}

    def test_good_league(self):
        q,r=route(self.pool,np.array(['E0']*200),self.y,self.fit,self.check)
        self.assertEqual(r['E0']['source'],'test')
        self.assertAlmostEqual(r['E0']['weight'],.5)
        np.testing.assert_allclose(q['HTFT'].reshape(-1,3,3).sum(1),q['1X2'])
        np.testing.assert_allclose(q['HTFT'].reshape(-1,3,3).sum(2),q['HT'])

    def test_small_league(self):
        self.assertEqual(choose(self.pool,self.y,self.i<15,self.check)['source'],'RC19')

    def test_veto(self):
        self.y['HTFT'][self.check]=7
        self.assertEqual(choose(self.pool,self.y,self.fit,self.check)['source'],'RC19')

    def test_test_labels_ignored(self):
        before=choose(self.pool,self.y,self.fit,self.check)
        self.y['HTFT'][160:]=8
        self.assertEqual(before,choose(self.pool,self.y,self.fit,self.check))

    def test_invalid_periods(self):
        with self.assertRaises(ValueError):
            check_windows([('a',),('b',),('c',),('d',)],np.eye(4,dtype=bool))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            check_windows([('a',)]*5,np.eye(4,5,dtype=bool))

    def test_expert_fit_isolation(self):
        rng=np.random.default_rng(20)
        cal=self.fit
        p=rng.dirichlet(np.ones(9),200)
        pools={k:distribution(p) for k in ['Skor','Tekil','Dengeli']}
        y={'HTFT':self.i%9,'1X2':self.i%3}
        x,g=experts(pools,p,y,cal)
        y['HTFT'][~cal]=0
        y['1X2'][~cal]=1
        a,b=experts(pools,p,y,cal)
        np.testing.assert_allclose(x,a)
        np.testing.assert_allclose(g,b)
        np.testing.assert_allclose(g.sum(1),1.)
        self.assertEqual(g.shape,(200,9))

    def test_votes(self):
        old=np.zeros(200,int)
        votes,c,r=limits(self.pool['test']['1X2'],old,np.array(['E0']*200),self.fit,self.check,old,old,old)
        self.assertTrue((votes==3).all())
        self.assertEqual(r['needed'],3)

    def test_confidence_penalty(self):
        p=self.pool['test']['1X2']
        z=np.full(200,2)
        _,c,r=limits(p,z,np.array(['E0']*200),self.fit,self.check,z,z,z)
        self.assertGreater(c[0],r['base'])

    def test_no_signal_without_evidence(self):
        flags,stats=signals('HTFT',self.trial,self.y['HTFT'],self.fit,self.check,self.i>=160)
        self.assertFalse(flags.any())
        self.assertEqual(len(stats),9)

    def test_integrity(self):
        d.integrity(markets())
        for field,value in [('votes',2),('package3','X'),('validation_block',True),('recent_block',True)]:
            obj=markets()
            obj['1X2'][field]=value
            with self.assertRaises(ValueError):d.integrity(obj)

    def test_invalid_expert(self):
        obj=markets()
        obj['HT']['expert']['X']=float('nan')
        with self.assertRaises(ValueError):d.integrity(obj)

    def test_lock(self):
        row=dict(fixture=dict(date='2027-01-02',time='17:00',league_code='E0',home='A',away='B'),
                 parent_time='2027-01-02T14:00:00+03:00',markets=markets())
        with TemporaryDirectory() as tmp,patch.object(d,'ARCH',Path(tmp)):
            for hr,ok in [(17,False),(13,False),(15,True),(16,False)]:
                self.assertEqual(d.save(row,datetime(2027,1,2,hr,tzinfo=d.TR)),ok)

    def test_rolling(self):
        row=dict(captured='01',markets=markets())
        self.assertFalse(d.rolling([row]*29)['HTFT']['blocked'])
        self.assertTrue(d.rolling([row]*30)['HTFT']['blocked'])

    def test_live_subset(self):
        c=Counter()
        x=markets()['HT']
        x['pick']=None
        x['signals']=['X']
        d.tally(c,x,'X')
        d.tally(c,markets()['HT'],'1')
        self.assertEqual((c['n'],c['selected'],c['same_rc19'],c['hit_X']),(2,1,1,1))

    def test_stale_fixture_report(self):
        with patch.object(d,'read',side_effect=[{},dict(date='2027-01-01')]):
            self.assertIsNone(d.fixture_status('2027-01-02'))

if __name__=='__main__':
    unittest.main()
