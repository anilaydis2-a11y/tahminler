import copy
import unittest
import rc4_corners as corners
import rc4_daily as daily


class Scores(unittest.TestCase):
    def setUp(self):
        self.a = [({"1":.45,"X":.35,"2":.2},"1","X"),
                  ({"1":.2,"X":.4,"2":.4},"X","2")]

    def test_unselected(self):
        c = daily.category(self.a[:1],"X")
        self.assertEqual((c["observed"],c["selected"],c["second"]),(1,0,1))
        self.assertIsNone(c["precision"])
        self.assertEqual(c["recall"],0)
        self.assertAlmostEqual(c["brier"],.65**2)

    def test_bins(self):
        rows = daily.draw_bins(self.a+[({"X":1},"X","X")])
        self.assertEqual(sum(x["n"] for x in rows),3)
        self.assertEqual(rows[-1]["high"],1)

    def test_draw_prob(self):
        c = daily.category(self.a,"X")
        self.assertAlmostEqual(c["expected"],.75)
        self.assertEqual(c["hits"],0)
        self.assertEqual(c["rate"],.5)

    def test_htft(self):
        self.assertEqual(len(set(daily.HT)),9)
        q = {x:1/9 for x in daily.HT}
        daily.validate("HTFT",q)
        cats = [daily.category([(q,"1/1","2/X")],z) for z in daily.HT]
        self.assertEqual(sum(c["observed"] for c in cats),1)
        self.assertEqual(sum(c["selected"] for c in cats),1)
        self.assertAlmostEqual(sum(c["expected"] for c in cats),1)

    def test_bad_distribution(self):
        for q in ({"1":.5,"2":.5},{"1":.1,"X":.1,"2":.1},{"1":.5,"X":.5,"2":float("nan")}):
            with self.assertRaises(ValueError):
                daily.validate("1X2",q)

    def test_direction(self):
        a = daily.direction(self.a[:1]*20)
        self.assertTrue(a["concentration"])
        self.assertEqual(a["vs_fixed"],0)
        b = daily.direction(self.a)
        self.assertFalse(b["concentration"])
        self.assertEqual((b["near"],b["ties"]),(1,1))


class Sources(unittest.TestCase):
    def setUp(self):
        self.k = ("B1","2026-12-12","20:15","RAAL La Louviere","Antwerp")
        self.f = dict(zip(("league_code","date","time","home","away"),self.k))
        self.r = dict(status="finished",corners=[4,6],score=[2,2],source="PitchAPI",
                      match_id="m_2Hy6xo",key="B1|2026-12-12|RAAL La Louviere|Antwerp")
        self.m = dict(hg=2.,ag=2.,hh=1.,ah=0.,hc=4.,ac=5.)

    def test_cache_majority(self):
        old = copy.deepcopy(self.r)
        out = corners.resolve({self.k:self.r},self.f,[self.m])
        self.assertEqual([out["hc"],out["ac"]],[4,6])
        self.assertEqual(self.r,old)

    def test_csv_majority(self):
        k = ("E1","2026-12-12","15:30","Preston","Middlesbrough")
        r = dict(self.r,key="E1|2026-12-12|Preston|Middlesbrough",match_id="m_0wd3ea",score=[1,3],corners=[11,4])
        self.assertEqual(corners.decision(k,r,[dict(self.m,hg=1,ag=3,hc=10.,ac=4.)])["chosen"],[10,4])

    def test_unknown(self):
        f = dict(self.f,time="20:16")
        out = corners.resolve({corners.key(f):self.r},f,[self.m])
        self.assertIsNone(out["hc"])
        self.assertEqual(out["hg"],2)

    def test_no_majority(self):
        d = corners.decision(self.k,dict(self.r,corners=[4,7]),[self.m])
        self.assertEqual(d["state"],"review")

    def test_conflict(self):
        for updates in [dict(score=[3,2]),dict(match_id="different"),dict(source="Football-data.co.uk")]:
            self.assertIsNone(corners.decision(self.k,dict(self.r,**updates),[self.m])["chosen"])

    def test_ambiguous(self):
        self.assertIsNone(corners.decision(self.k,self.r,[self.m]*2)["chosen"])

    def test_same(self):
        self.assertIsNone(corners.decision(self.k,self.r,[dict(self.m,ac=6.)]))

    def test_noninteger(self):
        self.assertIsNone(corners.local_pair(dict(hc=3.5,ac=6.)))


if __name__=="__main__":
    unittest.main()
