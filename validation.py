"""Read-only prospective validation; never promotes models or reconstructs forecasts."""
import csv, json, math, html, random
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from pathlib import Path
import markets, evaluation

def valid(p,y):
    return y in p and len(p)>1 and all(math.isfinite(v) and 0<=v<=1 for v in p.values()) and abs(sum(p.values())-1)<1e-6

def collect(cfg, now):
    index=defaultdict(list); counts=Counter(); rows=[]
    for lg in cfg['leagues']:
        for m in markets.load_history('data',lg['code']): index[(lg['code'],m['date'],m['home'],m['away'])].append(m)
    for folder,field in [('predictions',None),('selector_predictions','live_selector'),('shadow_predictions','shadow_v351')]:
        seen=set(); counts[folder+': archives']=0
        for path in sorted(Path(folder).glob('*.json')):
            for item in json.loads(path.read_text(encoding='utf-8')).values():
                counts[folder+': archives']+=1
                try:
                    f=item['fixture']; kick=datetime.fromisoformat(f['date']+'T'+f['time']).replace(tzinfo=markets.TR); cap=datetime.fromisoformat(item['captured_at']); key=(f['league_code'],kick.astimezone(markets.UK).date(),f['home'],f['away'])
                    if cap.tzinfo is None or cap>=kick or cap>now: raise ValueError('timestamp')
                except (KeyError,ValueError,TypeError): counts[folder+': invalid']+=1; continue
                if key in seen: counts[folder+': duplicate']+=1; continue
                seen.add(key)
                ms=index[key]
                if kick>=now or len(ms)!=1: counts[folder+': pending/unmatched' if len(ms)<=1 else folder+': ambiguous']+=1; continue
                m=ms[0]
                if not (0<=m['hh']<=m['hg'] and 0<=m['ah']<=m['ag']): counts[folder+': invalid result']+=1; continue
                events={k:(p,y) for k,p,y in evaluation.events(item['prediction'],m) if not k.startswith('CORNER') or min(m['hc'],m['ac'])>=0}
                counts[folder+': matched']+=1
                candidates=[]
                if field is None:
                    candidates=[(k,'Poisson',p,None,y) for k,(p,y) in events.items()]
                else:
                    for k,r in item.get(field,{}).items():
                        if k not in events: counts[folder+': missing market']+=1; continue
                        if r['model']=='Poisson': counts[folder+': fallback']+=1; continue
                        candidates.append((k,'Selector' if field=='live_selector' else r['model'],r['probabilities'],r['baseline'],events[k][1]))
                for k,name,p,b,y in candidates:
                    expected=events[k][0]
                    if set(p)!=set(expected) or not valid(p,y) or (b is not None and (set(b)!=set(p) or not valid(b,y))): counts[folder+': invalid probability']+=1; continue
                    for model,q in [(name,p)]+([('Poisson',b)] if b is not None else []):
                        rows.append(dict(date=f['date'],league=f['league_code'],home=f['home'],away=f['away'],market=k,cohort=folder,model=model,actual=y,captured_at=cap.isoformat(),kickoff=kick.isoformat(),probabilities=json.dumps(q,sort_keys=True),accuracy=int(max(q,key=q.get)==y),log_loss=-math.log(max(1e-15,q[y])),brier=sum((v-(z==y))**2 for z,v in q.items())/(2 if len(q)==2 else 1)))
    return rows,counts

def summarize(rows,now):
    summary=[]; calibration=[]; decisions=[]
    for days in (7,30,90,0):
        period=str(days) if days else 'ALL'; groups=defaultdict(list)
        for r in rows:
            if days and datetime.fromisoformat(r['date']).date()<now.date()-timedelta(days=days-1): continue
            for lg in ('ALL',r['league']): groups[(lg,r['market'],r['cohort'],r['model'])].append(r)
        for (lg,m,c,model),rs in sorted(groups.items()):
            n=len(rs); summary.append(dict(period=period,league=lg,market=m,cohort=c,model=model,n=n,**{k:sum(r[k] for r in rs)/n for k in ('accuracy','log_loss','brier')}))
            bins=defaultdict(list)
            for r in rs:
                for label,p in json.loads(r['probabilities']).items(): bins[(label,min(9,int(p*10)))].append((p,int(label==r['actual'])))
            for (label,b),vs in sorted(bins.items()): calibration.append(dict(period=period,league=lg,market=m,cohort=c,model=model,outcome=label,bin=b,n=len(vs),mean_probability=sum(v[0] for v in vs)/len(vs),observed=sum(v[1] for v in vs)/len(vs)))
            if days or model=='Poisson': continue
            base=groups.get((lg,m,c,'Poisson'),[]); lookup={(r['date'],r['league'],r['home'],r['away']):r for r in base}; blocks=defaultdict(list); bd=[]
            for r in rs:
                b=lookup.get((r['date'],r['league'],r['home'],r['away']))
                if b: blocks[r['date']].append(b['log_loss']-r['log_loss']); bd.append(b['brier']-r['brier'])
            nn=len(bd); span=(datetime.fromisoformat(max(blocks))-datetime.fromisoformat(min(blocks))).days+1 if blocks else 0; lo=hi=None; delta=sum(map(sum,blocks.values()))/nn if nn else 0
            status='Yetersiz veri'
            if nn>= (500 if lg=='ALL' else 100) and span>=30 and len(blocks)>=20 and nn==n==len(base):
                rng=random.Random(36); bs=[(sum(v),len(v)) for v in blocks.values()]; samples=[]
                for _ in range(3000):
                    draw=rng.choices(bs,k=len(bs)); samples.append(sum(x[0] for x in draw)/sum(x[1] for x in draw))
                samples.sort(); lo,hi=samples[75],samples[2924]; status='İnceleme adayı' if lo>0 and sum(bd)>=0 else 'Referansı koru'
            decisions.append(dict(league=lg,market=m,cohort=c,model=model,n=nn,span_days=span,log_loss_gain=delta,ci_low=lo,ci_high=hi,status=status))
    return summary,calibration,decisions

def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def run():
    now=datetime.now(markets.TR); rows,counts=collect(json.loads(Path('config.json').read_text()),now); s,c,d=summarize(rows,now); docs=Path('docs'); docs.mkdir(exist_ok=True)
    specs=[('matches',rows,'date league home away market cohort model actual captured_at kickoff probabilities accuracy log_loss brier'),('summary',s,'period league market cohort model n accuracy log_loss brier'),('calibration',c,'period league market cohort model outcome bin n mean_probability observed'),('decisions',d,'league market cohort model n span_days log_loss_gain ci_low ci_high status')]
    for name,rs,fields in specs: write_csv(docs/f'validation-{name}.csv',rs,fields.split())
    payload=json.dumps(dict(summary=s,calibration=c,decisions=d),ensure_ascii=False).replace('<','\\u003c')
    page='''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>V3.6 Model doğrulama</title><style>body{font:15px system-ui;background:#f4f6fa;color:#17243a;max-width:1200px;margin:24px auto;padding:16px}section{background:white;border:1px solid #ddd;border-radius:12px;padding:16px;margin:16px 0;overflow:auto}select{padding:8px;margin:6px}table{border-collapse:collapse;width:100%}td,th{padding:8px;text-align:left;border-bottom:1px solid #ddd}meter{width:100px}a{color:#245a99}</style><a href="index.html">Günlük analiz</a><h1>V3.6 · İleri dönem model doğrulaması</h1><p>Yalnızca arşivlenmiş maç öncesi tahminler. Karşılaştırmalar aynı arşiv grubunda yapılır. İkili Brier ortalama, çok sınıflı Brier toplamdır. Aday statüsü otomatik model değişikliği değildir.</p>'''
    page+='<section><h2>Veri bütünlüğü</h2><p>'+html.escape(str(dict(counts)))+'</p><p>Güncelleme: '+now.isoformat()+'</p></section><section><h2>Raporlar</h2>'+ ' · '.join(f'<a href="validation-{name}.csv" download>{name} CSV</a>' for name,_,_ in specs)+'</section>'
    page+='''<section><h2>Performans</h2><select id="period"><option value="ALL">Tüm dönem</option><option>7</option><option>30</option><option>90</option></select><select id="league"></select><select id="market"></select><div id="summary"></div></section><section><h2>Sınıf bazında kalibrasyon</h2><div id="calibration"></div></section><section><h2>Model seçim adayları (tüm dönem)</h2><div id="decisions"></div></section><script type="application/json" id="data">'''+payload+'''</script><script>const D=JSON.parse(document.getElementById('data').textContent),el=id=>document.getElementById(id);for(const [id,values] of [['league',['ALL',...new Set(D.summary.map(r=>r.league).filter(x=>x!=='ALL'))]],['market',['ALL',...new Set(D.summary.map(r=>r.market))]]])for(const v of values)el(id).add(new Option(v,v));function table(id,rows){const root=el(id);root.replaceChildren();if(!rows.length){root.textContent='Henüz yeterli sonuçlanmış kayıt yok.';return}const t=document.createElement('table'),keys=Object.keys(rows[0]);for(const r of [Object.fromEntries(keys.map(k=>[k,k])),...rows]){const tr=t.insertRow();for(const k of keys){const cell=tr.insertCell();cell.textContent=typeof r[k]==='number'?Number(r[k].toFixed(5)):r[k]??'—';if(k==='mean_probability'||k==='observed'){const m=document.createElement('meter');m.min=0;m.max=1;m.value=r[k];cell.append(' ',m)}}}root.append(t)}function render(){const filter=r=>r.league===el('league').value&&(el('market').value==='ALL'||r.market===el('market').value);for(const k of ['summary','calibration','decisions'])table(k,D[k].filter(r=>filter(r)&&(k==='decisions'||r.period===el('period').value)))}for(const id of ['period','league','market'])el(id).onchange=render;render()</script></html>'''
    (docs/'validation.html').write_text(page,encoding='utf-8'); print(dict(counts),len(rows))
if __name__=='__main__': run()
