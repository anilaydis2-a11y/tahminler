"""Public audit of original reference forecasts; no changes to prediction models."""
import csv, json, math, html
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timedelta
import markets
import result_lookup as rl

def collect(cfg, data='data', archive='predictions', now=None):
    now=now or datetime.now(markets.TR)
    live=rl.load(); idx=defaultdict(list); rows=[]; snapshots={}
    for lg in cfg['leagues']:
        for m in markets.load_history(data,lg['code']):
            idx[lg['code'],m['date'],m['home'],m['away']].append(m)
    for path in sorted(Path(archive).glob('*.json')):
        for item in json.loads(path.read_text(encoding='utf-8')).values():
            f=item['fixture']
            try:
                kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR)
                cap=datetime.fromisoformat(item['captured_at'])
                if cap.tzinfo is None or cap>=kick or cap>now: continue
            except (ValueError,KeyError,TypeError): continue
            key=(f['league_code'],kick.astimezone(markets.UK).date(),f['home'],f['away'])
            if key not in snapshots or cap<snapshots[key][0]: snapshots[key]=(cap,kick,item)
    def outcome(h,a): return '1' if h>a else '2' if h<a else 'X'
    for key,(cap,kick,item) in sorted(snapshots.items(),key=lambda x:x[1][1],reverse=True):
        f=item['fixture']; p=item['prediction']; ms=idx[key]; m=rl.resolve(live,f,ms) if kick<now else None
        
        events=[('1X2',p['1x2'],outcome(m['hg'],m['ag']) if m else None),('BTTS',p['btts'],('yes' if min(m['hg'],m['ag'])>0 else 'no') if m else None),('HTFT',p['htft'],outcome(m['hh'],m['ah'])+'/'+outcome(m['hg'],m['ag']) if rl.half_ok(m) else None),('AH -0.5',p['ah'],('home_minus_0_5' if m['hg']>m['ag'] else 'away_plus_0_5') if m else None)]
        for line,q in p['ou'].items(): events.append(('OU '+line,q,('over' if m['hg']+m['ag']>float(line) else 'under') if m else None))
        corners=m['hc']+m['ac'] if m and all(v is not None and v>=0 for v in (m['hc'],m['ac'])) else None
        if p.get('corners'):
            for line in ('8.5','9.5','10.5'):
                k=line.replace('.','_'); c=p['corners']; events.append(('CORNER '+line,{'over':c['over_'+k],'under':c['under_'+k]},('over' if corners>float(line) else 'under') if corners is not None else None))
        for market,q,y in events:
            if not q or not all(math.isfinite(v) and 0<=v<=1 for v in q.values()) or abs(sum(q.values())-1)>1e-6: continue
            best=max(q,key=q.get); status=('Doğru' if best==y else 'Yanlış') if y in q else ('Veri eksik' if m else 'Bekleyen/eşleşmeyen')
            rows.append(dict(date=f['date'],time=f['time'],league=item.get('league',key[0]),home=f['home'],away=f['away'],market=market,prediction=best,probability=q[best],actual=y or '',status=status,score=f"{m['hg']}–{m['ag']}" if m else '',half=f"{m['hh']}–{m['ah']}" if rl.half_ok(m) else '',corners=corners,captured_at=cap.isoformat(),version=item.get('model_version','unknown')))
    return rows

PAGE='''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Gerçekleşen Tahminler</title><style>body{font:15px system-ui;background:#f4f6fa;color:#17243a;max-width:1200px;margin:24px auto;padding:16px}section,article{background:white;border:1px solid #ddd;border-radius:12px;padding:16px;margin:14px 0;overflow:auto}label{display:inline-grid;margin:6px;gap:4px}input,select,button{font:inherit;padding:8px;border:1px solid #ccc;border-radius:7px}table{width:100%;border-collapse:collapse}td,th{padding:8px;text-align:left;border-bottom:1px solid #eee}a{color:#245db2}.yes{color:#13743b}.no{color:#b42318}.wait{color:#667085}</style><a href="index.html">Ana sayfa</a> · <a href="reports.html">Raporlar ve Analizler</a><h1>Gerçekleşen Tahminler</h1><p>Maç öncesi arşivlenen referans modelinin her çizgide en yüksek olasılıklı sonucu değerlendirilir. Bekleyen, eşleşmeyen ve eksik veriler isabet hesabına katılmaz. Aynı maçın pazarları bağımsız değildir.</p><section><label>Dönem<select id="period"><option value="1">Seçilen gün</option><option value="7">Son 7 gün</option><option value="30">Son 30 gün</option><option value="0">Tümü</option></select></label><label>Bitiş tarihi<input type="date" id="day"></label><label>Lig<select id="league"><option value="">Tümü</option></select></label><label>Takım<input id="team" type="search"></label><label>Pazar<select id="market"><option value="">Tümü</option></select></label><label>Durum<select id="status"><option value="">Tümü</option><option>Doğru</option><option>Yanlış</option><option>Bekleyen/eşleşmeyen</option><option>Veri eksik</option></select></label><p id="summary" role="status"></p><div id="byMarket"></div><a href="realized-predictions.csv" download>Tüm kayıtlar CSV</a></section><main id="matches"></main><script type="application/json" id="data">PAYLOAD</script><script>
const D=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id);$('day').value=D.today;for(const [id,key] of [['league','league'],['market','market']])for(const v of [...new Set(D.rows.map(r=>r[key]))].sort())$(id).add(new Option(v,v));const label=v=>({'1':'Ev sahibi','2':'Deplasman','X':'Beraberlik',over:'Üst',under:'Alt',yes:'Var',no:'Yok',home_minus_0_5:'Ev -0.5',away_plus_0_5:'Dep +0.5'}[v]||v||'—');function node(tag,text,parent,cls){const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;parent.append(n);return n}function table(parent,headers,rows){const t=node('table','',parent);const h=t.insertRow();headers.forEach(v=>node('th',v,h));for(const row of rows){const tr=t.insertRow();row.forEach((v,i)=>node('td',v,tr,i===row.length-1?(v==='Doğru'?'yes':v==='Yanlış'?'no':''):''))}}function render(){const days=Number($('period').value),end=$('day').value||D.today,start=new Date(end+'T00:00:00Z');start.setUTCDate(start.getUTCDate()-Math.max(0,days-1));const low=start.toISOString().slice(0,10),q=$('team').value.toLocaleLowerCase('tr');const rs=D.rows.filter(r=>(!days||(r.date>=low&&r.date<=end))&&(!$('league').value||r.league===$('league').value)&&(!$('market').value||r.market===$('market').value)&&(!q||(r.home+' '+r.away).toLocaleLowerCase('tr').includes(q)));const stats=a=>{const y=a.filter(r=>r.status==='Doğru').length,n=a.filter(r=>r.status==='Yanlış').length;return [y,n,a.length-y-n,y+n?(100*y/(y+n)).toFixed(1)+'%':'—']};const [y,n,w,p]=stats(rs);$('summary').textContent=`Doğru: ${y} · Yanlış: ${n} · Bekleyen/eksik: ${w} · İsabet: ${p}`;$('byMarket').replaceChildren();table($('byMarket'),['Pazar','Doğru','Yanlış','Bekleyen/eksik','İsabet'],[...new Set(rs.map(r=>r.market))].sort().map(k=>[k,...stats(rs.filter(r=>r.market===k))]));const root=$('matches');root.replaceChildren();const groups=new Map();for(const r of rs.filter(r=>!$('status').value||r.status===$('status').value)){const k=JSON.stringify([r.date,r.league,r.home,r.away]);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r)}for(const a of groups.values()){const r=a[0],c=node('article','',root);node('h2',r.home+' – '+r.away,c);node('p',r.date+' · '+r.time+' · '+r.league+' · MS: '+(r.score||'—')+' · İY: '+(r.half||'—')+' · Korner: '+(r.corners??'—'),c);table(c,['Pazar','Tahmin','Olasılık','Gerçekleşen','Durum'],a.map(v=>[v.market,label(v.prediction),(100*v.probability).toFixed(1)+'%',label(v.actual),v.status]))}if(!groups.size)node('p','Seçilen filtrelerde kayıt yok.',root)}for(const id of ['period','day','league','team','market','status'])$(id).addEventListener('input',render);render();</script></html>'''

def run(cfg,data='data',archive='predictions'):
    rows=collect(cfg,data,archive); groups=defaultdict(list); counts=defaultdict(int)
    for r in rows:
        counts[r['status']]+=1
        if r['status'] in ('Doğru','Yanlış'): groups[r['version'],r['market']].append(r)
    summary=[dict(version=k[0],market=k[1],n=len(a),accuracy=sum(r['status']=='Doğru' for r in a)/len(a)) for k,a in sorted(groups.items())]
    return dict(counts=dict(counts),rows=summary,details=rows)

if __name__=='__main__':
    result=run(json.loads(Path('config.json').read_text(encoding='utf-8'))); rows=result['details']; docs=Path('docs');docs.mkdir(exist_ok=True)
    fields='date time league home away market prediction probability actual status score half corners captured_at version'.split()
    with (docs/'realized-predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    (docs/'live-audit.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    payload=json.dumps(dict(rows=rows,today=datetime.now(markets.TR).date().isoformat()),ensure_ascii=False).replace('<','\\u003c')
    (docs/'live-audit.html').write_text(PAGE.replace('PAYLOAD',payload),encoding='utf-8')
