"""Operational candidate page. No promotion or modification of frozen archives."""
import json, html, hashlib, math
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import joblib
import package3 as p
import rc1
D=Path('docs'); A=Path('final4_archive'); TR=ZoneInfo('Europe/Istanbul')
def atomic(path, value):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(value,encoding='utf-8'); tmp.replace(path)
def validate(q):
    assert set(q)==set(p.LABELS)
    for k,v in q.items():
        assert set(v)==set(p.LABELS[k]) and all(math.isfinite(x) and 0<=x<=1 for x in v.values()) and abs(sum(v.values())-1)<1e-8
    for ks in (p.GOALS[2:],p.CORNERS): assert all(q[a]['over']>=q[b]['over']-1e-10 for a,b in zip(ks,ks[1:]))
    assert q['BTTS']['yes']<=q['OU1.5']['over']+1e-10
    for k in p.LABELS['1X2']: assert abs(sum(q['HTFT'][h+'/'+k] for h in p.LABELS['1X2'])-q['1X2'][k])<1e-8

def main():
    rc1.audit(); A.mkdir(exist_ok=True); now=datetime.now(TR); day=str(now.date()); pub=json.loads((D/'fixture-publication.json').read_text()); assert pub['date']==day,'Publication is stale'
    protocol=json.loads((p.A/'protocol.json').read_text()); assert p.sha(p.A/'models.joblib')==protocol['model_sha']; digest=p.sha(p.A/'protocol.json'); bundle=joblib.load(p.A/'models.joblib'); records,_=p.load(); hist=[r for r in records if r[1]<now.date() and r[0] in p.CODES]; seen={(r[0],t) for r in hist for t in r[2:4]}; items=json.loads((Path('predictions')/(day+'.json')).read_text()) if (Path('predictions')/(day+'.json')).exists() else {}; idx={tuple(x['fixture'][k] for k in ('league_code','home','away')):x['fixture'] for x in items.values()}; pending=[]; rows=[]
    for key in map(tuple,pub['matches']):
        f=idx.get(key); dest=A/(hashlib.sha256('|'.join((day,*key)).encode()).hexdigest()+'.json')
        if not f or key[0] not in p.CODES: rows.append(dict(key=key,status='missing_fixture')); continue
        kick=datetime.fromisoformat(day+'T'+f['time']).replace(tzinfo=TR)
        if dest.exists():
            r=json.loads(dest.read_text()); assert r['protocol']==digest and datetime.fromisoformat(r['captured'])<datetime.fromisoformat(r['kickoff']); validate(r['probabilities']); rows.append(dict(key=key,status='archived',**r)); continue
        if datetime.now(TR)>=kick: rows.append(dict(key=key,status='started')); continue
        if any((key[0],t) not in seen for t in key[1:]): rows.append(dict(key=key,status='missing_history')); continue
        pending.append((key,f,kick,dest,(key[0],now.date(),key[1],key[2],'2627',(0,0,None,None,None,None,None,None,None,None))))
    if pending:
        z=p.features(sorted(hist+[x[-1] for x in pending])); z=z[z.date==day].set_index(['league','home','away'])
        for key,f,kick,dest,_ in pending:
            q=p.predict(bundle,z.loc[key].to_dict())['integrated']; validate(q); captured=datetime.now(timezone.utc)
            if captured>=kick: rows.append(dict(key=key,status='started')); continue
            r=dict(fixture=f,kickoff=kick.isoformat(),captured=captured.isoformat(),protocol=digest,probabilities=q)
            with dest.open('x') as out: json.dump(r,out,allow_nan=False)
            rows.append(dict(key=key,status='archived',**r))
    manifest={x.name:p.sha(x) for x in A.glob('*.json') if x.name!='manifest.json'}; mp=A/'manifest.json'; old=json.loads(mp.read_text()) if mp.exists() else {}; assert all(manifest.get(k)==v for k,v in old.items()); atomic(mp,json.dumps(manifest,indent=2))
    atomic(D/'final4.json',json.dumps(dict(date=day,model='Package3 integrated',rows=rows),ensure_ascii=False,indent=2)); esc=html.escape; body=['<meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>V4 aday motor</title><style>body{font:16px system-ui;max-width:900px;margin:24px auto;padding:16px}article{border:1px solid #aaa;padding:16px;margin:12px 0}table{width:100%;border-collapse:collapse}td{padding:6px;border-bottom:1px solid #ddd}</style><h1>V4 aday tahmin motoru</h1><p>Bağımsız doğrulaması tamamlanmadı. Ana motor değişmedi. Piyasa oranı kullanılmıyor.</p><a href="index.html">Ana sayfa</a> · <a href="package3.html">Performans</a> · <a href="fixture-reliability.html">Fikstür</a>',f'<p>{day} — {sum(r["status"]=="archived" for r in rows)}/{len(rows)} aday tahmin</p>']
    for r in rows:
        body.append('<article><h2>'+esc(' – '.join(r['key'][1:]))+'</h2><p>'+esc(r['status'])+'</p>')
        if 'probabilities' in r:
            body.append('<table>');
            for k,v in r['probabilities'].items(): body.append('<tr><td>'+esc(k)+'</td><td>'+esc(' | '.join(f'{a}: %{b*100:.1f}' for a,b in sorted(v.items(),key=lambda x:-x[1])))+'</td></tr>')
            body.append('</table>')
        body.append('</article>')
    atomic(D/'final4.html',''.join(body)); print('Final candidate:',len(rows),'published fixtures')
if __name__=='__main__':main()
