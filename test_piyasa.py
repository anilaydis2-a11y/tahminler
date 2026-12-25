import unittest,json
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import chdir
from datetime import datetime,timedelta
from piyasa_sources import TR,collect,parse,oley,PAGES
from piyasa import build,standard,match,fixtures,csv_text,nav,run
from piyasa_view import render

NOW=datetime(2026,12,25,10,tzinfo=TR)
START=NOW.replace(hour=15)
F=dict(date="2026-12-25",time="15:00",league_code="E0",home="Leeds",away="Man City")
ALIASES={"E0":{"Manchester City":"Man City","Leeds United":"Leeds"}}
R=dict(eid=42,home="Leeds Utd",away="Man. City",kick=START,market="Maç Sonucu",option="1",unit="adet",value=12)
X=dict(kickoff=START.isoformat(),observed_at=NOW.isoformat(),home="Leeds",away="Man City",market="Maç Sonucu",option="1",unit="adet",value=10)
def fake(rows):
    def reader(site,now):
        return rows.get(site,[]),dict(status="Alındı",mode="Test",rejected=0)
    return reader
def make(rows,fixtures_list=None):
    return build([F] if fixtures_list is None else fixtures_list,NOW,ALIASES,reader=fake(rows))

class Providers(unittest.TestCase):
    def test_bilyoner(self):
        r=dict(et=1,id=42,esd="2026-12-25 15:00:00",en="Leeds - Man City",
               market=dict(mrn="Maç Sonucu",n="MS 1",count=12,val=1.25))
        data,_=parse("Bilyoner",dict(data=[r]))
        self.assertEqual(data[0]["value"],12)
        self.assertEqual(data[0]["kick"],START)
    def test_misli(self):
        r=dict(sportType="SOCCER",eventId=42,dateTime=int(START.timestamp()*1000),
               homeTeam="Leeds",awayTeam="Man City",marketType=2,marketSubType=101,
               specialOddsValue=2.5,mostPlayedOutcome="Üst",odd=4.2,percentage=.45)
        rows,_=parse("Misli",dict(data=[r]))
        self.assertEqual((rows[0]["unit"],rows[0]["value"]),("sıra",1))
        self.assertEqual(rows[0]["market"],"Alt/Üst 2.5")
    def test_nesine(self):
        r=dict(EID=42,SI=1,C=28,MN="Maç Sonucu",ONA="1",EN="Leeds - Man City")
        rows,n=parse("Nesine",dict(sc=200,d=dict(data=[r,dict(r,SI=2)])))
        self.assertEqual((rows[0]["value"],n),(28,1))
    def test_iddaa(self):
        r=dict(sportId=1,eventId=42,eventName="Leeds - Man City",eventDate=int(START.timestamp()),
               totalPlayedRoundStr="350+",marketName="Maç Sonucu",outcomeName="1")
        rows,_=parse("İddaa",dict(isSuccess=True,data={"0":[r]}))
        self.assertEqual((rows[0]["value"],rows[0]["unit"]),(350,"alt sınır"))
    def test_oley(self):
        self.assertEqual(len(oley([X],NOW)[0]),1)
    def test_oley_expired(self):
        self.assertEqual(oley([dict(X,observed_at=(NOW-timedelta(hours=7)).isoformat()),dict(X,unit="oran")],NOW),([],2))
    def test_oley_future(self):
        self.assertEqual(oley([dict(X,observed_at=(NOW+timedelta(minutes=1)).isoformat())],NOW),([],1))
    def test_failure(self):
        def fail(url):raise TimeoutError()
        self.assertFalse(collect("Misli",NOW,fail)[0])
        self.assertEqual(collect("Bilyoner",NOW,lambda x:{})[1]["status"],"Veri doğrulanamadı")
    def test_bad_type(self):
        self.assertEqual(parse("Misli",{"data":[None,{},{"sportType":"TENNIS"}]}),([],3))

class Pairing(unittest.TestCase):
    def test_unicode(self):
        self.assertEqual(match(R,[F],ALIASES),0)
    def test_same_teams_wrong_date(self):
        self.assertIsNone(match(dict(R,kick=START+timedelta(days=1)),[F],ALIASES))
    def test_swapped(self):
        self.assertIsNone(match(dict(R,home="Man City",away="Leeds"),[F],ALIASES))
    def test_time(self):
        self.assertIsNone(match(dict(R,kick=START+timedelta(minutes=1)),[F],ALIASES))
    def test_duplicate_fixture(self):
        self.assertIsNone(match(R,[F,F],ALIASES))
    def test_women(self):
        self.assertIsNone(match(dict(R,home="Leeds Women"),[F],ALIASES))
    def test_scope(self):
        d=make({"Misli":[dict(R,home="Liverpool")]})
        self.assertEqual(d["matches"][0]["rows"],[])
    def test_market(self):
        self.assertEqual(standard("Maç Sonucu","MS 1"),standard("Maç Sonucu","1"))
        self.assertEqual(standard("Toplam Gol","2,5 Üst"),standard("Alt/Üst 2.5","Üst"))
        self.assertNotEqual(standard("1. Yarı Alt/Üst 2.5","Üst"),standard("Alt/Üst 2.5","Üst"))
    def test_crosscheck(self):
        d=make({"Misli":[R],"Nesine":[dict(R,kick=None)]})
        self.assertEqual(len(d["matches"][0]["rows"]),2)
    def test_missing_clock(self):
        self.assertEqual(make({"Nesine":[dict(R,kick=None)]})["matches"][0]["rows"],[])
    def test_bad_eid(self):
        s=make({"Misli":[R],"Nesine":[dict(R,kick=None,eid=41)]})
        self.assertEqual(s["sources"]["Nesine"]["unverified"],1)
    def test_dedupe(self):
        self.assertEqual(len(make({"İddaa":[R,R]})["matches"][0]["rows"]),1)
    def test_conflict(self):
        self.assertFalse(make({"İddaa":[R,dict(R,value=22)]})["matches"][0]["rows"])
    def test_freeze(self):
        d=make({"Misli":[R]})
        result=build([F],START,ALIASES,d,reader=lambda *_:self.fail())
        self.assertTrue(result["matches"][0]["started"])
        self.assertEqual(result["matches"][0]["rows"],d["matches"][0]["rows"])
    def test_skip(self):
        d=build([],NOW,{},reader=lambda *_:self.fail())
        self.assertIn("analiz edilmiş maç bulunmuyor",render(d))
    def test_no_example_leak(self):
        d=dict(make({"Misli":[R]}),preview=True)
        self.assertFalse(build([F],START,ALIASES,d)["matches"][0]["rows"])

class Reports(unittest.TestCase):
    def test_escape(self):
        data=make({"İddaa":[dict(R,option="=SUM(1)",market="<script>bad</script>")]})
        self.assertNotIn("<script>bad",render(data))
        self.assertIn("'=SUM",csv_text(data))
    def test_link(self):
        s='<nav></nav>'
        self.assertEqual(nav(nav(s,True),True).count("piyasa.html"),1)
    def test_late(self):
        with self.assertRaises(ValueError):
            fixtures(dict(day="2026-12-24"),NOW)
    def test_integration(self):
        with TemporaryDirectory() as td,chdir(td):
            p=Path("docs")
            p.mkdir()
            state=dict(day=F["date"],generated=NOW.isoformat(),protocol="abc",
                       today=[dict(fixture=F,captured=NOW.isoformat(),protocol="abc",q={"1X2":{}})])
            (p/"rc13-status.json").write_text(json.dumps(state))
            Path("team_aliases.json").write_text(json.dumps(ALIASES))
            (p/"rc13.html").write_text("<nav></nav>")
            (p/"index.html").write_text('<a class="navbutton" href="daily-picks.html">Test</a>')
            run(lambda:NOW,fake({"Bilyoner":[R]}))
            run(lambda:NOW,fake({"Bilyoner":[R]}))
            self.assertEqual((p/"index.html").read_text().count("piyasa.html"),1)
            self.assertEqual(json.loads((p/"rc13-status.json").read_text()),state)
            self.assertIn("12 kez",(p/"piyasa.html").read_text())
            self.assertEqual(len((p/"piyasa.csv").read_text().splitlines()),2)
