import json
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
import rc2,report,fixture_engine,markets,fixture_reliability

def main():
    original=report.render; fetch=fixture_engine.fetch; notes=[]
    def observed_fetch(day):
        rows,n=fetch(day);notes.extend(n);return rows,n
    def observed_render(selected,diagnostics,*args,**kwargs):
        result=original(selected,diagnostics,*args,**kwargs)
        Path('docs/fixture-publication.json').write_text(json.dumps(dict(date=datetime.now(markets.TR).date().isoformat(),matches=[[x['fixture'][k] for k in ('league_code','home','away')] for x in selected],source_errors=[n for n in notes if 'hata' in n or 'yok' in n],diagnostics=diagnostics),ensure_ascii=False,indent=2));return result
    with patch.object(report,'render',observed_render),patch.object(fixture_engine,'fetch',observed_fetch):rc2.daily()
    fixture_reliability.run()
if __name__=='__main__':main()
