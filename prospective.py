"""Prospective shadow experiment. Frozen ensemble weights (not adaptive replay)."""
import csv,json,hashlib,math,html,re
from pathlib import Path
from datetime import datetime,date,timezone
from zoneinfo import ZoneInfo
from collections import defaultdict,Counter
import numpy as np
import markets,chronological,advanced,dynamic_form,attack_defence,half_optimization as ho,htft,corner_optimization as co,corners,elo_model,evaluation,result_lookup
TR=ZoneInfo('Europe/Istanbul'); D=Path('docs'); A=Path('prospective_archive'); F=A/'protocol.json'
FILES=['prospective.py','markets.py','chronological.py','advanced.py','dynamic_form.py','attack_defence.py','half_optimization.py','htft.py','corner_optimization.py','corners.py','elo_model.py','evaluation.py','main.py','live_selector.py','live_halves_corners.py','config.json']
def hashes():return {p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in FILES}
def freeze():
    A.mkdir(exist_ok=True)
    if F.exists():
        p=json.loads(F.read_text()); assert p['hashes']==hashes(),'Frozen code changed';return p
    w={}
    with (D/'dynamic-ensemble-weights.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            k=r['league']+'|'+r['family']; a=w.setdefault(k,{'date':'','rows':{}})
            if r['date']>a['date']:a.update(date=r['date'],rows={})
            if r['date']==a['date']:a['rows'][r['model']]=[float(r[x]) for x in ('weight','static_weight','temperature')]
    p=dict(created=datetime.now(timezone.utc).isoformat(),hashes=hashes(),weights=w,half={r['league']:r['model'] for r in json.loads((D/'half-optimization-selection.json').read_text())['selection']},ridge={r['league']+'|'+r['market']:r['model'] for r in json.loads((D/'attack-defence-selection.json').read_text())},original=json.loads((D/'validation-freeze.json').read_text()),variant='Frozen last observed dynamic weights; no online weight update; new prospective protocol',promotion=False)
    F.write_text(json.dumps(p,indent=2));return p

def history(code,day):
    u={};bad=set()
    for m in markets.load_history('data',code):
        if m['date']>=day or not chronological.valid(m):continue
        k=(m['date'],m['home'],m['away'])
        if k in u and u[k]!=m:bad.add(k)
        u[k]=m
    return sorted([m for k,m in u.items() if k not in bad],key=lambda m:m['date'])

def candidate(p,fx,past,day):
    code=fx['league_code'];out={};h,a=fx['home'],fx['away']; errors={}
    # Fit at forecast day, rather than historical monthly fit. Explicit prospective variant.
    if len(past)<100:return out,{'all':'insufficient history'}
    try:
        x,z,*_=markets._team_lambdas(past,h,a);ref=dynamic_form.probs(x,z);bh,ba,att,df,rho=advanced.fit(past,day);dc=dynamic_form.probs(max(.15,min(3.8,bh*att[h]*df[a])),max(.15,min(3.5,ba*att[a]*df[h])),rho)
        ratings=defaultdict(lambda:1500.);prev=None;draws=0
        from itertools import groupby
        for _,batch in groupby(past,key=lambda m:m['date']):
            delta=defaultdict(float)
            for m in batch:
                if prev is not None and prev!=m['season']:
                    for t in ratings:ratings[t]=1500+.75*(ratings[t]-1500)
                prev=m['season']; H,B=m['home'],m['away']; y=evaluation.outcome(m['hg'],m['ag']);e=elo_model.expected(ratings[H]-ratings[B]+60);d=20*({'1':1,'X':.5,'2':0}[y]-e)*min(2,1+math.log1p(abs(m['hg']-m['ag']))/2);delta[H]+=d;delta[B]-=d;draws+=y=='X'
            for t,d in delta.items():ratings[t]+=d
        ep=elo_model.distribution(elo_model.expected(ratings[h]-ratings[a]+60),(draws+5)/(len(past)+20)); fits={}
        for m in ref:
            family='GOALS' if m.startswith('OU ') else m; w=p['weights'].get(code+'|'+family,{}).get('rows',{}); key=m.replace(' ','')
            if not w or len(w)<2:continue
            try:
                base={'Poisson':ref[m],'Dixon-Coles':dc[m]}
                if m=='1X2':base['DC + Elo']=elo_model.blend(dc[m],ep)
                if 'Kilitli secici' in w:
                    n=p['ridge'][code+'|'+m]; match=re.fullmatch(r'Ridge H(\d+) L([\d.]+) (saha|ortak)( DC)?( \+ Elo)?',n)
                    if n in base:q=base[n]
                    elif match:
                        H,L,V,DC,E=match.groups(); k=(int(H),float(L),V=='saha')
                        if k not in fits:fits[k]=attack_defence.fit_model(past,day,*k)
                        q=dynamic_form.probs(*attack_defence.lambdas(fits[k],fx),rho if DC else 0)[m]
                        if E:q=elo_model.blend(q,ep)
                    else:raise ValueError(n)
                    base['Kilitli secici']=q
                dynamic=key in ('1X2','OU1.5'); q={k:sum(v[0 if dynamic else 1]*base[n][k] for n,v in w.items()) for k in ref[m]}; t=1 if dynamic else next(iter(w.values()))[2]; q={k:max(1e-12,v)**(1/t) for k,v in q.items()};s=sum(q.values());out[key]={k:v/s for k,v in q.items()}
            except Exception as e:errors[key]=str(e)
    except Exception as e:errors['goals']=str(e)
    try:
        n=p['half'][code];f=htft.fit(past,day);r=htft.rates(f,fx);q=htft.joint(r,f[2]);freq=Counter(htft.result(m['hh']-m['ah'])+'/'+htft.result(m['hg']-m['ag']) for m in past);transition={k:(freq[k]+30*q[k])/(len(past)+30) for k in q}
        if n=='Half Rates':v=htft.joint(r)
        elif n=='Conditional Half':v=q
        elif n=='Transition':v=transition
        else:
            half=365 if n=='Hybrid' else int(n.split()[-1]); halves=[[dict(m,hg=m['hh'],ag=m['ah']) for m in past],[dict(m,hg=m['hg']-m['hh'],ag=m['ag']-m['ah']) for m in past]]; rr=[attack_defence.lambdas(attack_defence.fit_model(x,day,half,8.,False),fx) for x in halves];v=htft.joint(rr,f[2] if n.startswith('Conditional') or n=='Hybrid' else None)
            if n=='Hybrid':v=ho.blend(v,transition)
        out['HTFT']=v
    except Exception as e:errors['HTFT']=str(e)
    try:
        cp=[m for m in past if co.valid(m)];assert len(cp)>=100
        assert all(len(markets._team_rates(past,t,v)[k])>=5 for t,v in [(h,'home'),(a,'away')] for k in ('cf','ca'))
        # No candidate in leagues without development coverage.
        assert 'Hybrid' in p['weights'].get(code+'|CORNERS',{}).get('rows',{})
        alpha=corners.fit(cp,day)[2];mu=co.rates(co.fit(cp,day,365,True),fx);w=np.array([2**(-(day-m['date']).days/365) for m in cp]); totals=np.array([m['hc']+m['ac'] for m in cp]);v=co.probs(mu,alpha)
        for l,b in zip(co.LINES,v):q=(b+float(np.average(totals>l,weights=w)))/2;out['CORNER'+str(l)]={'under':1-q,'over':q}
    except Exception as e:errors['corners']=str(e) or 'insufficient coverage'
    # Keep coherent goal family; mixed temperatures/weights can violate ordering.
    keys=['OU1.5','OU2.5','OU3.5']
    if all(k in out for k in keys) and any(out[x]['over']<out[y]['over'] for x,y in zip(keys,keys[1:])):
        for k in keys:out.pop(k);errors[k]='nonmonotone family'
    return out,errors

def capture(items):
    p=freeze(); cache={}
    for item in items:
        fx=item['fixture']; day=date.fromisoformat(fx['date']);kick=datetime.fromisoformat(fx['date']+'T'+fx['time']).replace(tzinfo=TR); now=datetime.now(timezone.utc)
        if now>=kick:continue
        key='|'.join(str(fx[k]) for k in ('league_code','date','home','away')); path=A/(hashlib.sha256(key.encode()).hexdigest()+'.json')
        if path.exists():continue
        code=fx['league_code'];k=(code,day)
        if k not in cache:cache[k]=history(code,day)
        q,errors=candidate(p,fx,cache[k],day);now=datetime.now(timezone.utc)
        if now>=kick:continue
        b={m.replace(' ',''):v for m,v,_ in evaluation.events(item['prediction'],dict(hg=0,ag=0,hh=0,ah=0,hc=0,ac=0)) if not m.startswith('AH')}
        q={k:v for k,v in q.items() if k in b and set(v)==set(b[k]) and all(math.isfinite(x) and 0<=x<=1 for x in v.values()) and abs(sum(v.values())-1)<1e-7}
        with path.open('x') as f:json.dump(dict(fixture=fx,captured=now.isoformat(),kickoff=kick.isoformat(),champion=b,challenger=q,errors=errors,protocol=hashlib.sha256(F.read_bytes()).hexdigest()),f,indent=2)

def report():
    p=freeze();idx=result_lookup.load();rows=[];cache={};digest=hashlib.sha256(F.read_bytes()).hexdigest()
    for path in A.glob('*.json'):
        if path==F:continue
        r=json.loads(path.read_text());f=r['fixture'];assert r['protocol']==digest and datetime.fromisoformat(p['created'])<=datetime.fromisoformat(r['captured'])<datetime.fromisoformat(r['kickoff']);code=f['league_code'];day=date.fromisoformat(f['date'])
        if code not in cache:cache[code]=markets.load_history('data',code)
        m=result_lookup.resolve(idx,f,[x for x in cache[code] if x['date']==day and x['home']==f['home'] and x['away']==f['away']]); actual={}
        if m:
            actual['1X2']=evaluation.outcome(m['hg'],m['ag']);actual['BTTS']='yes' if min(m['hg'],m['ag'])>0 else 'no'
            for l in (1.5,2.5,3.5):actual['OU'+str(l)]='over' if m['hg']+m['ag']>l else 'under'
            if result_lookup.half_ok(m):actual['HTFT']=evaluation.outcome(m['hh'],m['ah'])+'/'+actual['1X2']
            if result_lookup.pair([m['hc'],m['ac']]):
                for l in co.LINES:actual['CORNER'+str(l)]='over' if m['hc']+m['ac']>l else 'under'
        for k,b in r['champion'].items():
            q=r['challenger'].get(k);y=actual.get(k);row=dict(league=code,date=f['date'],home=f['home'],away=f['away'],market=k,status='missing_candidate' if q is None else 'pending' if y is None else 'paired',actual=y or '',champion_ll='',challenger_ll='',champion_correct='',challenger_correct='',champion_brier='',challenger_brier='')
            if q is not None and y is not None:
                for n,v in [('champion',b),('challenger',q)]:row[n+'_ll']=-math.log(max(1e-15,v[y]));row[n+'_correct']=int(max(v,key=v.get)==y);row[n+'_brier']=sum((x-(z==y))**2 for z,x in v.items())/(2 if len(v)==2 else 1)
            rows.append(row)
    fields=['league','date','home','away','market','status','actual','champion_ll','challenger_ll','champion_correct','challenger_correct','champion_brier','challenger_brier']
    with (D/'prospective.csv').open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    groups=defaultdict(list)
    for r in rows:groups[r['market']].append(r);groups[r['league']+' / '+r['market']].append(r)
    page='<meta charset="utf-8"><title>Champion / Challenger</title><a href="reports.html">Raporlar</a><h1>V3.8.9-B — İleriye dönük izleme</h1><p>Yeni deney: son dinamik ağırlıklar sabit, günlük model uyumu. Otomatik geçiş kapalı. Nihai istatistiksel karar yok.</p><p><a href="prospective.csv">Maç bazında CSV</a></p><table border="1" cellpadding="6"><tr><th>Grup</th><th>Arşiv</th><th>Eşleşen</th><th>Eksik aday</th><th>Champion LL</th><th>Challenger LL</th></tr>'
    for k,rs in sorted(groups.items()):
        v=[r for r in rs if r['status']=='paired'];fmt=lambda n:f'{np.mean([r[n] for r in v]):.5f}' if v else '—';page+=f'<tr><td>{html.escape(k)}</td><td>{len(rs)}</td><td>{len(v)}</td><td>{sum(r["status"]=="missing_candidate" for r in rs)}</td><td>{fmt("champion_ll")}</td><td>{fmt("challenger_ll")}</td></tr>'
    (D/'prospective.html').write_text(page+'</table>',encoding='utf-8');print('Prospective rows',len(rows))
if __name__=='__main__':report()
