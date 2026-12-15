"""Read-only reporting layer for frozen V3.8.9-B experiment."""
import csv,json,html,hashlib,math
from pathlib import Path
from datetime import datetime,timezone,date
from collections import defaultdict
import numpy as np
D=Path('docs'); A=Path('prospective_archive'); F=A/'protocol.json'
MARKETS=['1X2','BTTS','OU1.5','OU2.5','OU3.5','HTFT','CORNER8.5','CORNER9.5','CORNER10.5']
def write(name,rows,fields):
    with (D/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def table(rows,fields):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in fields)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(round(r.get(k),5) if isinstance(r.get(k),(float,np.floating)) else r.get(k,'')))+'</td>' for k in fields)+'</tr>' for r in rows)+'</tbody></table></div>'
def run():
    p=json.loads(F.read_text()); digest=hashlib.sha256(F.read_bytes()).hexdigest(); start=datetime.fromisoformat(p['created']); now=datetime.now(timezone.utc); days=max(0,(now-start).days); rules=p['original']; minimum=rules['minimum_matches']; weeks_min=rules['minimum_weeks']; reps=rules['bootstrap']; archives={}
    for path in sorted(A.glob('*.json')):
        if path==F:continue
        a=json.loads(path.read_text()); f=a['fixture']; k=tuple(f[x] for x in ('league_code','date','home','away')); assert k not in archives and a['protocol']==digest and start<=datetime.fromisoformat(a['captured'])<datetime.fromisoformat(a['kickoff']);archives[k]=a
    for path,h in p['hashes'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h, path
    rows=[]; seen=set(); groups=defaultdict(list); daily=defaultdict(list); rare=defaultdict(list)
    with (D/'prospective.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            k=tuple(r[x] for x in ('league','date','home','away')); m=r['market']; assert (k,m) not in seen;seen.add((k,m)); a=archives[k]; r['settled']=r['status']=='paired';r['prob']={}
            for model in ('champion','challenger'):
                v=a[model].get(m)
                if v is not None:assert all(math.isfinite(x) and 0<=x<=1 for x in v.values()) and abs(sum(v.values())-1)<1e-7
                if r['settled']:
                    y=r['actual']; assert y in v; r['prob'][model]=v
                    r[model+'_ll']=-math.log(max(1e-15,v[y]));r[model+'_correct']=int(max(v,key=v.get)==y);r[model+'_brier']=sum((x-(z==y))**2 for z,x in v.items())/(2 if len(v)==2 else 1)
                    if m=='HTFT':
                        for z in ('1/X','2/X','1/2','2/1'):rare[model,z].append((v[z],int(y==z),int(max(v,key=v.get)==z)))
            rows.append(r);groups['ALL',m].append(r);groups[r['league'],m].append(r);daily[r['date']].append(r)
    assert seen=={(k,m) for k,a in archives.items() for m in a['champion']}
    def metrics(rs):
        v=[r for r in rs if r['settled']]; n=len(v); out=dict(archive=len(rs),paired=n,missing_candidate=sum(r['status']=='missing_candidate' for r in rs),pending=sum(r['status']=='pending' for r in rs))
        for model in ('champion','challenger'):
            out[model+'_correct']=sum(r[model+'_correct'] for r in v);out[model+'_wrong']=n-out[model+'_correct'];out[model+'_accuracy']=out[model+'_correct']/n if n else ''
            for metric in ('ll','brier'):out[model+'_'+metric]=float(np.mean([r[model+'_'+metric] for r in v])) if n else ''
            bins=defaultdict(list)
            for r in v:
                q=r['prob'][model]; z=max(q,key=q.get);bins[min(9,int(q[z]*10))].append((q[z],int(z==r['actual'])))
            out[model+'_ece']=sum(abs(sum(x-y for x,y in b)) for b in bins.values())/n if n else ''
        return out
    summary=[];rng=np.random.default_rng(389)
    for (lg,m),rs in sorted(groups.items()):
        out=dict(league=lg,market=m,**metrics(rs)); blocks=defaultdict(list)
        for r in rs:
            if r['settled']:blocks[date.fromisoformat(r['date']).isocalendar()[:2]].append(r['champion_ll']-r['challenger_ll'])
        n=out['paired'];out.update(weeks=len(blocks),delta=out['champion_ll']-out['challenger_ll'] if n else '',ci_low='',ci_high='',p='',holm='',decision='Yetersiz veri')
        if days>=rules['minimum_days'] and n>=minimum and len(blocks)>=weeks_min:
            b=np.array([(sum(x),len(x)) for x in blocks.values()]); ix=rng.integers(0,len(b),size=(reps,len(b))); draws=b[ix].sum(axis=1); vals=draws[:,0]/draws[:,1];out['ci_low'],out['ci_high']=map(float,np.quantile(vals,[.025,.975])); null=(b[:,0]-out['delta']*b[:,1])[ix].sum(axis=1)/draws[:,1];out['p']=float((1+np.sum(abs(null)>=abs(out['delta'])))/(reps+1));out['decision']='Inceleme gerekli'
        summary.append(out)
    # Fixed family sizes include unavailable tests; conservative, no automatic promotion.
    for scope,total in [(True,9),(False,198)]:
        eligible=sorted([r for r in summary if (r['league']=='ALL')==scope and r['p']!=''],key=lambda r:r['p']);prev=0
        for i,r in enumerate(eligible):
            prev=max(prev,min(1,(total-i)*r['p']));r['holm']=prev;r['decision']='Olumlu sinyal; manuel inceleme' if prev<.05 and r['ci_low']>0 else 'Ustunluk kanitlanmadi'
    ds=[];cum=[]
    for day,rs in sorted(daily.items()):
        cum+=rs; a=metrics(rs); c=metrics(cum);ds.append(dict(date=day,**a,cumulative_paired=c['paired'],cumulative_champion_accuracy=c['champion_accuracy'],cumulative_challenger_accuracy=c['challenger_accuracy']))
    rr=[]
    for model in ('champion','challenger'):
        for z in ('1/X','2/X','1/2','2/1'):
            v=rare[model,z]; n=len(v);hits=sum(y*t for _,y,t in v);pred=sum(t for _,_,t in v);pos=sum(y for _,y,_ in v);rr.append(dict(model=model,outcome=z,n=n,actual=pos,predicted=pred,hits=hits,precision=hits/pred if pred else '',recall=hits/pos if pos else '',mean_probability=sum(q for q,_,_ in v)/n if n else ''))
    sf=list(summary[0]) if summary else ['league','market','archive','paired'];df=list(ds[0]) if ds else ['date','archive','paired'];rf=list(rr[0]);write('prospective-summary.csv',summary,sf);write('prospective-daily.csv',ds,df);write('prospective-rare.csv',rr,rf)
    allm=metrics(rows); cards=''.join(f'<article><small>{k}</small><strong>{v}</strong></article>' for k,v in [('Mac',len(archives)),('Kayit',len(rows)),('Eslesen',allm['paired']),('Eksik aday',allm['missing_candidate']),('Bekleyen / eksik sonuc',allm['pending']),('Takip gunu',days)])
    page='''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>V3.8.9-C</title><style>body{font:15px system-ui;background:#f4f7fb;color:#182b43;margin:24px}article{background:white;border:1px solid #d9e2ec;padding:16px;border-radius:10px}strong{display:block;font-size:28px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.scroll{overflow:auto;background:white}table{border-collapse:collapse;white-space:nowrap}td,th{padding:9px;border-bottom:1px solid #e1e7ef;text-align:right}th{background:#203954;color:white;position:sticky;top:0}a{color:#1759a0}h2{margin-top:30px}</style><a href="reports.html">Raporlar</a><h1>V3.8.9-C — Champion / Challenger</h1><p>Sabit deney korunuyor. Otomatik model geçişi kapalı. Günlük tablolar maç tarihine göre; sonuçlar sonradan tamamlanabilir. Karışık kategori toplamları bağımsız maç sayısı değildir.</p>'''
    page+='<div class="cards">'+cards+'</div><p><a href="prospective.csv">Maç CSV</a> · <a href="prospective-summary.csv">Özet CSV</a> · <a href="prospective-daily.csv">Günlük CSV</a> · <a href="prospective-rare.csv">Nadir İY/MS CSV</a></p><p>ECE: 10 eşit genişlikli güven aralığı, en yüksek olasılıklı sınıf. Haftalık blok bootstrap, sabit Holm aileleri (9/198). Tekrarlanan ara testler keşifseldir; nihai karar değildir. Eksik sonuç ile henüz oynanmamış maç ayrımı mevcut CSV ile yapılamaz.</p>'
    page+='<h2>Genel kategori performansı</h2>'+table([r for r in summary if r['league']=='ALL'],sf)+'<h2>Günlük ve kümülatif performans</h2>'+table(ds,df)+'<h2>Nadir İY/MS</h2>'+table(rr,rf)+'<h2>Lig / kategori performansı</h2>'+table([r for r in summary if r['league']!='ALL'],sf)+'</html>'
    (D/'prospective.html').write_text(page,encoding='utf-8');print('Prospective dashboard:',len(archives),'matches;',len(rows),'rows;',allm['paired'],'paired')
    old=D/'independent-validation.html'
    if old.exists():old.write_text(old.read_text(encoding='utf-8').replace('İleriye dönük aday üreticisi henüz bağlı değil.','İleriye dönük ayrı deney: <a href="prospective.html">Champion / Challenger</a>. Bu tablo geçmiş testtir.'),encoding='utf-8')
if __name__=='__main__':run()
