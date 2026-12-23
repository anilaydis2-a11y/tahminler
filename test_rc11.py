"""Offline RC11 regression and archival contracts."""
import unittest
from contextlib import chdir
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import rc11_daily as app
from rc4_daily import LABELS
from rc5_engine import independent,binary
from rc11_model import profiles,biv,corners,aligned,coherent,combine
from rc11_metrics import ranked,evidence,select,delta,summarize,compare,empty,live
from rc11_page import chart,table


class Model(unittest.TestCase):
    def setUp(self):
        self.h=np.array([1.1,1.7])
        self.a=np.array([1.2,.8])
        self.r=("2026-01-01","D1","A","B","2526",(3,1,1,1,6,2))
        self.q={m:np.full((2,len(ls)),1/len(ls)) for m,ls in LABELS.items()}

    def test_zero_shared(self):
        np.testing.assert_allclose(biv(self.h,self.a,np.zeros(2)),independent(self.h,self.a))

    def test_positive_shared(self):
        p=biv(self.h,self.a,np.array([.1,.1]))
        np.testing.assert_allclose(p.sum((1,2)),1)
        self.assertTrue((p[:,0,0]>independent(self.h,self.a)[:,0,0]).all())

    def test_bad_shared(self):
        with self.assertRaises(ValueError):
            biv(self.h,self.a,self.h)

    def test_nb_lines(self):
        q=corners(self.h*4,self.a*4,[.1,.2])
        self.assertTrue((np.diff(q,axis=1)<0).all())
        self.assertTrue(((q>0)&(q<1)).all())

    def test_nb_bad(self):
        with self.assertRaises(ValueError):
            corners(-self.h,self.a,[.2,.2])

    def test_day_block(self):
        x=profiles([self.r,self.r,("2026-01-02",*self.r[1:])],{})
        np.testing.assert_allclose(x[0],x[1])
        self.assertFalse(np.allclose(x[0],x[2]))

    def test_time_order(self):
        with self.assertRaises(ValueError):
            profiles([self.r,("2025-01-01",*self.r[1:])],{})

    def test_no_current_shots(self):
        a=profiles([self.r],{})
        np.testing.assert_allclose(a,profiles([self.r],{self.r[:4]:(20,0,15,0)}))

    def test_align(self):
        f=np.array([[.2,.5,.3],[.6,.1,.3]])
        np.testing.assert_allclose(aligned(self.q["HTFT"],f).reshape(-1,3,3).sum(1),f)

    def test_bounds(self):
        self.q["OU 1.5"]=binary(np.array([.1,.2]))
        self.q["CORNER 8.5"]=binary(np.array([.3,.2]))
        q=coherent(self.q)
        self.assertLessEqual(q["BTTS"][1,1],.2)
        self.assertLessEqual(q["CORNER 10.5"][0,1],.3)

    def test_rejected(self):
        c=dict(self.q)
        c["1X2"]=np.array([[.1,.2,.7],[.4,.3,.3]])
        r=combine(self.q,c,{"1X2":0.})
        np.testing.assert_allclose(r["1X2"],self.q["1X2"])

    def test_ranking_ties(self):
        self.assertEqual(ranked(np.array([.5,.7,.7]),2).tolist(),[1,2])

    def test_invalid_budget(self):
        with self.assertRaises(ValueError):
            ranked(np.array([.5]),2)

    def test_single_direction(self):
        p=np.tile([.1,.9],(50,1))
        self.assertFalse(evidence(p,np.ones(50),p[:,::-1],0,.2)["ok"])

    def test_insufficient_support(self):
        p=np.tile([.2,.8],(8,1))
        self.assertFalse(evidence(p,np.ones(8),p[:,::-1],0,.2)["ok"])

    def test_pas(self):
        a=select(self.q["1X2"],dict(enabled=False,cut=None))
        self.assertEqual(a.tolist(),[-1,-1])
        self.assertIsNone(summarize(a,np.array([0,0]))["accuracy"])

    def test_paired(self):
        v=delta(np.array([0,1,0,0]),np.array([1,0,0,2]),np.array([1,1,0,2]))
        self.assertEqual((v["won"],v["lost"],v["changed"],v["net"]),(2,1,3,1))

    def test_equal_lists(self):
        out=empty()
        p={tag:np.array([[.9,.1],[.2,.8],[.6,.4]]) for tag in ("RC9","RC10","RC11")}
        picks=dict(RC9=np.array([0,-1,-1]),RC10=np.array([-1,1,0]),RC11=np.array([0,1,0]))
        compare(out,"BTTS",["2026-01-01"]*3,np.array(["D1"]*3),np.array([0,1,0]),p,picks,
                {"BTTS":dict(global_rate=[.5,.5],league={})})
        self.assertEqual([v["n"] for v in out["shared"] if v["mode"]=="Eşit sayı"],[1,1,1])
        self.assertFalse(any(v["n"] for v in out["shared"] if v["mode"]=="Ortak"))

    def test_empty(self):
        self.assertFalse(live([], {})["scores"])
        self.assertEqual(chart([],"HTFT"),"")

    def test_escape(self):
        self.assertNotIn("<script>",table("Takım",[["<script>"]]))


class Archive(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        ctx=chdir(temp.name)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        app.ARCH.mkdir()
        self.now=datetime.fromisoformat("2026-12-23T18:00:00+03:00")
        self.q={m:{k:1/len(ls) for k in ls} for m,ls in LABELS.items()}
        self.row=dict(fixture=dict(date="2026-12-23",league_code="E0",home="A",away="B",time="19:00"),
                      parent_time=self.now.isoformat(),q=self.q)

    def test_first_only(self):
        self.assertTrue(app.capture(self.row,self.now))
        self.assertFalse(app.capture(self.row,self.now))
        self.assertEqual(len(list(app.ARCH.glob("*.json"))),1)

    def test_kickoff(self):
        self.assertFalse(app.capture(self.row,self.now+timedelta(hours=1)))

    def test_before_parent(self):
        self.assertFalse(app.capture(self.row,self.now-timedelta(minutes=1)))

    def test_example(self):
        self.assertFalse(app.capture(dict(self.row,example=True),self.now))

    def test_marginals(self):
        self.q["1X2"]={"1":.5,"X":.2,"2":.3}
        with self.assertRaises(ValueError):
            app.capture(self.row,self.now)

    def test_invalid_goals(self):
        self.q["BTTS"]={"yes":.9,"no":.1}
        with self.assertRaises(ValueError):
            app.capture(self.row,self.now)
