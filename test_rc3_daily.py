import copy
import unittest
from datetime import datetime
from unittest.mock import Mock
import numpy as np
import rc3_audit as audit
import rc3_fixtures as fixture
import rc3_results as results
from result423 import pending
from result_coverage import merge


class Corrections(unittest.TestCase):
    def setUp(self):
        self.key = "B1|2026-12-12|RAAL La Louviere|Antwerp"
        self.row = dict(key=self.key,fixture=dict(league_code="B1",date="2026-12-12",
                        home="RAAL La Louviere",away="Antwerp",time="20:15"),
                        score=[2,2],half=None,corners=[4,6],status="finished")

    def test_independent_field_and_repeat(self):
        self.assertTrue(results.repair(self.key,[self.row])["corner_conflict"])
        self.assertEqual(self.row["half"],[1,0])
        self.assertEqual(self.row["corners"],[4,6])
        before = copy.deepcopy(self.row)
        self.assertEqual(results.repair(self.key,[self.row])["state"],"verified")
        self.assertEqual(self.row,before)

    def test_conflicts(self):
        for change in [dict(score=[0,0]),dict(half=[0,1]),dict(status="live"),
                       dict(fixture=dict(self.row["fixture"],time="22:00"))]:
            r = dict(self.row,**change)
            before = copy.deepcopy(r)
            self.assertIn("conflict",results.repair(self.key,[r])["state"])
            self.assertEqual(r,before)

    def test_duplicates(self):
        self.assertEqual(results.repair(self.key,[self.row]*2)["state"],"duplicate")
        self.assertIsNone(self.row["half"])

    def test_postponed(self):
        r = dict(key=results.POST,fixture=dict(league_code="SC3",date="2026-12-12",
                 home="Stranraer",away="Forfar",time="18:00"),status="unmatched")
        self.assertEqual(pending(r),9)
        self.assertEqual(results.repair(results.POST,[r])["state"],"postponed")
        self.assertEqual(pending(r),0)
        self.assertEqual(merge(r,[{}]),("postponed",[]))
        self.assertEqual(pending(dict(r,key="other")),9)
        self.assertIsNone(r.get("score"))


class Fixtures(unittest.TestCase):
    a = ("P1","Sp Braga","Academico Viseu","21:45")
    b = ("P1","Braga","Académico de Viseu","21:45")

    def test_alias(self):
        self.assertTrue(fixture.compare([self.a],[self.b],[])["all_agree"])

    def test_time(self):
        self.assertEqual(fixture.compare([self.a],[(*self.b[:3],"22:00")],[])["rows"][0]["state"],"time_conflict")

    def test_missing_or_errors(self):
        for left,right,errors in [([],[],[]),([self.a],[],[]),([],[self.b],[]),
                                  ([self.a],[self.b],["timeout"]),([self.a],[self.b]*2,[])]:
            self.assertFalse(fixture.compare(left,right,errors)["all_agree"])

    def test_source_failure(self):
        events,errors = fixture.collect("E0",datetime.now(fixture.TR),Mock(side_effect=TimeoutError()))
        self.assertFalse(events)
        self.assertEqual(len(errors),2)

    def test_time_zone(self):
        event = dict(id="1",date="2026-12-21T22:00Z",status={"type":{"name":"STATUS_SCHEDULED"}},
                     competitions=[dict(competitors=[dict(homeAway=k,team=dict(displayName=k)) for k in ("home","away")])])
        response = dict(leagues=[dict(slug="eng.1")],events=[event])
        events,errors = fixture.collect("E0",datetime(2026,12,22,tzinfo=fixture.TR),Mock(return_value=response))
        self.assertEqual(events,[("E0","home","away","01:00")])
        self.assertFalse(errors)


class Audit(unittest.TestCase):
    def test_day_cutoff(self):
        group = [dict(date=d,actual=y,prediction="a") for d,y in [("1","a"),("2","b"),("2","b"),("2","b")]]
        a = audit.baseline(group[::-1])
        self.assertEqual((a["paired"],a["reference"],a["hindsight"],a["share"]),(3,0,.75,1))

    def test_no_reference(self):
        self.assertIsNone(audit.baseline([dict(date="1",actual="x",prediction="x")])["delta"])

    def test_htft(self):
        self.assertAlmostEqual(audit.gap({"HTFT":{"1/1":.3,"X/1":.7},"1X2":{"1":1,"X":0,"2":0}}),0)

    def test_bootstrap(self):
        out = audit.resample({1:[.25,.25],2:[.25]},.25,100,np.random.default_rng(389))
        np.testing.assert_allclose(out,[.25,.25,1/101])
