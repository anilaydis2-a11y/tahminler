"""Research only. All features use strictly earlier calendar days."""
import csv, math, json, hashlib, re, statistics as st
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path
from itertools import groupby
import numpy as np

FIELDS=['FTHG','FTAG','HTHG','HTAG','HS','AS','HST','AST','HC','AC']
TARGETS=['1X2','BTTS','OU1.5','OU2.5','OU3.5','HTFT','CORNER8.5','CORNER9.5','CORNER10.5']
def number(x):
    try:
        v=float(x); return int(v) if math.isfinite(v) and v>=0 and v.is_integer() else None
    except (ValueError,TypeError): return None

def load():
    records=defaultdict(list); counts=Counter()
    for p in sorted(Path('data').glob('*.csv')):
        m=re.fullmatch(r'([A-Z0-9]+)_(\d{4})',p.stem)
        if not m: continue
        league,season=m.groups()
        with p.open(encoding='utf-8-sig',errors='replace',newline='') as f:
            for r in csv.DictReader(f):
                try: day=datetime.strptime(r['Date'],'%d/%m/%Y').date()
                except (ValueError,KeyError,TypeError): counts['invalid_date']+=1; continue
                h=(r.get('HomeTeam') or '').strip(); a=(r.get('AwayTeam') or '').strip()
                v=[number(r.get(k)) for k in FIELDS]
                if not h or not a or h==a or None in v[:2]: counts['invalid_match']+=1; continue
                if None in v[2:4] or v[2]>v[0] or v[3]>v[1]: v[2:4]=[None,None]
                for j in (4,6,8):
                    if None in v[j:j+2]: v[j:j+2]=[None,None]
                if None not in v[4:8] and (v[6]>v[4] or v[7]>v[5]): v[6:8]=[None,None]
                records[league,day,h,a].append((season,tuple(v)))
    out=[]
    for key,vals in records.items():
        if len(set(vals))!=1: counts['conflict']+=1; continue
        counts['duplicate']+=len(vals)-1
        out.append((*key,*vals[0]))
    return sorted(out),counts

def result(h,a): return '1' if h>a else '2' if h<a else 'X'
def mean(v): return st.mean(v) if v else None

def build(records):
    rows=[]
    for league, games in groupby(records,key=lambda x:x[0]):
        hist=defaultdict(list); elo=defaultdict(lambda:1500.); lh=[]
        for day, block in groupby(games,key=lambda x:x[1]):
            block=list(block); updates=[]
            for _,_,h,a,season,v in block:
                hg,ag,hh,ah,hs,ass,hst,ast,hc,ac=v
                r={'league':league,'date':day.isoformat(),'home':h,'away':a,'season':season}
                r['f_league_n']=len(lh); r['f_league_goals']=mean([x[0] for x in lh]); r['f_league_draw']=mean([x[1] for x in lh]); r['f_elo_diff']=elo[h]-elo[a]
                for prefix,t,venue in [('h',h,1),('a',a,0)]:
                    past=hist[t]; assert not past or past[-1][0]<day
                    p='f_'+prefix+'_'; r[p+'elo']=elo[t]; r[p+'n']=len(past); r[p+'rest']=(day-past[-1][0]).days if past else None
                    for d in (7,14,30): r[p+'busy'+str(d)]=sum((day-x[0]).days<=d for x in past)
                    for n in (3,5,10,15,20):
                        for mode,subset in [('all',past[-n:]),('venue',[x for x in past if x[1]==venue][-n:])]:
                            base=p+mode+str(n)+'_'; r[base+'n']=len(subset)
                            for i,k in enumerate(['gf','ga','hf','ha','shots','shots_against','sot','sot_against','corners','corners_against','points','opp_elo','comeback','hold','second_gf','second_ga']):
                                vals=[x[2][i] for x in subset if x[2][i] is not None]; r[base+k]=mean(vals); r[base+k+'_n']=len(vals)
                            gf=[x[2][0] for x in subset]; r[base+'gf_sd']=st.pstdev(gf) if len(gf)>1 else None
                            r[base+'clean']=mean([x[2][1]==0 for x in subset]); r[base+'blank']=mean([x[2][0]==0 for x in subset])
                            for i,k in [(4,'conversion'),(6,'sot_conversion')]:
                                valid=[x[2] for x in subset if x[2][i] is not None]; den=sum(x[i] for x in valid); r[base+k]=sum(x[0] for x in valid)/den if den else None
                r['y_1X2']=result(hg,ag); r['y_BTTS']=int(hg>0 and ag>0)
                for n in (1.5,2.5,3.5): r['y_OU'+str(n)]=int(hg+ag>n)
                r['y_HTFT']=result(hh,ah)+'/'+result(hg,ag) if hh is not None else None
                for n in (8.5,9.5,10.5): r['y_CORNER'+str(n)]=int(hc+ac>n) if hc is not None else None
                rows.append(r); updates.append((h,a,v,elo[h],elo[a]))
            for h,a,v,eh,ea in updates:
                hg,ag,hh,ah,hs,ass,hst,ast,hc,ac=v
                for t,venue,gf,ga,hf,ha,s,sa,ss,ssa,c,ca,opp in [(h,1,hg,ag,hh,ah,hs,ass,hst,ast,hc,ac,ea),(a,0,ag,hg,ah,hh,ass,hs,ast,hst,ac,hc,eh)]:
                    hist[t].append((day,venue,[gf,ga,hf,ha,s,sa,ss,ssa,c,ca,3 if gf>ga else 1 if gf==ga else 0,opp,int(gf>=ga) if hf is not None and hf<ha else None,int(gf>ga) if hf is not None and hf>ha else None,gf-hf if hf is not None else None,ga-ha if ha is not None else None]))
                delta=20*((1 if hg>ag else .5 if hg==ag else 0)-1/(1+10**((ea-eh-65)/400))); elo[h]+=delta; elo[a]-=delta; lh.append((hg+ag,int(hg==ag)))
    return rows

def main():
    records,counts=load(); rows=build(records); assert rows
    # Prefix invariance: changing future results must not alter earlier features.
    cutoff='2024-08-01'; prefix=build([x for x in records if x[1].isoformat()<cutoff]); old=[r for r in rows if r['date']<cutoff]; assert prefix==old
    out=Path('research'); out.mkdir(exist_ok=True); keys=list(rows[0]); features=[k for k in keys if k.startswith('f_')]
    with (out/'features.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,keys); w.writeheader(); w.writerows(rows)
    coverage=[]
    for (league,season),group in groupby(sorted(rows,key=lambda r:(r['league'],r['season'])),key=lambda r:(r['league'],r['season'])):
        g=list(group); coverage.append({'league':league,'season':season,'n':len(g),**{t:sum(r['y_'+t] is not None for r in g) for t in TARGETS}})
    docs=Path('docs'); docs.mkdir(exist_ok=True)
    def write(name,items):
        with (docs/name).open('w',newline='') as f:
            w=csv.DictWriter(f,list(items[0])); w.writeheader(); w.writerows(items)
    write('feature-coverage.csv',coverage)
    train=[r for r in rows if r['season']=='2425']; relevance=[]
    for k in features:
        x=np.array([float(r[k]) if r[k] is not None else np.nan for r in train]);
        for t in TARGETS:
            labels=sorted({r['y_'+t] for r in train if r['y_'+t] is not None})
            for label in labels:
                mask=np.isfinite(x)&np.array([r['y_'+t] is not None for r in train]); y=np.array([r['y_'+t]==label for r in train],dtype=float)[mask]; z=x[mask]; corr=float(np.corrcoef(z,y)[0,1]) if len(z)>2 and np.std(z)>0 and np.std(y)>0 else None
                relevance.append({'feature':k,'target':t,'class':label,'n':len(z),'correlation':corr})
    write('feature-relevance.csv',relevance)
    summary={'rows':len(rows),'leagues':len(set(r['league'] for r in rows)),'features':len(features),'seasons':dict(Counter(r['season'] for r in rows)),'labels':{t:sum(r['y_'+t] is not None for r in rows) for t in TARGETS},'rejected':dict(counts),'prefix_test':True,'dataset_sha256':hashlib.sha256((out/'features.csv').read_bytes()).hexdigest()}
    (docs/'feature-summary.json').write_text(json.dumps(summary,indent=2)); print(json.dumps(summary))
    (docs/'feature-engineering.html').write_text('<meta charset="utf-8"><h1>V3.9.0 Veri mühendisliği</h1><p>Araştırma; canlı model değişmedi. Korelasyon nedensellik veya model katkısı değildir.</p><pre>'+json.dumps(summary,indent=2)+'</pre><a href="feature-coverage.csv">Kapsam</a> · <a href="feature-relevance.csv">Eğitim korelasyonları</a>')
if __name__=='__main__': main()
