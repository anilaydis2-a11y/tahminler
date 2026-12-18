"""Explicit production promotion of the frozen Package3 integrated model."""
import copy,json,html,csv,math
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
import player_absence
import report, picks_performance as picks, audit, final4, rc1
D=Path('docs'); A=Path('production4_archive'); VERSION='v4-package3-integrated-production'; TR=final4.TR

def daily():
    import fixture_daily
    # Preserve baseline experiment archives but do not record unpublished baseline recommendations.
    with patch.object(picks,'capture',lambda *a,**k:None): fixture_daily.main()

def convert(item,q):
    final4.validate(q); item=copy.deepcopy(item); p=item['prediction']; p['1x2']=q['1X2']; p['btts']=q['BTTS']; p['htft']=q['HTFT']; p['ou']={k:q['OU'+k] for k in ('1.5','2.5','3.5')}; p['ah']={'home_minus_0_5':q['1X2']['1'],'away_plus_0_5':1-q['1X2']['1']}
    c=p.get('corners') or {}; c.update({side+'_'+k.replace('.','_'):q['CORNER'+k][side] for k in ('8.5','9.5','10.5') for side in ('over','under')}); p['corners']=c
    item['model_version']=VERSION; return item

def publish():
    rc1.audit(); now=datetime.now(TR); day=str(now.date()); A.mkdir(exist_ok=True); pub=json.loads((D/'fixture-publication.json').read_text()); candidate=json.loads((D/'final4.json').read_text()); assert pub['date']==candidate['date']==day
    src=Path('predictions')/(day+'.json'); base=json.loads(src.read_text()) if src.exists() else {}; idx={tuple(x['fixture'][k] for k in ('league_code','home','away')):x for x in base.values()}; rows={tuple(r['key']):r for r in candidate['rows']}; assert len(rows)==len(candidate['rows']); path=A/(day+'.json'); saved=json.loads(path.read_text()) if path.exists() else {}; selected=[]; skipped=[]
    for key in map(tuple,pub['matches']):
        r=rows.get(key,{}); item=idx.get(key); k='|'.join(key); kick=datetime.fromisoformat(day+'T'+item['fixture']['time']).replace(tzinfo=TR) if item else None
        if not item or not kick or kick<=datetime.now(TR): skipped.append([key,'started_or_missing']); continue
        if r.get('status')!='archived' or r['fixture']!=item['fixture'] or datetime.fromisoformat(r['kickoff'])!=kick: skipped.append([key,'candidate_missing_or_fixture_changed']); continue
        x=convert(item,r['probabilities']); x['captured_at']=datetime.now(TR).isoformat(); x['candidate_captured_at']=r['captured']; x['protocol']=r['protocol'];
        if datetime.fromisoformat(x['captured_at'])>=kick: skipped.append([key,'started']); continue
        if k in saved:
            if saved[k]['fixture']!=x['fixture']:
                skipped.append([key,'fixture_changed_preserved_archive']); continue
            x=saved[k]
        else: saved[k]=x
        selected.append(player_absence.attach(copy.deepcopy(x),datetime.now(TR),kick))
    selected.sort(key=lambda x:x['fixture']['time']); final4.atomic(path,json.dumps(saved,ensure_ascii=False,allow_nan=False,indent=2))
    # Expectations remain separately labelled historical estimates, not outputs of the probability model.
    def card(x,i,detailed=False):
        f=x['fixture']; p=x['prediction']; h=html.escape; return f'<article id="match-{i}" class="card fixture" data-league="{h(x["league"],quote=True)}" data-time="{h(f["time"])}"><div class="match">{i}. {h(f["home"])} – {h(f["away"])}</div><div class="meta">{h(f["date"])} · {h(f["time"])} · {h(x["league"])}</div><p>Aktif motor: V4 Package3 · Beklenen değerler: geçmiş veri referansı</p><div class="grid">{report.expectation_panel(p)}</div><div class="grid">{report.simple_markets(p)}</div>{player_absence.panel(x)}'+('' if detailed else f'<p><a href="reports.html#match-{i}">Detaylı maç analizi</a></p>')+'</article>'
    with patch.object(report,'fixture_card',card),patch.object(report,'PANEL',report.HOME_PANEL),patch.object(report,'SCRIPT',report.HOME_SCRIPT):
        for name,detail in [('index.html',False),('reports.html',True)]: report._render(selected,pub['diagnostics'],D/name,None,len(pub['matches']),detail)
    for name in ('index.html','reports.html'):
        p=D/name;s=p.read_text();s=s.replace('Pazar: 1X2, OU, BTTS, HTFT, AH, CORNER','9 bahis kategorisi').replace('Model, geçmiş maç skorları ve mevcutsa korner istatistiklerinden Poisson tabanlı olasılıklar üretir. OU çizgileri 1.5 / 2.5 / 3.5; AH çizgisi ev sahibi -0.5 / deplasman +0.5; korner çizgileri 8.5 / 9.5 / 10.5 olarak raporlanır.','Aktif olasılık motoru: V4 Package3 integrated.').replace('</header>','<p>Aktif motor: V4 Package3 integrated · Bağımsız doğrulama sürüyor.</p><a href="fixture-reliability.html">Fikstür denetimi</a> · <a href="production4-status.json">Yayın denetimi</a></header>'); final4.atomic(p,s)
    capture=picks.capture; archive=A/'picks'/'snapshots.json'
    with patch.object(picks,'capture',lambda entries,now: capture(entries,now,archive)): report.render_daily_picks(selected,D/'daily-picks.html')
    p=D/'daily-picks.html';final4.atomic(p,p.read_text().replace('Referans modelin','Aktif V4 motorunun').replace('Deneysel modeller dahil değildir.','Bağımsız doğrulama sürüyor.'))
    final4.atomic(D/'final4.html','<meta charset="utf-8"><meta http-equiv="refresh" content="0;url=index.html"><a href="index.html">Aktif tahmin motoru</a>')
    final4.atomic(D/'production4-status.json',json.dumps(dict(date=day,model=VERSION,published=len(selected),candidates=len(pub['matches']),skipped=skipped,options=sum(len(report.high_probability_options(x)) for x in selected)),ensure_ascii=False,indent=2))
    # Keep historical baseline reports separate; active result and recommendation pages use active snapshots only.
    for name in ('live-audit.html','realized-predictions.csv','live-audit.json','daily-picks-performance.html','daily-picks-performance.csv','performance-live.html'):
        p=D/name
        if p.exists(): final4.atomic(D/('legacy-'+name),p.read_text(encoding='utf-8'))
    cfg=json.loads(Path('config.rc1.json').read_text()); result=audit.run(cfg,archive=str(A)); result['details']=[r for r in result['details'] if not r['market'].startswith('AH')]; result['rows']=[r for r in result['rows'] if not r['market'].startswith('AH')]; result['counts']={k:sum(r['status']==k for r in result['details']) for k in {r['status'] for r in result['details']}}
    fields='date time league home away market prediction probability actual status score half corners captured_at version'.split()
    with (D/'realized-predictions.csv').open('w',encoding='utf-8-sig',newline='') as f: w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(result['details'])
    final4.atomic(D/'live-audit.json',json.dumps(result,ensure_ascii=False)); payload=json.dumps(dict(rows=result['details'],today=day),ensure_ascii=False).replace('<','\\u003c'); final4.atomic(D/'live-audit.html',audit.PAGE.replace('PAYLOAD',payload).replace('referans modelinin','aktif V4 modelinin').replace('<h1>Gerçekleşen Tahminler</h1>','<h1>Gerçekleşen Tahminler · V4</h1><a href="legacy-live-audit.html">Eski motor geçmişi</a>'))
    with patch.object(picks,'ARCHIVE',archive): picks.build()
    import performance_live
    performance_live.build()
    # Other research reports retain original model datasets; never relabel them as V4.
    print('Production published',len(selected),'skipped',len(skipped))
if __name__=='__main__':
    import sys
    if sys.argv[1:] == ['daily']: daily()
    else: publish()
