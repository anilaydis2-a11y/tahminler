"""No API keys, network or repository writes during the tests."""
from contextlib import chdir
from datetime import date,datetime,timedelta
from pathlib import Path
import json
import tempfile
import unittest
import numpy as np
import rc8_daily as daily
import rc8_results as provider
from rc8_models import CORNER,guard,draw_rule,optimize
from rc8_policy import (BASE,LABELS,MODELS,weights,harmful,rollback,rules,mix,settle,
                        analyses,fit_cut,recent,risk_notes)
from rc3_audit import gap


def fixture():
    return dict(date="2026-12-22",league_code="P1",time="21:45",home="Sp Braga",away="Academico Viseu")


def match():
    return dict(fixture=fixture(),key="P1|2026-12-22|Sp Braga|Academico Viseu",
                status="finished",score=[3,2],half=None)


def summary():
    comp=dict(id="77",date="2026-12-22T18:45Z",status={"type":dict(name="STATUS_FULL_TIME",completed=True)},
              competitors=[dict(team={"displayName":name},homeAway=side,score=str(sum(scores)),
                                linescores=[dict(displayValue=str(n)) for n in scores])
                           for name,side,scores in [("Braga","home",[1,2]),("Académico de Viseu","away",[0,2])]])
    return dict(header=dict(league={"slug":"por.1"},id="77",competitions=[comp]))


def models():
    q={m:dict.fromkeys(v,1/len(v)) for m,v in LABELS.items()}
    q["1X2"]={"1":.8,"X":.1,"2":.1}
    q["OU 1.5"]={"over":.8,"under":.2}
    q["BTTS"]={"yes":.75,"no":.25}
    return {k:q for k in (*BASE,"RC7")}


def forecast(cfg=None):
    cfg=cfg or rules([],[],[],"2026-12-22",.6)
    return dict(fixture=fixture(),**mix(models(),cfg,dict(ht=models()["RC7"]["HTFT"],corner=.9,draw=.3),.28))


def data(n):
    rows=[]
    for i in range(n):
        row=dict(day=str(date(2026,1,1)+timedelta(days=i//5)),league="P1",market="BTTS",
                 selected=True,would=i%2==1,high=False,priority=True,agree=False,match=str(i),favorite="ev")
        for name in MODELS:
            row[name]=dict(pick="yes",hit=int(i%2==0),loss=.2 if name=="RC6" else .7,confidence=.8 if i%2==0 else .53)
        rows.append(row)
    return rows


class Results(unittest.TestCase):
    def test_alias(self):
        row=match()
        self.assertEqual(provider.check(row,"77",summary()),"filled")
        self.assertEqual(row["half"],[1,0])
        self.assertEqual(provider.team("P1","Sp Lisbon"),provider.team("P1","Sporting CP"))

    def test_preserve(self):
        r=dict(match(),half=[0,0])
        self.assertEqual(provider.check(r,"77",summary()),"preserved")
        self.assertEqual(r["half"],[0,0])

    def test_wrong_team(self):
        r=match()
        r["fixture"]["home"]="Other"
        self.assertEqual(provider.check(r,"77",summary()),"identity_or_status")

    def test_wrong_time(self):
        r=match()
        r["fixture"]["time"]="20:45"
        self.assertEqual(provider.check(r,"77",summary()),"identity_or_status")

    def test_conflict(self):
        self.assertEqual(provider.check(dict(match(),score=[2,2]),"77",summary()),"score_conflict")
        x=summary()
        x["header"]["competitions"][0]["competitors"][0]["linescores"][0]["displayValue"]="2"
        self.assertEqual(provider.check(match(),"77",x),"period_conflict")

    def test_retry_and_deduplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            file=root/"results/2026-12-22.json"
            file.parent.mkdir()
            file.write_text(json.dumps(dict(date=file.stem,rows=[match()])))
            now=datetime.fromisoformat("2026-12-23T10:00:00+03:00")
            def board(*args):
                return dict(leagues=[dict(slug="por.1")],events=[summary()["header"]])
            def fail(*args):
                raise TimeoutError()
            self.assertEqual(provider.run(root,now,board,fail)["states"],{"error":1})
            self.assertEqual(provider.run(root,now,board,lambda *a:summary())["states"],{"filled":1})
            self.assertEqual(provider.run(root,now,board,fail)["requests"],0)

    def test_ambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            file=root/"results/2026-12-22.json"
            file.parent.mkdir()
            file.write_text(json.dumps(dict(date=file.stem,rows=[match()])))
            def board(*args):
                return dict(leagues=[dict(slug="por.1")],events=[summary()["header"]]*2)
            now=datetime.fromisoformat("2026-12-23T10:00:00+03:00")
            self.assertEqual(provider.run(root,now,board,lambda *a:summary())["states"],{"ambiguous":1})


class Policy(unittest.TestCase):
    def test_guard(self):
        y=np.array([0,1])
        a=np.array([[.8,.2],[.2,.8]])
        b=a[:,::-1]
        self.assertFalse(guard(a,b,y)["accepted"])
        self.assertTrue(guard(b,a,y)["accepted"])

    def test_draw(self):
        p=np.linspace(.1,.4,400)
        self.assertGreater(draw_rule(p,p>.33),.28)
        self.assertIsNone(draw_rule(p,np.zeros(400,bool)))

    def test_corner(self):
        q=np.tile([.6,.4],(100,1))
        self.assertIsNone(optimize(q,np.zeros(100,int)))
        self.assertIsNone(rules([],[],[],"2026-12-22",None)[CORNER]["cut"])

    def test_adaptive(self):
        self.assertEqual(weights(data(20))["Package3"],1.)
        w=weights(data(300))
        self.assertAlmostEqual(sum(w.values()),1)
        self.assertGreater(w["RC6"],w["Package3"])

    def test_harmful(self):
        self.assertTrue(harmful(data(100),"RC8"))
        self.assertFalse(harmful(data(30),"RC8"))

    def test_rollback(self):
        a=data(120)
        self.assertFalse(rollback(a))
        for r in a:
            r["RC8"]["loss"]=1.2
        self.assertTrue(rollback(a))

    def test_no_today(self):
        self.assertEqual(len(recent(data(100),"2026-01-03",30)),10)
        self.assertEqual(len(recent(data(100),"2026-01-03",1)),5)

    def test_insufficient(self):
        self.assertEqual(fit_cut([],"1X2","RC8"),.43)
        self.assertIsNotNone(fit_cut(data(100),"BTTS","RC8"))

    def test_consistency(self):
        r=forecast()
        self.assertAlmostEqual(gap(r["final"]),0)
        self.assertGreater(r["overlap"],0)
        self.assertTrue(r["signal"])
        self.assertEqual(sum(r["priority"]==m for m in LABELS),1)

    def test_return(self):
        p=rules([],[],[],"2026-12-22",.6)
        p["BTTS"]["rollback"]=True
        r=forecast(p)
        self.assertEqual(r["choices"]["OU 1.5"]["reason"],"geri dönüş")
        self.assertEqual(r["choices"]["BTTS"]["pick"],"PAS")

    def test_error_flags(self):
        r=settle(forecast(),{"1X2":"X","BTTS":"no"})
        self.assertEqual(len(risk_notes(r)),2)
        self.assertIn("beraberlik",risk_notes(r)[0]["flags"])
        a=analyses(r,"2026-12-23",rules([],[],[],"2026-12-23",.6))
        self.assertEqual(a["risk"]["multi_loss"],1)
        self.assertEqual(len(a["favorites"]),5)

    def test_weekly(self):
        a=analyses(data(400),"2026-04-01",rules([],[],[],"2026-04-01",.6))
        self.assertTrue(any(v["change"] is not None for v in a["weekly"]))
        self.assertFalse(any(r["recommend"] for r in a["validation"]))
        self.assertEqual(a["matrix"][0]["model"],"RC6")


class Archive(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        daily.ARCH.mkdir()
        daily.v7.ARCH.mkdir()
        self.key=daily.fixture_key(fixture())
        path=daily.v7.ARCH/(daily.digest(self.key)+".json")
        self.now=datetime.fromisoformat("2026-12-22T12:00:00+03:00")
        path.write_text(json.dumps(dict(fixture=fixture(),protocol="7",captured=self.now.isoformat())))
        self.row=dict(forecast(),protocol="8",rc7_sha=daily.sha(path),rc7_time=self.now.isoformat())

    def test_timing(self):
        self.assertFalse(daily.save(self.row,daily.kickoff(self.key)))
        self.assertFalse(daily.save(self.row,self.now-timedelta(minutes=1)))
        self.assertFalse(daily.save(dict(self.row,example=True),self.now))

    def test_first_capture(self):
        self.assertTrue(daily.save(self.row,self.now))
        self.assertFalse(daily.save(self.row,self.now))
        match=dict(key=self.key,results={"1X2":"X"},p=models()["Package3"])
        rows,_,counts=daily.archive({self.key[:4]:match},"8",self.key[0],"7")
        self.assertEqual((len(rows),counts["pending"]),(1,8))

    def test_checksum(self):
        daily.save(self.row,self.now)
        p=next(daily.ARCH.glob("*.json"))
        p.write_text(json.dumps(dict(daily.read(p),protocol="edited")))
        with self.assertRaises(ValueError):
            daily.archive({},"8",self.key[0],"7")


if __name__=="__main__":
    unittest.main()
