"""RC13.1 read-only match demand report. No change to picks or training."""
import csv, io, json, re, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from piyasa_sources import TR, PAGES, collect, clean

DOC=Path("docs")
FIELDS="date time league_code home away".split()
EXTRA={
    "E0":{"Leeds Utd":"Leeds","Newcastle Utd":"Newcastle","Manchester Utd":"Man United",
          "Manchester United":"Man United","Man Utd":"Man United","Nottingham Forest":"Nott'm Forest",
          "Nottm Forest":"Nott'm Forest","Brighton & Hove Albion":"Brighton","Tottenham Hotspur":"Tottenham",
          "Hull City":"Hull","Coventry City":"Coventry","AFC Bournemouth":"Bournemouth"},
    "E1":{"Hull City":"Hull","Leeds Utd":"Leeds","Ipswich Town":"Ipswich"},
    "T1":{"Fenerbahçe SK":"Fenerbahce","Galatasaray SK":"Galatasaray","Beşiktaş JK":"Besiktas",
          "Başakşehir FK":"Buyuksehyr","İstanbul Başakşehir":"Buyuksehyr"},
    "SP1":{"Atletico Madrid":"Ath Madrid","Athletic Bilbao":"Ath Bilbao","Real Sociedad":"Sociedad"},
    "I1":{"Inter Milan":"Inter","AC Milan":"Milan","Hellas Verona":"Verona"},
    "P1":{"Sporting CP":"Sp Lisbon","Sporting Lizbon":"Sp Lisbon","Sporting Lisbon":"Sp Lisbon"},
    "F1":{"Paris Saint Germain":"Paris SG","PSG":"Paris SG","Paris Saint-Germain":"Paris SG"},
    "D1":{"Bayern Münih":"Bayern Munich","Borussia Dortmund":"Dortmund","Bayer Leverkusen":"Leverkusen"},
}

def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold().replace("ı","i")) if c.isalnum())

def team(league,name,aliases):
    lookup={norm(k):norm(v) for k,v in {**EXTRA.get(league,{}),**aliases.get(league,{})}.items()}
    v=norm(name)
    for _ in range(3):
        v=lookup.get(v,v)
    return v

def standard(m,o):
    k=norm(m)
    opt=norm(o)
    if k in {"macsonucu","ms","1x2"} and re.fullmatch("(ms)?[1x2]",opt):
        return "Maç sonucu",opt[-1].upper()
    if k in {"karsilikligol","karsilikligolvarmi","kg","kgvaryok"} and opt in ("var","yok","kgvar","kgyok"):
        return "Karşılıklı gol",opt[-3:].title()
    if k in {"iyms","1yarimacsonucu","ilkyarimacsonucu"} and re.fullmatch("[1x2]{2}",opt):
        return "İY/MS","/".join(opt.upper())
    if k in {"1yarive2yaridakarsilikligololur","1yarive2yarikarsilikligololurmu","1yari2yarikg"}:
        return "İki yarıda karşılıklı gol",o
    line=re.findall(r"(?<!\d)\d{1,2}[.,]5(?!\d)",m+" "+o)
    if line and len({i.replace(",",".") for i in line})==1 and re.fullmatch(r"(?:\d{1,2}5)?(?:alt|ust)",opt):
        stripped=norm(re.sub(r"\d{1,2}[.,]5","",m))
        label=line[0].replace(".",",")
        side="Üst" if opt.endswith("ust") else "Alt"
        if stripped in ("altust","altiustu","toplamgol","toplamgolaltust","golaltust"):
            return label+" gol",side
        if stripped in ("toplamkorneraltiustu","korneraltust","toplamkorneraltust","toplamkorner"):
            return label+" korner",side
    return m,o

def key(f):
    return tuple(f[k] for k in FIELDS)

def kickoff(f):
    return datetime.strptime(f["date"]+" "+f["time"],"%Y-%m-%d %H:%M").replace(tzinfo=TR)

def fixtures(state,now):
    day=now.date().isoformat()
    if state["day"]!=day or datetime.fromisoformat(state["generated"]).astimezone(TR).date()!=now.date():
        raise ValueError("RC13 raporu bugüne ait değil")
    out=[]
    for rec in state["today"]:
        f={k:clean(rec["fixture"][k]) for k in FIELDS}
        cap=datetime.fromisoformat(rec["captured"])
        if (rec.get("example") or f["date"]!=day or not cap.tzinfo or cap>now or
                cap>=kickoff(f) or rec["protocol"]!=state["protocol"] or not rec["q"]):
            raise ValueError("RC13 kaydı doğrulanamadı")
        out.append(f)
    return sorted(out,key=key)

def match(r,games,aliases):
    hit=[]
    for i,f in enumerate(games):
        if r["kick"] is not None and kickoff(f)!=r["kick"]:
            continue
        league=f["league_code"]
        if all(team(league,r[k],aliases) and team(league,r[k],aliases)==team(league,f[k],aliases) for k in ("home","away")):
            hit.append(i)
    return hit[0] if len(hit)==1 else None

def build(games,now,aliases,previous=None,reader=collect,preview=False):
    pending=[f for f in games if kickoff(f)>now]
    if pending:
        with ThreadPoolExecutor(5) as pool:
            fetched=dict(zip(PAGES,pool.map(lambda s:reader(s,now),PAGES)))
    else:
        fetched={s:([],dict(mode="—",status="Bekleyen maç yok",rejected=0)) for s in PAGES}
    # Nesine provides no kickoff. Verify the same external event and both team names.
    ids=defaultdict(set)
    pairs={}
    for site,(rows,_) in fetched.items():
        for idx,r in enumerate(rows):
            i=match(r,pending,aliases)
            pairs[site,idx]=i
            if r["kick"] and r["eid"]:
                ids[r["eid"]].add((r["kick"],i))
    statuses={}
    offers=defaultdict(dict)
    stamp=now.isoformat(timespec="seconds")
    for site,(rows,status) in fetched.items():
        statuses[site]=dict(status,read=len(rows),linked=0,unverified=0)
        for idx,r in enumerate(rows):
            i=pairs[site,idx]
            if i is None:
                continue
            f=pending[i]
            if not r["kick"] and ids[r["eid"]]!={(kickoff(f),i)}:
                statuses[site]["unverified"]+=1
                continue
            market,option=standard(r["market"],r["option"])
            ident=(site,market,option)
            bucket=offers[key(f)]
            item=dict(site=site,market=market,option=option,unit=r["unit"],value=r["value"],
                      observed=r.get("observed",stamp))
            if ident not in bucket:
                bucket[ident]=item
            elif bucket[ident]!=item:
                bucket[ident]=None  # ambiguous duplicate, never sum
    old={}
    if previous and not previous.get("preview") and previous.get("day")==str(now.date()):
        old={key(x):x for x in previous["matches"]}
    matches=[]
    for f in games:
        started=kickoff(f)<=now
        rows=[r for r in offers[key(f)].values() if r]
        if started and not preview:
            rows=[r for r in old.get(key(f),{}).get("rows",[]) if
                  r["site"] in PAGES and datetime.fromisoformat(r["observed"])<kickoff(f)]
        else:
            for r in rows:
                statuses[r["site"]]["linked"]+=1
        matches.append(dict(f,started=started,rows=rows))
    return dict(day=str(now.date()),generated=stamp,preview=preview,matches=matches,sources=statuses)

def csv_text(d):
    f=io.StringIO()
    writer=csv.writer(f)
    writer.writerow(["Tarih","Saat","Lig","Ev sahibi","Deplasman","Market","Seçenek","Kaynak","Ölçü","Değer","Gözlem","Durum"])
    for m in d["matches"]:
        for r in m["rows"]:
            cells=[*key(m),r["market"],r["option"],r["site"],r["unit"],r["value"],r["observed"],
                   "Örnek" if d["preview"] else "Maç öncesi arşiv" if m["started"] else "Maç öncesi"]
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in cells])
    return "\ufeff"+f.getvalue()

def put(path,text):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(text,encoding="utf8")
    tmp.replace(path)

def nav(s,rc=False):
    if 'href="piyasa.html"' in s:
        return s
    mark="<nav>" if rc else '<a class="navbutton" href="daily-picks.html">'
    link='<a class="navbutton" href="piyasa.html">Piyasa Tahminleri</a> '
    if mark not in s:
        raise ValueError("Sekme konumu bulunamadı")
    return s.replace(mark,mark+link if rc else link+mark,1)

def published(now):
    """Use the published Package3 fixtures, regardless of RC13 selection or protocol."""
    day=str(now.date())
    status=json.loads((DOC/'production4-status.json').read_text(encoding='utf8'))
    pub=json.loads((DOC/'fixture-publication.json').read_text(encoding='utf8'))
    if status['date']!=day or pub['date']!=day or status['model']!='v4-package3-integrated-production':
        raise ValueError('Yayın tarihi veya sürümü uyumsuz')
    keys={tuple(k) for k in pub['matches']}
    skipped={tuple(k) for k,reason in status['skipped']}
    if len(keys)!=len(pub['matches']) or len(keys)!=status['candidates']:
        raise ValueError('Yayın adayı uyuşmazlığı')
    if status['published']==0 and not (keys-skipped):
        return []
    archive=json.loads((Path('production4_archive')/(day+'.json')).read_text(encoding='utf8'))
    games=[]
    for k in sorted(keys-skipped):
        rec=archive['|'.join(k)]
        f={n:rec['fixture'][n] for n in FIELDS}
        t=datetime.fromisoformat(rec['captured_at'])
        if (rec['model_version']!=status['model'] or f['date']!=day or not t.tzinfo or
            t>now or t>=kickoff(f) or (f['league_code'],f['home'],f['away'])!=k):
            raise ValueError('Geçersiz yayın kaydı')
        games.append(f)
    if len(games)!=status['published']:
        raise ValueError('Eksik yayın kaydı')
    return sorted(games,key=key)

def run(clock=lambda:datetime.now(TR),reader=collect):
    from piyasa_view import render
    now=clock()
    if (DOC/"production4-status.json").exists() or (DOC/"fixture-publication.json").exists():
        games=published(now)
        state={"protocol":"Package3-publication-v1"}
    else:
        state=json.loads((DOC/"rc13-status.json").read_text(encoding="utf8"))
        games=fixtures(state,now)
    aliases=json.loads(Path("team_aliases.json").read_text(encoding="utf8"))
    path=DOC/"piyasa.json"
    try:
        prev=json.loads(path.read_text(encoding="utf8"))
        if prev.get("protocol")!=state["protocol"]:
            prev=None
    except (OSError,ValueError,AttributeError):
        prev=None
    data=build(games,now,aliases,prev,reader)
    finished=clock()
    if finished.date()!=now.date():
        raise ValueError("Gün değişti")
    for game in data["matches"]:
        if not game["started"] and kickoff(game)<=finished:
            game.update(started=True,rows=[])
    data["protocol"]=state["protocol"]
    files={DOC/"piyasa.html":render(data),path:json.dumps(data,ensure_ascii=False,indent=2),
           DOC/"piyasa.csv":csv_text(data)}
    for name in ("index.html","rc13.html"):
        html=DOC/name
        if name=="rc13.html" and not html.exists():
            continue
        old=html.read_text(encoding="utf8")
        if name=="rc13.html" and '<nav>' not in old and 'href="piyasa.html"' not in old:
            continue
        files[html]=nav(old,name=="rc13.html")
    for p,s in files.items():
        put(p,s)
    print("Piyasa Tahminleri",len(games),"maç",sum(bool(x["rows"]) for x in data["matches"]),"verili maç")
    for site,v in data["sources"].items():
        print(site,v["status"],v["linked"])
    return data

if __name__=="__main__":
    run()
