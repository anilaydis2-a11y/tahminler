"""First generated pre-kickoff recommendation snapshots; no historical backfill."""
import csv, json, html
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
import markets
import result_lookup as rl

ARCHIVE=Path('predictions/daily_picks/snapshots.json')

def capture(entries, now, path=ARCHIVE):
    path.parent.mkdir(parents=True,exist_ok=True)
    saved=json.loads(path.read_text()) if path.exists() else {}
    for item,kick,rows in entries:
        if not now<kick or kick.date()!=now.date(): continue
        f=item['fixture']
        for market,label,p in rows:
            key=json.dumps([f[k] for k in ('league_code','date','home','away')]+[market,label],ensure_ascii=False)
            saved.setdefault(key,dict(fixture=f,league=item['league'],market=market,option=label,probability=p,captured_at=now.isoformat(),kickoff=kick.isoformat()))
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(path)

def settle(r,m):
    if m is None: return None
    h,a=m['hg'],m['ag']; outcome=lambda h,a:'1' if h>a else '2' if h<a else 'X'
    k=r['market']; opt=r['option']
    if k=='Maç sonucu': return opt=={'1':'Ev sahibi','2':'Deplasman','X':'Beraberlik'}[outcome(h,a)]
    if k=='Karşılıklı gol': return opt==('Var' if min(h,a)>0 else 'Yok')
    if k=='İlk yarı ve maç sonucu': return opt==outcome(m['hh'],m['ah'])+'/'+outcome(h,a) if rl.half_ok(m) else None
    if k=='Toplam gol': total=h+a
    elif k=='Toplam korner':
        if not rl.pair([m.get('hc'),m.get('ac')]): return None
        total=m['hc']+m['ac']
    else: return None
    threshold,side=opt.split(); return (total>float(threshold.replace(',','.')))==(side=='Üst')

def build(now=None):
    now=now or datetime.now(markets.TR); docs=Path('docs'); docs.mkdir(exist_ok=True)
    saved=json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else {}; idx=defaultdict(list)
    for lg in json.loads(Path('config.json').read_text())['leagues']:
        for m in markets.load_history('data',lg['code']): idx[lg['code'],m['date'],m['home'],m['away']].append(m)
    live=rl.load(); rows=[]
    for r in saved.values():
        f=r['fixture']; kick=datetime.fromisoformat(r['kickoff']); cap=datetime.fromisoformat(r['captured_at'])
        if not cap<kick or cap>now: continue
        m=rl.resolve(live,f,idx[f['league_code'],kick.astimezone(markets.UK).date(),f['home'],f['away']]) if kick<now else None
        y=settle(r,m); status='Doğru' if y is True else 'Yanlış' if y is False else 'Veri eksik' if m else 'Bekliyor' if kick>=now else 'Sonuç bekleniyor/eşleşmedi'
        p=r['probability']; band='80–85' if p<.85 else '85–90' if p<.90 else '90–95' if p<.95 else '95–100'
        rows.append(dict(date=f['date'],time=f['time'],league=r['league'],home=f['home'],away=f['away'],market=r['market'],option=r['option'],probability=p,band=band,status=status,captured_at=r['captured_at']))
    fields='date time league home away market option probability band status captured_at'.split()
    with (docs/'daily-picks-performance.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    payload=json.dumps(dict(rows=rows,today=now.date().isoformat()),ensure_ascii=False).replace('<','\\u003c')
    (docs/'daily-picks-performance.html').write_text(PAGE.replace('__DATA__',payload),encoding='utf-8')
    print('Daily picks performance:',len(rows))

PAGE='''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Günün Önerileri Performansı</title><style>body{font:15px system-ui;max-width:1200px;margin:24px auto;padding:12px;color:#17243a;background:#f4f6fa}section{background:white;padding:16px;border-radius:12px;margin:12px 0;overflow:auto}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}select,input{padding:8px;margin:5px}a{color:#245db2}</style><a href="reports.html">Raporlar ve Analizler</a> · <a href="daily-picks.html">Günün Önerileri</a><h1>Günün Önerileri Performansı</h1><p>İlk oluşturulan maç öncesi %80 üzeri öneri saklanır. Eski tahminler geriye dönük eklenmez. Eksik ve bekleyen sonuçlar isabet hesabına girmez. Aynı maçtaki seçenekler bağımsız değildir.</p><section><label>Dönem <select id="period"><option value="1">Günlük</option><option value="7">7 gün</option><option value="30" selected>30 gün</option></select></label><label>Bitiş <input type="date" id="day"></label><label>Lig <select id="league"><option value="">Tümü</option></select></label><label>Bahis <select id="market"><option value="">Tümü</option></select></label><p id="summary"></p><a href="daily-picks-performance.csv" download>CSV indir</a></section><section id="groups"></section><section id="details"></section><script type="application/json" id="data">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent),$=x=>document.getElementById(x);$('day').value=D.today;for(const k of ['league','market'])for(const v of [...new Set(D.rows.map(r=>r[k]))].sort())$(k).add(new Option(v,v));function node(t,s,p){let n=document.createElement(t);n.textContent=s;p.append(n);return n}function table(p,h,rs){let t=node('table','',p);h.forEach(x=>node('th',x,t.insertRow? (t.rows[0]||t.insertRow()):t));for(const r of rs){let tr=t.insertRow();r.forEach(x=>node('td',x,tr))}}function stats(a){let y=a.filter(r=>r.status==='Doğru').length,n=a.filter(r=>r.status==='Yanlış').length,e=a.filter(r=>r.status==='Veri eksik').length;return [a.length,y,n,a.length-y-n-e,e,y+n?(100*y/(y+n)).toFixed(1)+'%':'-',a.length?(100*(y+n)/a.length).toFixed(1)+'%':'-']}function render(){let end=$('day').value||D.today,start=new Date(end+'T00:00:00Z');start.setUTCDate(start.getUTCDate()-Number($('period').value)+1);let a=D.rows.filter(r=>r.date>=start.toISOString().slice(0,10)&&r.date<=end&&(!$('league').value||r.league===$('league').value)&&(!$('market').value||r.market===$('market').value));let s=stats(a);$('summary').textContent=`Toplam ${s[0]} · Doğru ${s[1]} · Yanlış ${s[2]} · Bekleyen ${s[3]} · Eksik ${s[4]} · İsabet ${s[5]} · Sonuç kapsamı ${s[6]}`;let g=$('groups');g.replaceChildren();for(const [k,title] of [['band','Olasılık aralığı'],['league','Lig'],['market','Bahis'],['date','Gün']]){node('h2',title,g);let keys=k==='band'?['80–85','85–90','90–95','95–100']:[...new Set(a.map(r=>r[k]))].sort();table(g,[title,'Toplam','Doğru','Yanlış','Bekleyen','Eksik','İsabet','Kapsam'],keys.map(v=>[v,...stats(a.filter(r=>r[k]===v))]))}let d=$('details');d.replaceChildren();node('h2','Kayıtlar',d);table(d,['Tarih','Maç','Bahis','Seçenek','Olasılık','Durum'],a.map(r=>[r.date+' '+r.time,r.home+' – '+r.away,r.market,r.option,(100*r.probability).toFixed(1)+'%',r.status]));if(!a.length)node('p','Henüz kayıt yok.',d)}for(const k of ['day','period','league','market'])$(k).addEventListener('input',render);render();</script></html>'''
if __name__=='__main__': build()
