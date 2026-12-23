"""RC10 offline contracts. No external calls or production mutations."""
import unittest
from contextlib import chdir
from datetime import datetime,timedelta,date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import rc10_daily as app
from rc10_metrics import bootstrap,eligibility,matrix,live,week
from rc10_model import alert,calibrate,offsets,dynamic,xrate,cuts
from rc4_daily import LABELS
from rc5_engine import dc,independent,ft,reconcile
from rc9_daily import assert_unsettled
from rc9_directions import references
from rc10_page import table


class RC10(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx=chdir(tmp.name)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        self.q={m:{k:1/len(labels) for k in labels} for m,labels in LABELS.items()}
        app.ARCH.mkdir()
        self.now=datetime.fromisoformat("2026-12-23T18:00:00+03:00")
        self.row=dict(fixture=dict(date="2026-12-23",league_code="E0",home="A",away="B",time="19:00"),
                      rc9_time=self.now.isoformat(),q=self.q)

    def test_before(self):
        self.assertTrue(app.capture(self.row,self.now))
        self.assertFalse(app.capture(self.row,self.now))
    def test_kickoff(self):
        self.assertFalse(app.capture(self.row,self.now+timedelta(hours=1)))
    def test_before_parent(self):
        self.assertFalse(app.capture(self.row,self.now-timedelta(seconds=1)))
    def test_example(self):
        self.assertFalse(app.capture(dict(self.row,example=True),self.now))
    def test_scored(self):
        with self.assertRaises(ValueError):
            assert_unsettled({1:{"results":{"1X2":"1"}}},[1])
    def test_gap(self):
        self.q["1X2"]={"1":.4,"X":.3,"2":.3}
        with self.assertRaises(ValueError):
            app.consistent(self.q)
    def test_dc(self):
        v=np.array([1.2,1.3])
        p=independent(v,v)
        q=dc(p,v,v,-.05)
        np.testing.assert_allclose(q.sum((1,2)),1)
        self.assertTrue(np.all(ft(q)[:,1]>ft(p)[:,1]))
    def test_reconcile(self):
        q=np.array([[.1,.2,.7]])
        np.testing.assert_allclose(reconcile(np.ones((1,3,3)),q).reshape(-1,3,3).sum(1),q)
    def test_day_block(self):
        row=("2026-01-01","E0","a","b","2526",(4,2,1,0,0,0))
        f=dynamic([row,row,("2026-01-02",*row[1:])])
        np.testing.assert_allclose(f[0],f[1])
        self.assertFalse(np.allclose(f[1],f[2]))
    def test_calibration(self):
        p=np.array([[.4,.3,.3]])
        rows=[("d","l","h","a")]
        b=offsets(rows,p,[1])
        q=calibrate(rows,p,b)
        self.assertGreater(q[0,1],.3)
        np.testing.assert_allclose(q.sum(1),1)
        np.testing.assert_allclose(calibrate([("d","other","h","a")],p,b),p)
    def test_dual_filter(self):
        rule=dict(base=.27,league={"a":.32},floor=.26)
        v=alert(["a","b","b"],np.full(3,.30),np.array([.30,.30,.20]),rule)
        self.assertEqual(v.tolist(),[False,True,False])
    def test_small_sample(self):
        x=np.ones(10)
        self.assertIsNone(cuts(x,x,x,x)["base"])
    def test_wrong_draws(self):
        a=xrate(np.array([True,True,False]),np.array([0,1,1]))
        self.assertEqual((a["false"],a["recall"]),(1,.5))
    def test_matrix(self):
        a=matrix(np.arange(9),np.eye(9))
        self.assertEqual(np.trace(a),9)
    def test_iso_week(self):
        self.assertEqual(week("2021-01-01"),"2020-W53")
    def test_no_live(self):
        self.assertEqual(live([],{}, {})["paired"],[])
    def test_low_support(self):
        p=np.array([[.5,.5]])
        self.assertFalse(bootstrap(["2025-01-01"],p,p,np.array([0]))["verified"])
    def test_replay(self):
        days=[str(date(2025,1,1)+timedelta(days=7*i)) for i in range(12)]
        p=np.tile([.4,.6],(12,1))
        r=bootstrap(days,p,p[:,::-1],np.zeros(12,int))
        self.assertTrue(r["verified"])
        self.assertAlmostEqual(r["lo"],np.log(1.5))
    def test_gate(self):
        g={m:dict(accept=True) for m in ("1X2","HTFT")}
        a=[dict(market=m,against=k,n=500,weeks=12,verified=True,lo=.01) for m in g for k in ("Package3","RC8","RC9")]
        self.assertTrue(eligibility(a,0,0,g)["review"])
        self.assertFalse(eligibility(a,0,0,g)["automatic"])
        self.assertFalse(eligibility(a,1,0,g)["review"])
        a[0]["lo"]=0
        self.assertFalse(eligibility(a,0,0,g)["review"])
    def test_snapshot(self):
        with patch.object(app,"shots",return_value={}):
            rows=[("2026-01-01","E0","A","B","2526",(1,1,0,0,2,3))]
            key=app.snapshot("2026-01-02",rows,{},"p")
            app.verify_snapshot(key,"2026-01-02",app.digest({}),"p",set())
            with self.assertRaises(ValueError):
                app.verify_snapshot(key,"2026-01-02",app.digest({}),"changed",set())
            with self.assertRaises(ValueError):
                app.snapshot("2026-01-01",rows,{},"p")
    def test_escape(self):
        self.assertNotIn("<script>",table("X",[["<script>"]]))
    def test_immutable(self):
        f=Path("sample")
        app.once(f,b"a")
        with self.assertRaises(ValueError):
            app.once(f,b"b")
