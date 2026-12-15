"""Read-only category audit; never modifies frozen models or archives."""
import csv,json,html,math,time,inspect,statistics
from pathlib import Path
from collections import defaultdict,Counter
import markets
D=Path('docs')
LABEL={'1X2':['1','X','2'],'BTTS':['no','yes'],'HTFT':[a+'/'+b for a in '1X2' for b in '1X2']}
for m in ['OU1.5','OU2.5','OU3.5','CORNER8.5','CORNER9.5','CORNER10.5']:LABEL[m]=['under','over']
def read(p):
    with open(p,encoding='utf-8-sig') as f: yield from csv.DictReader(f)
def write(name,rows):
    if not rows:raise ValueError(name+' empty')
    with (D/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def mean(x):return sum(x)/len(x) if x else ''
def valid(m,p):return set(p)==set(LABEL[m]) and all(math.isfinite(v) and 0<=v<=1 for v in p.values()) and abs(sum(p.values())-1)<1e-7
def audit():
    groups=defaultdict(list); bins=defaultdict(list); matches=defaultdict(dict); seen=set()
    for r in read(D/'dynamic-ensemble-matches.csv'):
        if r['model'] not in ('Reference','Dynamic','Selective calibration'):continue
        m=r['market']; k=tuple(r[x] for x in ('league','season','date','home','away','model')); p=dict(zip(LABEL[m],json.loads(r['probabilities']))); y=LABEL[m][int(r['actual'])]
        if not valid(m,p) or (k,m) in seen:raise ValueError('Invalid or duplicate historical row')
        seen.add((k,m));matches[k][m]=p
        for l in ('ALL',r['league']):
            for o,v in p.items():
                z=int(o==y); selected=int(o==max(p,key=p.get)); groups[l,r['model'],m,o].append((v,z,selected)); bins[l,r['model'],m,o,min(9,int(v*10))].append((v,z))
    rows=[]
    for (l,model,m,o),a in sorted(groups.items()):
        n=len(a); hits=sum(z for v,z,s in a if s); sel=sum(s for v,z,s in a); freq=mean([z for v,z,s in a]); brier=mean([(v-z)**2 for v,z,s in a]); rows.append(dict(league=l,model=model,market=m,outcome=o,n=n,actual_count=sum(z for v,z,s in a),frequency=freq,mean_probability=mean([v for v,z,s in a]),selected=sel,hits=hits,precision=hits/sel if sel else '',recall=hits/sum(z for v,z,s in a) if sum(z for v,z,s in a) else '',brier=brier,constant_test_frequency_brier=freq*(1-freq)))
    br=[dict(league=l,model=model,market=m,outcome=o,band=f'{b*10}-{(b+1)*10}%',n=len(a),mean_probability=mean([v for v,z in a]),observed=mean([z for v,z in a])) for (l,model,m,o,b),a in sorted(bins.items())]
    for f in sorted(Path('prospective_archive').glob('*.json')):
        if f.name=='protocol.json':continue
        r=json.loads(f.read_text()); fx=r['fixture']
        for model in ('champion','challenger'):
            matches[(fx['league_code'],'prospective',fx['date'],fx['home'],fx['away'],model)]=r[model]
    checks=defaultdict(list)
    for k,p in matches.items():
        l,season,day,h,a,model=k
        def add(name,err,tol=1e-7):
            for league in ('ALL',l):checks[season,league,model,name].append((err,err>tol))
        for m,q in p.items():add('distribution',0 if valid(m,q) else 1)
        for family in [('OU1.5','OU2.5','OU3.5'),('CORNER8.5','CORNER9.5','CORNER10.5')]:
            if all(m in p for m in family):add(family[0]+' monotonic',max(0,p[family[1]]['over']-p[family[0]]['over'],p[family[2]]['over']-p[family[1]]['over']))
        if 'HTFT' in p and '1X2' in p:add('HTFT final marginal',max(abs(sum(v for o,v in p['HTFT'].items() if o[-1]==s)-p['1X2'][s]) for s in '1X2'))
        if 'BTTS' in p and 'OU1.5' in p:add('BTTS <= OU1.5 over',max(0,p['BTTS']['yes']-p['OU1.5']['over']))
    cr=[dict(season=s,league=l,model=m,check=c,n=len(a),violations=sum(v for e,v in a),max_gap=max(e for e,v in a),mean_gap=mean([e for e,v in a])) for (s,l,m,c),a in sorted(checks.items())]
    return rows,br,cr

def ablation():
    # Exact source-derived in-memory variants of baseline predict; no frozen file writes.
    src=inspect.getsource(markets.predict); start=src.index('    # Ilk yari'); end=src.index('    # Asya handikapi'); cstart=src.index('    corner_available'); cend=src.index('    bests ='); rend=src.index('    return {')
    variants={'full':markets.predict}
    for name,half,corner in [('no_corners',True,False),('goals_only',False,False)]:
        s=src[:start]+(src[start:end] if half else '    combos = {}\n')+src[end:cstart]+(src[cstart:cend] if corner else '    corners = None\n')+src[cend:]
        if not half:s=s.replace('max(combos.values()), ','')
        ns=dict(vars(markets));exec(compile(s,'<audit-only>','exec'),ns);variants[name]=ns['predict']
    rows=[]
    for l in sorted({p.name.split('_')[0] for p in Path('data').glob('*_2627.csv')}):
        hist=markets.load_history('data',l); test=[m for m in hist if m['season']=='2627'][-5:]; times=defaultdict(list); diffs=defaultdict(list); ranks=defaultdict(list)
        for m in test:
            past=[x for x in hist if x['date']<m['date']]; fx={k:m[k] for k in ('home','away')}; base=variants['full'](past,fx)
            if base is None:continue
            for name,fn in variants.items():
                for _ in range(3):
                    t=time.perf_counter();q=fn(past,fx);times[name].append(time.perf_counter()-t)
                diffs[name].append(max(abs(base[k][o]-q[k][o]) for k in ('1x2','btts') for o in base[k]) if base['ou']==q['ou'] else 1);ranks[name].append(abs(base['rank_score']-q['rank_score']))
        for name in variants:
            if times[name]:rows.append(dict(league=l,variant=name,matches=len(diffs[name]),median_ms=statistics.median(times[name])*1000,max_retained_probability_gap=max(diffs[name]),max_rank_score_gap=max(ranks[name])))
    return rows

def main():
    r,b,c=audit();a=ablation(); coverage=defaultdict(Counter)
    for x in read(D/'prospective.csv'):coverage[x['market']][x['status']]+=1
    v=[dict(market=m,archived=sum(z.values()),paired=z['paired'],other=sum(z.values())-z['paired']) for m,z in sorted(coverage.items())]
    tables=[('category-outcomes',r),('category-calibration',b),('category-consistency',c),('category-ablation',a),('category-coverage',v)]
    for name,rows in tables:write(name,rows)
    def table(rows):
        keys=list(rows[0]);return '<table><thead><tr>'+''.join('<th>'+html.escape(k)+'</th>' for k in keys)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(f'{x:.6f}' if isinstance(x,float) else str(x))+'</td>' for x in row.values())+'</tr>' for row in rows)+'</tbody></table>'
    out=['<!doctype html><html lang="tr"><meta charset="utf-8"><title>Kategori denetimi</title><style>body{font:15px system-ui;margin:24px;color:#172333}table{border-collapse:collapse;font-size:12px}td,th{padding:6px;border:1px solid #ddd}th{background:#e8eef5}section{overflow:auto;margin-bottom:24px}</style><a href="reports.html">Raporlar</a><h1>V3.8.9-C1 — Kategori denetimi</h1><p>Geçmiş test keşifseldir. Test gerçekleşme sıklığı karşılaştırması geriye dönük tanımlayıcıdır, ileriye dönük referans değildir. Ablation yalnız temel Poisson predict fonksiyonunu ölçer; tam otomasyon veya yeniden eğitim değildir. Rank score değişebilir. Model ve arşiv değiştirilmez.</p>']
    for name,rows in tables:
        view=[x for x in rows if x.get('league','ALL')=='ALL'] if name!='category-ablation' else rows
        out.append(f'<section><h2>{name}</h2><a href="{name}.csv">Tam CSV</a>'+table(view or rows)+'</section>')
    (D/'category-audit.html').write_text(''.join(out),encoding='utf-8');print('Category audit:',*[len(x) for _,x in tables])
if __name__=='__main__':main()
