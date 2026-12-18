"""Verified manual absence input; no inference from cards or missing lineups."""
import json, math, html
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse

KINDS={'injury','suspension','excluded'}
def load(fixture, now, kickoff, path=Path('player_absences.json')):
    try: rows=json.loads(path.read_text())
    except (OSError,ValueError): return []
    if not isinstance(rows,list): return []
    out={}
    for r in rows:
        try:
            if any(r[k]!=fixture[k] for k in ('date','league_code','home','away')): continue
            if r['team'] not in (fixture['home'],fixture['away']) or r['kind'] not in KINDS or r['confirmed'] is not True: continue
            observed=datetime.fromisoformat(r['observed_at']); expires=datetime.fromisoformat(r['expires_at'])
            if not observed<=now<kickoff or not now<expires: continue
            u=urlparse(r['source']); assert u.scheme=='https' and u.netloc
            assert isinstance(r['player'],str) and r['player'].strip()
            out[(r['team'],r['player'].casefold())]={k:r[k] for k in ('team','player','kind','source','observed_at','expires_at')}
        except (KeyError,TypeError,ValueError,AssertionError): continue
    return list(out.values())

def attach(item,now,kickoff):
    rows=load(item['fixture'],now,kickoff)
    item['player_absence']={'records':rows,'status':'reported_unadjusted' if rows else 'unknown','probability_adjustment':False,'reason':'No independently validated player impact coefficients'}
    return item

def panel(item):
    h=html.escape; rows=item.get('player_absence',{}).get('records',[])
    if not rows: return '<p>Oyuncu eksikliği: doğrulanmış veri yok; olasılıklar değiştirilmedi.</p>'
    labels={'injury':'Sakat','suspension':'Cezalı','excluded':'Kadro dışı'}
    return '<p>Doğrulanmış olarak girilen eksiklikler (olasılıklara henüz uygulanmadı):</p><ul>'+''.join('<li>'+h(r['team'])+' – '+h(r['player'])+' – '+labels[r['kind']]+' · <a href="'+h(r['source'],quote=True)+'">Kaynak</a></li>' for r in rows)+'</ul>'
