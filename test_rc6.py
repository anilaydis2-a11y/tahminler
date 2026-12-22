"""RC6 tests run without an API, network or persistent archive."""
import json
import tempfile
import unittest
from contextlib import chdir
from datetime import date,datetime,timedelta
from pathlib import Path
import numpy as np

import rc6_daily as daily
from rc4_daily import LABELS
from rc5_engine import validate
from rc6_engine import calibrate,decision,extra,thresholds
from rc6_metrics import drift,record,summary,trends


def dist():
    return {m:dict.fromkeys(labels,1/len(labels)) for m,labels in LABELS.items()}


RULE = {m:dict(cut=.35,high=.45) for m in LABELS}


class Selection(unittest.TestCase):
    def test_cut(self):
        self.assertEqual(decision({"X":.4,"1":.31,"2":.29},dict(cut=.41,high=.5)),("PAS",False))
        self.assertEqual(decision({"X":.4,"1":.31,"2":.29},dict(cut=.4,high=.4)),("X",True))
        self.assertEqual(decision({"X":1},dict(cut=None,high=None)),("PAS",False))

    def test_threshold_no_support(self):
        q = {m:np.full((79,len(v)),1/len(v)) for m,v in LABELS.items()}
        self.assertTrue(all(v["cut"] is None for v in thresholds(q,np.zeros((79,6),int)).values()))

    def test_threshold_lift(self):
        q = {m:np.full((200,len(v)),1/len(v)) for m,v in LABELS.items()}
        q["BTTS"][:100] = [.49,.51]
        q["BTTS"][100:] = [.8,.2]
        self.assertEqual(thresholds(q,np.zeros((200,6),int))["BTTS"]["support"],100)

    def test_order(self):
        q = {m:np.full((2,len(v)),1/len(v)) for m,v in LABELS.items()}
        q["1X2"][:] = [.2,.3,.5]
        q["OU 3.5"][:] = [.2,.8]
        q["BTTS"][:] = [.05,.95]
        temps = {"all":dict.fromkeys(q,1.),"T1":dict.fromkeys(q,.8)}
        p = calibrate(q,["T1","unknown"],temps)
        validate(p)
        self.assertGreater(p["1X2"][0,2],p["1X2"][1,2])

    def test_blocks(self):
        seasons = np.array(["2223","2425","2425","2425","2526","2627"])
        days = np.array(["2022-12-01","2024-11-30","2024-12-01","2025-03-01","2025-11-13","2026-10-01"])
        np.testing.assert_array_equal(np.array(daily.split(seasons,days))[:,:5],np.eye(5))
        self.assertFalse(any(mask[-1] for mask in daily.split(seasons,days)))

    def test_no_same_day_leak(self):
        def simulate(n):
            rows = [(d,"T1","H",a,"2425",(n,0,0,0,3,3)) for d,a in
                    [("2024-11-01","A"),("2024-11-01","B"),("2024-11-02","C")]]
            return extra(rows,{rows[0][:4]:(10*n,6,2*n,1)})
        a,b = simulate(1),simulate(0)
        np.testing.assert_array_equal(a[:2],b[:2])
        self.assertNotEqual(a[2,0],b[2,0])
        self.assertNotEqual(a[2,8],b[2,8])
        self.assertNotEqual(a[2,3],b[2,3])


class Metrics(unittest.TestCase):
    def test_same_rows(self):
        a,b = dist(),dist()
        a["BTTS"] = {"no":.3,"yes":.7}
        r = record("2026-10-01","BTTS","yes",dict(Package3=a,RC6=b),RULE)
        t,g = summary([r],["Package3","RC6"])
        self.assertEqual([x["n"] for x in t],[1]*6)
        self.assertEqual([x["n"] for x in g],[0,1])
        self.assertEqual((g[1]["accuracy_a"],g[1]["accuracy_b"]),(1,0))

    def test_empty(self):
        self.assertEqual(summary([],["RC6"]),([],[]))
        self.assertTrue(all(r["status"]=="insufficient" for r in drift([],"2026-11-01")))

    def test_periods(self):
        rows = [dict(day=d,selected=True,RC6=dict(hit=i>0)) for i,d in
                enumerate(("2025-12-31","2026-01-01","2026-01-03"))]
        t = trends(rows)
        self.assertEqual([r["delta"] for r in t if r["period"]=="day"],[None,1,None])
        self.assertEqual(t[-1]["delta"],1)

    def test_drift(self):
        end = date(2026,12,1)
        rows = [dict(day=str(end-timedelta(days=i)),market="BTTS",selected=i<=7,
                     RC6=dict(loss=1 if i<=7 else .6)) for i in range(1,36) for _ in range(6)]
        result = {r["market"]:r for r in drift(rows,str(end))}
        self.assertEqual(result["BTTS"]["flags"],["logloss","coverage"])
        self.assertEqual(result["HTFT"]["status"],"insufficient")
        for r in rows:
            r.update(selected=True,RC6=dict(loss=1))
        self.assertEqual(next(r for r in drift(rows,str(end)) if r["market"]=="BTTS")["status"],"ok")


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        daily.ARCH.mkdir()
        Path("rc5_shadow").mkdir()
        self.f = dict(date="2026-12-22",league_code="T1",home="H",away="A",time="20:00")
        self.key = daily.fixture_key(self.f)
        self.match = dict(key=self.key,fixture=self.f,cap="2026-12-22T08:00:00+03:00",p=dist(),results={})
        self.now = datetime.fromisoformat("2026-12-22T09:00:00+03:00")
        self.path = Path("rc5_shadow")/(daily.digest(self.key)+".json")
        self.path.write_text(json.dumps(dict(fixture=self.f,protocol="5",package3=dist(),rc5=dist(),
            production_capture=self.match["cap"],captured=self.now.isoformat(),kickoff=daily.kickoff(self.key).isoformat())))

    def save(self,now):
        return daily.save(self.match,dist(),RULE,"6","hash","5",now)

    def test_late(self):
        self.assertFalse(self.save(daily.kickoff(self.key)))
        self.assertFalse(self.save(self.now-timedelta(hours=2)))

    def test_dedup(self):
        self.assertTrue(self.save(self.now))
        self.assertFalse(self.save(self.now+timedelta(minutes=5)))
        self.match["results"]["BTTS"] = "yes"
        rows,today,counts = daily.live({self.key[:4]:self.match},self.key[0],"6",RULE)
        self.assertEqual((len(rows),len(today),counts["pending"]),(1,1,8))
        self.assertEqual(daily.live({},self.key[0],"other",RULE)[2]["other_protocol"],1)

    def test_dashboard_with_fixture(self):
        from rc6_page import render
        self.assertTrue(self.save(self.now))
        _,today,counts = daily.live({self.key[:4]:self.match},self.key[0],"6",RULE)
        html = render(dict(diagnostics=dict(observed=0,draw_first=0,max_draw=.2,checks={},ht_first={},
                          calibration_gain={}),drift=[],counts=counts,date=self.key[0],today=today,
                          live_events=0,replay_fixtures=0,replay_events=0,sizes=dict(test=0),results=[],
                          params=dict(draw=0.,transition=0.),thresholds={},temps={}))
        self.assertIn("H – A",html)
        self.assertIn("PAS",html)

    def test_changed_source(self):
        self.assertTrue(self.save(self.now))
        self.path.write_text("{}")
        with self.assertRaises(ValueError):
            daily.live({self.key[:4]:self.match},self.key[0],"6",RULE)

    def test_no_reference(self):
        self.path.rename("backup.json")
        self.assertFalse(self.save(self.now))


if __name__=="__main__":
    unittest.main()
