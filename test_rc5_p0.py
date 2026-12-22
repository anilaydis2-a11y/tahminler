import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch

import numpy as np
import rc5_daily as run
from rc5_data import features,TR
from rc5_engine import (independent,ft,dc,tilt,LOW,OUT,joint,corner_over,reconcile,
                        markets,actual,validate,learn_rho,Engine)


class History(unittest.TestCase):
    games = [("2026-12-18","E0","A","B","2627",(2,1,0,1,4,6)),
             ("2026-12-18","E0","C","D","2627",(0,1,0,0,3,4)),
             ("2026-12-19","E0","A","D","2627",(2,2,1,0,7,4))]

    def test_same_day_unseen(self):
        rows = self.games.copy()
        rows[0] = (*rows[0][:5],(7,1,3,0,10,9))
        _,x,d = features(self.games,[])
        _,z,e = features(rows,[])
        np.testing.assert_array_equal(x[:2],z[:2])
        np.testing.assert_array_equal(d[:2],e[:2])
        self.assertFalse(np.allclose(x[2],z[2]))

    def test_future_unseen(self):
        _,x,d = features(self.games,[])
        _,a,b = features(self.games[:2],[])
        np.testing.assert_array_equal(x[:2],a)
        np.testing.assert_array_equal(d[:2],b)

    def test_time_order(self):
        np.testing.assert_array_equal(features(self.games,[])[1],features(self.games[::-1],[])[1])

    def test_team_dispersion(self):
        _,_,d = features(self.games,[])
        self.assertTrue(np.all((d>=0)&(d<=.25)))
        self.assertNotEqual(d[2],d[1])


class Models(unittest.TestCase):
    def setUp(self):
        self.h = np.array([1.,.4,3.8])
        self.a = np.array([1.,3.,3.8])
        self.g = independent(self.h,self.a)
        self.c = corner_over(np.array([8.,10.,12.]),np.array([0.,.05,.2]))

    def test_dc_zero(self):
        np.testing.assert_allclose(dc(self.g,self.h,self.a,0),self.g,atol=1e-12)

    def test_dc_sign_and_margins(self):
        z = dc(self.g,self.h,self.a,-.1)
        self.assertTrue((ft(z)[:,1]>ft(self.g)[:,1]).all())
        for i in (1,2):
            np.testing.assert_allclose(z.sum(i),self.g.sum(i),atol=1e-12)
        self.assertGreaterEqual(dc(self.g,self.h,self.a,.06).min(),0)

    def test_rho_estimate(self):
        self.assertLess(learn_rho(self.h,self.a,np.zeros(3),np.zeros(3)),0)

    def test_draw_classifier_integration(self):
        p = np.array([.1,.3,.6])
        z = tilt(self.g,OUT==1,p,1.)
        np.testing.assert_allclose(ft(z)[:,1],p)

    def test_low_goals(self):
        p = np.array([.15,.3,.5])
        z = tilt(self.g,LOW,p,1.)
        np.testing.assert_allclose(z[:,LOW].sum(1),p)
        np.testing.assert_allclose(z.sum((1,2)),1)

    def test_conditional_halves(self):
        ht = np.zeros_like(self.g)
        ht[0,1,0],ht[1,0,0],ht[2,0,1] = 1,1,1
        rem = [np.zeros_like(ht) for _ in range(3)]
        rem[0][:,0,2],rem[1][:,0,0],rem[2][:,2,0] = 1,1,1
        q = joint(ht,rem)
        self.assertEqual(q.reshape(3,9).argmax(1).tolist(),[2,4,6])
        np.testing.assert_allclose(q.sum((1,2)),1)

    def test_htft_and_market_coherence(self):
        j = joint(self.g,[self.g]*3)
        a = reconcile(j,ft(self.g))
        q = markets(self.g,a,self.c)
        self.assertEqual(q["HTFT"].shape,(3,9))
        np.testing.assert_allclose(a.reshape(3,3,3).sum(1),q["1X2"])
        q["HTFT"] = a[:,::-1]
        with self.assertRaises(ValueError):
            validate(q)

    def test_nine_class_temperature(self):
        src = dict(conditional=joint(self.g,[self.g]*3),nine=np.full((3,3,3),1/9))
        for w in (0.,.5,1.):
            j = Engine.htft(src,ft(self.g),w,1.15)
            np.testing.assert_allclose(j.reshape(-1,3,3).sum(1),ft(self.g))

    def test_corner_variance(self):
        p = corner_over(np.full(2,10.),np.array([0,.2]))
        self.assertTrue((np.diff(p,axis=1)<0).all())
        self.assertFalse(np.allclose(p[0],p[1]))

    def test_actuals(self):
        y = actual(np.array([[2,2,0,1,4,6]]))
        self.assertEqual((y['HTFT'][0],y['1X2'][0],y['CORNER 9.5'][0],y['CORNER 10.5'][0]),(7,1,1,0))

    def test_interval(self):
        self.assertEqual(run.interval([1.],["2026-12-20"]),(None,None))


class Capture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.item = dict(fixture=dict(date="2026-12-22",time="20:00",league_code="E0",home="Home",away="Away"),
                         league="Test",model_version="synthetic",captured_at="2026-12-22T09:00:00+03:00",
                         prediction={"1x2":{"1":.5,"X":.3,"2":.2},"htft":{k:1/9 for k in run.HT},
                            "btts":{"yes":.5,"no":.5},"ou":{s:{"over":.5,"under":.5} for s in ("1.5","2.5","3.5")},
                            "corners":{k+"_"+n:.5 for k in ("under","over") for n in ("8_5","9_5","10_5")}})
        self.q = run.distributions(self.item["prediction"])
        f = self.item["fixture"]
        self.kick = datetime.fromisoformat(f["date"]+"T"+f["time"]).replace(tzinfo=TR)
        self.now = datetime.fromisoformat(self.item["captured_at"])

    def test_no_late_capture(self):
        with patch.object(run,"ARCH",self.path):
            self.assertFalse(run.commit_prediction(self.item,self.q,"abc","123",self.kick))
        self.assertEqual(list(self.path.iterdir()),[])

    def test_immutable_and_pairing(self):
        (self.path/"docs").mkdir()
        with patch.object(run,"ARCH",self.path),patch.object(run,"DOC",self.path/"docs"):
            self.assertTrue(run.commit_prediction(self.item,self.q,"abc","123",self.now))
            p, = self.path.glob("*.json")
            digest = run.sha(p)
            self.assertFalse(run.commit_prediction(self.item,self.q,"abc","456",self.now))
            self.assertEqual(digest,run.sha(p))
            f = self.item["fixture"]
            r = dict(date=f["date"],time=f["time"],home=f["home"],away=f["away"],league=self.item["league"],
                     captured_at=self.item["captured_at"],market="1X2",version=self.item["model_version"],
                     status="Yanlış",prediction="1",probability=self.q["1X2"]["1"],actual="X")
            run.dump(self.path/"docs"/"live-audit.json",dict(details=[r]))
            _,pairs,c = run.live_report(f["date"],"abc")
            self.assertEqual(c["unmatched"],8)
            self.assertEqual(len(pairs),2)
            self.assertEqual(pairs[0]["package3"],pairs[0]["rc5"])
            self.assertEqual(run.live_report(f["date"],"different")[1],[])


if __name__=="__main__":
    unittest.main()
