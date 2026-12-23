"""Offline RC12 gate, provenance and archive tests."""
import unittest
from datetime import datetime,timedelta
from tempfile import TemporaryDirectory
from contextlib import chdir
from pathlib import Path
import numpy as np
from rc4_daily import LABELS
from rc12_model import form,grade,validate_fix,route
from rc12_metrics import lower,selected,decision,rollback,recent,signal
from rc12_sources import fair,price,price_table,lineups,context,load_optional
from rc12_daily import capture,ARCH,daily_list,fixture_key
from rc12_page import table


class Model(unittest.TestCase):
    def setUp(self):
        self.row=("2026-01-01","E0","A","B","2526",(2,0,1,0,6,2))
        self.base=np.tile([.4,.6],(8,1))
        self.better=np.tile([.2,.8],(8,1))
        self.blocks=[np.arange(8)<4,np.arange(8)>=4]
        self.y=np.ones(8,int)

    def test_day(self):
        a=form([self.row,self.row,("2026-01-02",*self.row[1:])],{})
        np.testing.assert_allclose(a[0],a[1])
        self.assertFalse(np.allclose(a[0],a[2]))

    def test_current_shots(self):
        a=form([self.row],{})
        np.testing.assert_allclose(a,form([self.row],{self.row[:4]:(20,2,9,0)}))

    def test_opposition(self):
        a=form([self.row,("2026-01-03",*self.row[1:])],{})
        self.assertGreater(a[1,0],a[0,0])

    def test_guard(self):
        self.assertTrue(grade(self.base,self.better,self.y,self.blocks)["ok"])

    def test_second_period(self):
        self.y[4:]=0
        self.assertFalse(grade(self.base,self.better,self.y,self.blocks)["ok"])

    def test_no_gain(self):
        self.assertFalse(grade(self.base,self.base,self.y,self.blocks)["ok"])

    def test_accuracy_loss(self):
        p=np.tile([.6,.4],(8,1))
        self.assertFalse(grade(self.base,p,self.y,self.blocks)["ok"])

    def test_fallback(self):
        d={m:np.full((8,len(k)),1/len(k)) for m,k in LABELS.items()}
        other=dict(d, BTTS=self.better)
        t={m:self.y for m in LABELS}
        p,state,_=route({"RC10":d,"RC11":other},t,self.blocks,["BTTS"])
        self.assertEqual(state["BTTS"]["model"],"RC10")
        self.assertTrue(state["BTTS"]["rollback"])

    def test_individual_repair(self):
        q={m:np.full((8,len(k)),1/len(k)) for m,k in LABELS.items()}
        v={k:p.copy() for k,p in q.items()}
        v["CORNER 9.5"][1]=[.1,.9]
        mask=validate_fix(v,q)
        self.assertEqual(mask["CORNER 9.5"].sum(),1)

    def test_wilson(self):
        self.assertEqual(lower(0,0),0)
        self.assertGreater(lower(80,100),lower(8,10))

    def test_reject(self):
        a=selected(self.base,dict(enabled=False,cut=None))
        self.assertTrue((a==-1).all())

    def test_direction(self):
        r=dict(enabled=True,cut=.5,labels=[dict(allowed=True),dict(allowed=False)])
        self.assertTrue((selected(self.better,r)==-1).all())

    def test_rollback(self):
        rows=[dict(day="2026-01-02",market="1X2",actual="X",trial="2",base="X")]*30
        self.assertTrue(rollback(rows,"2026-01-03")["1X2"]["blocked"])
        self.assertFalse(rollback(rows[:29],"2026-01-03")["1X2"]["blocked"])
        self.assertFalse(rollback(rows,"2026-01-02")["1X2"]["blocked"])

    def test_expired(self):
        self.assertFalse(rollback([dict(day="2025-01-01",market="1X2")]*40,"2026-01-03")["1X2"]["blocked"])

    def test_no_backfill(self):
        self.assertEqual(recent([],"2026-01-03"),[])

    def test_window(self):
        row=dict(day="2026-01-01",market="1X2",actual="1",models={k:"1" for k in ("RC9","RC10","RC11","RC12")})
        self.assertEqual([r["days"] for r in recent([row],"2026-01-15")],[30]*4)


class Sources(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ctx=chdir(tmp.name)
        ctx.__enter__()
        self.addCleanup(ctx.__exit__,None,None,None)
        ARCH.mkdir()
        self.f=dict(date="2026-12-23",time="19:00",league_code="E0",home="A",away="B")
        self.q={m:{k:1/len(ls) for k in ls} for m,ls in LABELS.items()}
        self.now=datetime.fromisoformat("2026-12-23T18:00:00+03:00")
        self.row=dict(fixture=self.f,q=self.q,parent_time=self.now.isoformat())
        self.data={fixture_key(self.f):price(dict(AvgH=2,AvgD=3,AvgA=4))}
        self.line=dict(self.f,players=[str(i) for i in range(11)],team="A",confirmed=True,source="https://example.org",observed_at=self.now.isoformat())

    def odds(self,age):
        s=dict(utc=(self.now-timedelta(hours=age)).isoformat(),downloads=dict(fixtures="updated"))
        return context(self.f,self.q,self.now,self.data,"checksum",s,[])["odds"]

    def test_fair(self):
        v,m=fair([2.,3.,4.])
        self.assertAlmostEqual(sum(v),1.)
        self.assertAlmostEqual(m,1/12)

    def test_nan(self):
        with self.assertRaises(ValueError):
            fair([2.,float("nan"),4.])

    def test_closing_excluded(self):
        self.assertIsNone(price(dict(AvgCH=2,AvgCD=3,AvgCA=4)))

    def test_age(self):
        self.assertIsNone(self.odds(7))
        self.assertIsNone(self.odds(-1))

    def test_fresh(self):
        self.assertAlmostEqual(sum(self.odds(1)["difference"]),0.)

    def test_no_optional(self):
        self.assertEqual(load_optional(Path('absent.json')),[])

    def test_duplicate(self):
        p=Path('match.csv')
        p.write_text('Div,Date,Time,HomeTeam,AwayTeam,AvgH,AvgD,AvgA\n'+'E0,23/12/2026,16:00,A,B,2,3,4\n'*2)
        self.assertIsNone(price_table(p)[0][fixture_key(self.f)])

    def test_team(self):
        self.assertEqual(lineups(self.f,self.now,[self.line,self.line]),1)

    def test_bad_lineup(self):
        self.assertEqual(lineups(self.f,self.now,[dict(self.line,players=['a']*11)]),0)

    def test_future_lineup(self):
        self.assertEqual(lineups(self.f,self.now,[dict(self.line,observed_at=(self.now+timedelta(minutes=1)).isoformat())]),0)

    def test_first(self):
        self.assertTrue(capture(self.row,self.now))
        self.assertFalse(capture(self.row,self.now))

    def test_kickoff(self):
        self.assertFalse(capture(self.row,self.now+timedelta(hours=1)))

    def test_too_early(self):
        self.assertFalse(capture(self.row,self.now-timedelta(seconds=1)))

    def test_sample(self):
        self.assertFalse(capture(dict(self.row,example=True),self.now))

    def test_started(self):
        self.assertEqual(daily_list([self.row],self.now+timedelta(hours=2)),[])

    def test_table(self):
        self.assertNotIn('<script>',table("Takım",[["<script>"]]))
