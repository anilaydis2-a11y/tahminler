"""Network-free checks of RC7 policy, features, time boundaries and archive."""
from contextlib import chdir
from datetime import date,datetime,timedelta
from pathlib import Path
import json
import tempfile
import unittest
import numpy as np

import rc7_daily as daily
from rc7_model import rolling,draw_cut,draw_stats
from rc7_policy import (LABELS,BASE,ALL,comparison,drift,paired,route,coherent,normalize_ht,
                        select,cutoff,decide,weekly,histories,strategy,wilson,result)


def uniform():
    return {m:dict.fromkeys(labels,1/len(labels)) for m,labels in LABELS.items()}


def data(n):
    rows = []
    for i in range(n):
        row = dict(market="BTTS",day=str(date(2026,1,1)+timedelta(days=i//4)),league="T1",
                   choices={"RC7":{"pick":"yes","high":False}})
        for name in ALL:
            hit = name=="Form7"
            row[name] = dict(pick="yes" if hit else "no",loss=.1 if hit else 1.,hit=int(hit),confidence=.8)
        rows.append(row)
    return rows


class Models(unittest.TestCase):
    def test_same_day(self):
        def run(n):
            rows = [(d,"T1",h,a,"2425",(n,0,0,0,n,3)) for d,h,a in
                    [("2024-09-01","A","B"),("2024-09-01","A","C"),("2024-09-02","A","C")]]
            return rolling(rows,{rows[0][:4]:(5*n,3,n,2)})
        a,b = run(1),run(0)
        np.testing.assert_array_equal(a[:2],b[:2])
        self.assertFalse(np.allclose(a[2],b[2]))
        self.assertNotEqual(a[2,-8],b[2,-8])

    def test_venue(self):
        rows = [("01","T1","A","B","s",(1,0,0,0,8,0)),("02","T1","B","A","s",None)]
        x = rolling(rows,{})
        np.testing.assert_array_equal(x[0,24:],x[1,24:])
        self.assertFalse(np.allclose(x[0,:24],x[1,:24]))

    def test_draw(self):
        y = np.arange(200)>=100
        p = np.where(y,.4,.2)
        self.assertEqual(draw_stats(p,y,draw_cut(p,y))["hits"],100)
        self.assertIsNone(draw_cut(np.full(200,.35),y))

    def test_legacy_empty_column(self):
        q = uniform()
        fixed = normalize_ht(dict.fromkeys(q["HTFT"],0.)|{"1/1":1.},q["1X2"])
        self.assertAlmostEqual(fixed["2/X"],1/9)

    def test_project(self):
        q = uniform()
        q["OU 1.5"] = dict(under=.9,over=.1)
        q["BTTS"] = dict(no=.1,yes=.9)
        q["1X2"] = {"1":.8,"X":.1,"2":.1}
        out = coherent(q)
        self.assertLessEqual(out["BTTS"]["yes"],out["OU 1.5"]["over"])
        self.assertGreaterEqual(out["OU 1.5"]["over"],out["OU 3.5"]["over"])
        self.assertLess(daily.gap(out),1e-10)
        self.assertEqual(q["OU 1.5"]["over"],.1)


class Decisions(unittest.TestCase):
    def test_leaders(self):
        self.assertEqual(route(data(40))["different"],"Package3")
        self.assertEqual(route(data(80))["different"],"Form7")
        self.assertEqual(route(data(80))["leader"],"Package3")
        self.assertEqual(route(data(130))["leader"],"Form7")

    def test_history_filter(self):
        self.assertEqual(len(histories(data(60),"2026-01-02")["BTTS"]),4)

    def test_thresholds(self):
        rows = data(100)
        self.assertNotEqual(cutoff(rows,"BTTS","T1","RC7"),cutoff(rows,"BTTS","E0","RC7"))

    def test_high(self):
        pick = lambda n:select(data(n),"T1","BTTS","Form7",dict(yes=.8,no=.2))
        self.assertFalse(pick(39)["high"])
        self.assertTrue(pick(40)["high"])
        self.assertEqual(select(data(80),"T1","BTTS","RC7",dict(yes=.8,no=.2))["pick"],"PAS")

    def test_pause_isolation(self):
        h = histories([],"2026-01-01")
        cfg = strategy(h,"2026-01-01")
        cfg["BTTS"]["status"]="pause"
        q = {k:uniform() for k in BASE}
        for k in q:
            q[k]["BTTS"] = {"no":.8,"yes":.2}
        v = decide(q,"T1",h,h,cfg)
        self.assertEqual(v["choices"]["RC7"]["BTTS"]["reason"],"sapma")
        self.assertEqual(v["choices"]["Package3"]["BTTS"]["pick"],"no")

    def test_conflict(self):
        p = dict(yes=.57,no=.43)
        self.assertEqual(select([],"T1","BTTS","RC7",p,conflict=True)["reason"],"ayrışma")
        self.assertEqual(select([],"T1","BTTS","RC7",p)["pick"],"yes")

    def test_drift(self):
        rows = data(210)
        for i,r in enumerate(rows):
            r["day"]=str(date(2026,6,30)-timedelta(days=i%35+1))
            r["RC7"]["hit"]=int(i%35>=7)
        self.assertEqual(drift(rows,"2026-06-30")["status"],"pause")
        for r in rows:
            r["RC7"]["hit"]=1
        self.assertEqual(drift(rows,"2026-06-30")["status"],"ok")
        self.assertEqual(drift([],"2026-06-30")["status"],"insufficient")

    def test_significance(self):
        self.assertIsNone(paired(data(80),"Form7")["p"])
        rows = data(480)
        a = paired(rows,"Form7")
        self.assertEqual(a,paired(rows,"Form7"))
        self.assertEqual(a["delta_lo"],1)
        self.assertLess(a["p"],.05/27)
        cfg = {m:{"status":"ok"} for m in LABELS}
        self.assertEqual([r["model"] for r in comparison(rows,cfg) if r["recommend"]],["Form7"])
        self.assertEqual(wilson(0,0),(None,None))

    def test_week(self):
        table = weekly(data(40),"2026-01-10")
        self.assertEqual(table[0]["start"],"2026-01-05")
        self.assertFalse(table[0]["complete"])
        self.assertTrue(table[-1]["complete"])

    def test_bad_outcome(self):
        with self.assertRaises(ValueError):
            result("2026-01-01","T1","1X2","x",{})


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        daily.ARCH.mkdir()
        daily.V6.mkdir()
        self.now = datetime.fromisoformat("2026-12-22T09:00:00+03:00")
        f = dict(date="2026-12-22",league_code="T1",home="H",away="A",time="20:00")
        self.key = daily.fixture_key(f)
        self.match = dict(key=self.key,fixture=f,cap="2026-12-22T08:00:00+03:00",p=uniform(),results={})
        self.path = daily.V6/(daily.digest(self.key)+".json")
        self.path.write_text(json.dumps(dict(fixture=f,cap=self.match["cap"],protocol="6",
                     predictions=dict(Package3=uniform(),RC6=uniform()),captured=self.now.isoformat())))
        h = histories([],f["date"])
        self.row = dict(fixture=f,rc6_time=self.now.isoformat(),protocol="7",rc6_sha=daily.sha(self.path),
                     **decide({k:uniform() for k in BASE},"T1",h,h,strategy(h,f["date"])))

    def read(self):
        return daily.load_archive({self.key[:4]:self.match},"7",self.key[0],"6")

    def test_reject(self):
        self.assertFalse(daily.save(self.row,daily.kickoff(self.key)))
        self.assertFalse(daily.save(self.row,self.now-timedelta(minutes=1)))
        self.assertFalse(daily.save(dict(self.row,example=True),self.now))

    def test_immutable(self):
        self.assertTrue(daily.save(self.row,self.now))
        self.assertFalse(daily.save(self.row,self.now))
        self.assertEqual(self.read()[2]["pending"],9)
        self.match["results"]["1X2"]="1"
        self.assertEqual(len(self.read()[0]),1)
        self.assertEqual(self.read()[2]["pending"],8)

    def test_tamper(self):
        daily.save(self.row,self.now)
        self.path.write_text(self.path.read_text()+" ")
        with self.assertRaises(ValueError):
            self.read()


if __name__=="__main__":
    unittest.main()
