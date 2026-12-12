from pathlib import Path
from datetime import datetime,timedelta
import json,os
import markets,results_engine

def main():
    root=Path('results'); root.mkdir(exist_ok=True)
    if not os.getenv('PITCHAPI_KEY'):
        print('Missing PitchAPI key; preserving cache'); return
    today=datetime.now(markets.TR).date(); budget=25
    for path in sorted(Path('predictions').glob('*.json'),reverse=True):
        day=datetime.fromisoformat(path.stem).date()
        if not today-timedelta(days=30)<=day<=today: continue
        dest=root/path.name; old=json.loads(dest.read_text()) if dest.exists() else {'rows':[]}
        saved={r['key']:r for r in old['rows']}
        forecasts=json.loads(path.read_text()); pending={k:v for k,v in forecasts.items() if not (saved.get(k,{}).get('status')=='finished' and saved[k].get('corners') is not None)}
        if not pending or budget<=0: continue
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); (p/path.name).write_text(json.dumps(pending))
            fresh=results_engine.run(path.stem,results_engine.get,archive=tmp,output=tmp,limit=budget)
        budget-=fresh['stats_calls']
        for r in fresh['rows']:
            prev=saved.get(r['key'])
            if prev and prev.get('status')=='finished':
                if r['status']!='finished' or r.get('score')!=prev.get('score') or r.get('match_id')!=prev.get('match_id'): continue
                for k in ('corners','half'):
                    if prev.get(k) is not None:
                        r[k]=prev[k]
                        if k+'_source' in prev: r[k+'_source']=prev[k+'_source']
                if 'api_football_id' in prev: r['api_football_id']=prev['api_football_id']
            saved[r['key']]=r
        fresh={**old,**fresh}; fresh['rows']=list(saved.values()); temp=dest.with_suffix('.tmp'); temp.write_text(json.dumps(fresh,ensure_ascii=False,indent=2)); temp.replace(dest)
if __name__=='__main__': main()
