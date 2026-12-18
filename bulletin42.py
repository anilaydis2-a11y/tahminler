"""Separate rolling bulletin; never edits frozen daily predictions."""
import json,html,hashlib
from pathlib import Path
from datetime import datetime,timedelta
import joblib
from unittest.mock import patch
import package3 as p
import final4,production4,markets,fixture_engine,report,player_absence,rc1,main
D=Path('docs'); A=Path('bulletin42_archive'); TR=p.TR

def days(day):
    return [day+timedelta(days=i) for i in range({4:4,5:3,6:2}.get(day.weekday(),1))]

def kickoff(f):return datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=TR)
def key(f):return (f['date'],f['league_code'],f['home'],f['away'])
def save(item,now,protocol):
    f=item['fixture']; k=key(f); dest=A/hashlib.sha256('|'.join(k).encode()).hexdigest();dest.mkdir(parents=True,exist_ok=True)
    if now>=kickoff(f):return
    record=dict(item=item,captured_at=now.isoformat(),protocol=protocol)
    first=dest/'first.json'
    if not first.exists():
        with first.open('x') as out:json.dump(record,out,allow_nan=False)
    with (dest/(now.strftime('%Y%m%dT%H%M%S%f')+'.json')).open('x') as out:json.dump(record,out,allow_nan=False)

def render(items,window,now,notes):
    h=html.escape
    for picks,name in [(False,'bulletin.html'),(True,'bulletin-picks.html')]:
        body=['<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><style>'+report.CSS+'[hidden]{display:none!important}</style><header><a href="index.html">Ana sayfa</a> · <a href="bulletin.html">Bülten</a> · <a href="bulletin-picks.html">Bülten önerileri</a><h1>'+('Bülten Önerileri' if picks else 'Çok Günlü Bülten')+'</h1><p>V4 Package3 Integrated · '+h(now.isoformat())+'</p></header><p>Gelecek maçlar mevcut tamamlanmış geçmişle hesaplanır. Bugünkü maçlar aktif günlük arşivden alınır. Bağımsız fikstür tamlığı doğrulanmadı.</p><label>Tarih <select id="day"><option value="">Tümü</option>'+''.join(f'<option>{d}</option>' for d in window)+'</select></label>']
        for x in sorted(items,key=lambda x:(x['fixture']['date'], -max([r[2] for r in report.high_probability_options(x)] or [0]) if picks else x['fixture']['time'])):
            f=x['fixture']; rows=report.high_probability_options(x)
            if picks and not rows:continue
            content=''.join(report.line(m+' · '+label,v) for m,label,v in rows) if picks else report.simple_markets(x['prediction'])
            body.append(f'<article class="card" data-day="{f["date"]}" data-kick="{kickoff(f).isoformat()}"><h2>{h(f["home"])} – {h(f["away"])}</h2><p>{h(f["date"])} · {h(f["time"])} · {h(x["league"])}</p>{content}{player_absence.panel(x)}</article>')
        body.append('<p id="count"></p><details><summary>Fikstür kaynak denetimi</summary><pre>'+h(json.dumps(notes,ensure_ascii=False,indent=2))+'</pre></details><script>function refresh(){let n=0;for(const c of document.querySelectorAll("[data-kick]")){c.hidden=Date.parse(c.dataset.kick)<=Date.now()||!!day.value&&c.dataset.day!==day.value;if(!c.hidden)n++;}document.getElementById("count").textContent=n+" karşılaşma";}document.getElementById("day").onchange=refresh;refresh();setInterval(refresh,1000);</script></html>')
        final4.atomic(D/name,''.join(body))

def run():
    rc1.audit(); now=datetime.now(TR); today=now.date(); window=days(today); cfg=json.loads(Path('config.rc1.json').read_text()); protocol=p.sha(p.A/'protocol.json'); items=[]; notes=[]; A.mkdir(exist_ok=True); (A/'README.txt').touch()
    pub=json.loads((D/'fixture-publication.json').read_text()); assert pub['date']==str(today)
    path=production4.A/(str(today)+'.json'); saved=json.loads(path.read_text()) if path.exists() else {}; status=json.loads((D/'production4-status.json').read_text()); blocked={tuple(r[0]) for r in status['skipped']}
    for k in map(tuple,pub['matches']):
        x=saved.get('|'.join(k));
        if x and k not in blocked and kickoff(x['fixture'])>now:items.append(player_absence.attach(x,now,kickoff(x['fixture'])))
    if len(window)>1:
        bundle=joblib.load(p.A/'models.joblib'); records,_=p.load(); hist=[r for r in records if r[1]<today and r[0] in p.CODES]; seen={(r[0],t) for r in hist for t in r[2:4]}
        # Each target date is evaluated independently: no dummy result enters another day's features.
        for day in window[1:]:
            api,n=fixture_engine.fetch(day); original=markets.load_history
            with patch.object(markets,'load_history',lambda *a,**k:[r for r in original(*a,**k) if r['date']<today]):
                candidates,diag,_=main.build(cfg,'data',day,api)
            notes.append(dict(date=str(day),sources=n,leagues=diag)); pending=[]
            for x in candidates:
                f=x['fixture']; l=f['league_code']; h=f['home']; a=f['away'];
                if (l,h) in seen and (l,a) in seen:pending.append((x,(l,day,h,a,'2627',(0,0,None,None,None,None,None,None,None,None))))
                else:notes.append(dict(fixture=key(f),reason='missing_history'))
            if not pending:continue
            z=p.features(sorted(hist+[r for _,r in pending])); z=z[z.date==str(day)].set_index(['league','home','away'])
            for x,r in pending:
                q=p.predict(bundle,z.loc[(r[0],r[2],r[3])].to_dict())['integrated']; x=production4.convert(x,q); f=x['fixture']; captured=datetime.now(TR)
                if captured>=kickoff(f):continue
                x['captured_at']=captured.isoformat(); x=player_absence.attach(x,captured,kickoff(f)); save(x,captured,protocol);items.append(x)
    assert len({key(x['fixture']) for x in items})==len(items)
    render(items,window,now,notes); final4.atomic(D/'bulletin-status.json',json.dumps(dict(window=list(map(str,window)),counts={str(d):sum(x['fixture']['date']==str(d) for x in items) for d in window},external_completeness_verified=False,notes=notes),ensure_ascii=False,indent=2))
    for name in ('index.html','daily-picks.html'):
        path=D/name; s=path.read_text(); link='<p><a href="bulletin.html">Çok Günlü Bülten</a> · <a href="bulletin-picks.html">Bülten Önerileri</a></p>'; final4.atomic(path,s.replace('</header>',link+'</header>',1) if link not in s else s)
if __name__=='__main__':run()
