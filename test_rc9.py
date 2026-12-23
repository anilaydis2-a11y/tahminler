"""Offline RC9 contract tests."""
from contextlib import chdir
from datetime import datetime,timedelta
from pathlib import Path
import tempfile
import unittest
import numpy as np
import rc9_daily as app
from rc9_model import trajectory,learn_weights,guard,draw_threshold
from rc9_directions import (LABELS,assign,choose,evaluate,priors,references,direction_rules)


def fixtures():
    y={m:np.arange(240)%len(v) for m,v in LABELS.items()}
    leagues=np.array(["P1"]*240)
    ref=references((leagues,y,None))
    rules={m:{k:dict(cut=1.05,enabled=True,approved=True) for k in v} for m,v in LABELS.items()}
    q={m:dict.fromkeys(v,1/len(v)) for m,v in LABELS.items()}
    return ref,rules,q


class Direction(unittest.TestCase):
    def test_fallback(self):
        ref,rules,q=fixtures()
        for m in LABELS:
            np.testing.assert_allclose(priors(ref[m],["missing"])[0],ref[m]["global_rate"])

    def test_relative_and_pas(self):
        ref,rules,q=fixtures()
        q["1X2"]={"1":.40,"X":.33,"2":.27}
        ref["1X2"]["league"]["P1"]=[.50,.20,.30]
        r=choose(q,"P1",ref,rules)["1X2"]
        self.assertEqual((r["pick"],r["signal"],r["selection"]),("1","X","PAS"))

    def test_closed(self):
        ref,rules,q=fixtures()
        rules["BTTS"]["yes"]["enabled"]=False
        q["BTTS"]={"yes":.75,"no":.25}
        self.assertEqual(choose(q,"P1",ref,rules)["BTTS"]["signal"],"PAS")

    def test_fixed_subset(self):
        ref,rules,_=fixtures()
        p=np.array([[.2,.8],[.51,.49],[.3,.7]])
        result,detail=evaluate("live","BTTS",["P1"]*3,np.array([1,0,0]),p,ref,rules)
        self.assertEqual(result[-1]["n"],2)
        self.assertEqual(result[-1]["net"],0)
        self.assertEqual(result[-1]["fixed_hits"],1)
        self.assertEqual(len(detail),8)

    def test_one_sided(self):
        ref,rules,_=fixtures()
        a,b=evaluate("live","BTTS",["P1"]*40,np.arange(40)%2,np.tile([.8,.2],(40,1)),ref,rules)
        self.assertTrue(a[0]["warning"])
        self.assertEqual(a[0]["net"],0)
        self.assertEqual(a[0]["entropy"],0.)

    def test_no_gain(self):
        ref,rules,q=fixtures()
        y={m:np.zeros(220,int) for m in LABELS}
        p={m:np.tile([.85]+[.15/(len(v)-1)]*(len(v)-1),(220,1)) for m,v in LABELS.items()}
        group=(np.array(["P1"]*220),y,p)
        decisions=direction_rules(dict(cal=group,confirm=group),ref)
        self.assertFalse(decisions["1X2"]["1"]["approved"])
        self.assertTrue(decisions["1X2"]["1"]["enabled"])

    def test_empty(self):
        self.assertEqual(app.tables([],{},{}),([],[],[]))

    def test_pre_scored(self):
        app.assert_unsettled({"f":{"results":{}}},["f"])
        with self.assertRaises(ValueError):
            app.assert_unsettled({"f":{"results":{"1X2":"1"}}},["f"])

    def test_production(self):
        ref,rules,q=fixtures()
        m={("2026-12-22","P1","A","B"):dict(results={"1X2":"X"},p=q)}
        r=app.production_audit(m,ref,rules)
        self.assertEqual((len(r),r[0]["n"]),(1,1))

    def test_partial(self):
        ref,rules,q=fixtures()
        row=dict(league="P1",market="HTFT",y="1/2",models={k:q["HTFT"] for k in ("RC8","RC9","Package3")})
        a,b,c=app.tables([row],ref,rules)
        self.assertEqual((len(a),len(b),len(c)),(4,36,3))
        self.assertIsNone(a[-1]["accuracy"])


class Models(unittest.TestCase):
    def test_no_leak(self):
        def run(n):
            return trajectory([("01","T1","A","B","a",(n,0,n,0,3,2)),
                ("01","T1","A","C","a",(1,1,1,0,0,0)),("02","T1","A","B","b",None)])
        a,b=run(0),run(2)
        np.testing.assert_allclose(a[:2],b[:2])
        self.assertFalse(np.allclose(a[-1],b[-1]))

    def test_guard(self):
        y=np.array([0,1])
        p=np.array([[.9,.1],[.2,.8]])
        self.assertFalse(guard(p,p[:,::-1],y)["accept"])
        self.assertTrue(guard(p[:,::-1],p,y)["accept"])

    def test_weights(self):
        p=np.array([[.9,.1],[.2,.8]])
        w=learn_weights([p,p[:,::-1]],np.array([0,1]))
        self.assertAlmostEqual(w.sum(),1)
        self.assertGreater(w[0],w[1])

    def test_weak_draw(self):
        self.assertIsNone(draw_threshold(np.full(240,.25),np.arange(240)%4==0))

    def test_draw_lift(self):
        p=np.linspace(.1,.4,400)
        self.assertIsNotNone(draw_threshold(p,p>.3))


class Archive(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(chdir(temp.name))
        app.ARCH.mkdir()
        app.v8.ARCH.mkdir()
        self.ref,self.rules,q=fixtures()
        f=dict(date="2026-12-22",time="21:45",league_code="P1",home="A",away="B")
        key=app.fixture_key(f)
        path=app.v8.ARCH/(app.digest(key)+".json")
        self.now=datetime.fromisoformat("2026-12-22T19:00:00+03:00")
        old=dict(fixture=f,models={"Package3":q},protocol="8",captured=self.now.isoformat(),final=q)
        app.dump(path,dict(old,checksum=app.digest(old)))
        self.match=dict(key=key,cap=old["captured"],results={},p=q)
        self.row=dict(fixture=f,protocol="9",rc8_time=old["captured"],rc8_sha=app.sha(path),
                      choices=choose(q,"P1",self.ref,self.rules),q=q,x=False)

    def read(self):
        return app.archive({self.match["key"][:4]:self.match},"2026-12-22","9","8",self.ref,self.rules)

    def test_timing(self):
        self.assertFalse(app.capture(self.row,self.now-timedelta(minutes=1)))
        self.assertFalse(app.capture(self.row,app.kickoff(self.match["key"])))
        self.assertFalse(app.capture(dict(self.row,example=True),self.now))

    def test_first(self):
        self.assertTrue(app.capture(self.row,self.now))
        self.assertFalse(app.capture(self.row,self.now))
        self.assertEqual(self.read()[2]["pending"],9)
        self.match["results"]["HTFT"]="X/2"
        a,b,c=self.read()
        self.assertEqual((len(a),len(b),c["pending"]),(1,1,8))

    def test_old_protocol(self):
        app.capture(dict(self.row,protocol="old"),self.now)
        self.assertEqual(self.read()[2]["other"],1)

    def test_modified(self):
        app.capture(self.row,self.now)
        path=next(app.ARCH.glob("*.json"))
        app.dump(path,dict(app.read(path),x=True))
        with self.assertRaises(ValueError):
            self.read()


if __name__=="__main__":
    unittest.main()
