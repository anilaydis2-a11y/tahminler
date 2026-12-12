import json
from pathlib import Path
from datetime import datetime
import markets

def pair(v):
    return isinstance(v,list) and len(v)==2 and all(type(x) is int and x>=0 for x in v)

def load(root='results'):
    out={}
    for path in sorted(Path(root).glob('*.json')):
        for r in json.loads(path.read_text())['rows']:
            f=r['fixture']; k=tuple(f[x] for x in ('league_code','date','time','home','away'))
            if k in out and out[k]!=r: out[k]=None
            else: out[k]=r
    return out

def resolve(index,f,ms):
    r=index.get(tuple(f[x] for x in ('league_code','date','time','home','away')))
    old=ms[0] if len(ms)==1 else None
    if not r or r['status']!='finished' or not pair(r['score']): return old
    h,a=r['score']; m=dict(hg=h,ag=a,hh=None,ah=None,hc=None,ac=None)
    if old and (old['hg'],old['ag'])!=(h,a): return None
    for field,keys in [('half',('hh','ah')),('corners',('hc','ac'))]:
        v=r.get(field); fallback=[old.get(k) for k in keys] if old else None
        if pair(v) and pair(fallback) and v!=fallback: continue
        v=v if pair(v) else fallback
        if pair(v) and (field!='half' or (v[0]<=h and v[1]<=a)): m.update(zip(keys,v))
    return m

def half_ok(m):
    return m is not None and all(m.get(k) is not None for k in ('hh','ah')) and 0<=m['hh']<=m['hg'] and 0<=m['ah']<=m['ag']

def events(p,m):
    import evaluation
    # Keep historical evaluator unchanged; substitute temporary half only to generate other markets.
    safe=dict(m); ok=half_ok(m)
    if not ok: safe.update(hh=0,ah=0)
    for k,q,y in evaluation.events(p,safe):
        if k=='HTFT' and not ok: continue
        if k.startswith('CORNER') and not pair([m['hc'],m['ac']]): continue
        yield k,q,y
