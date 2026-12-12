import json,html
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from alternate_results import pair
from fixture_engine import LEAGUES

def main():
    today=datetime.now(ZoneInfo('Europe/Istanbul')).date(); groups={}; errors=[]
    for p in sorted(Path('results').glob('*.json')):
        try: day=datetime.fromisoformat(p.stem).date()
        except ValueError: continue
        if not today-timedelta(days=29)<=day<=today: continue
        d=json.loads(p.read_text()); errors.append((p.stem,d.get('alternate_error','—'),d.get('alternate_attempt','—')))
        for r in d['rows']:
            c=groups.setdefault(r['fixture']['league_code'],Counter()); c['total']+=1; status=r.get('status'); c[status]+=1
            if status=='finished' and pair(r.get('score')):
                c['ft']+=1
                if pair(r.get('half')) and all(x<=y for x,y in zip(r['half'],r['score'])): c['ht']+=1
                if pair(r.get('corners')): c['corners']+=1
    esc=lambda x:html.escape(str(x)); rows=[]
    for code,c in sorted(groups.items()):
        rows.append('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in [code,c['total'],c['ft'],c['ht'],c['corners'],c['not_finished'],c['unmatched'],c['ambiguous'],c['source_error'],c['missing_score'],'Var' if code in LEAGUES else 'Yok'])+'</tr>')
    er=['<tr>'+''.join('<td>'+esc(x)+'</td>' for x in r)+'</tr>' for r in errors]
    Path('docs/data-quality.html').write_text('<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Veri Kalitesi</title><style>body{font:16px system-ui;margin:24px;color:#17243a}table{border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left}.scroll{overflow:auto}</style><a href="reports.html">Raporlar ve Analizler</a><h1>Veri Kalitesi ve Sonuç Motoru</h1><p>Son 30 gün · Merkezi sonuç önbelleği (CSV yedek sonuçları dahil değildir). Sayılar maç kaydıdır, tahmin sayısı değildir. Bekleyen durum sağlayıcının son bildirdiği durumdur.</p><div class="scroll"><table><tr>'+''.join('<th>'+x+'</th>' for x in ['Lig','Toplam','MS','İY','Korner','Bitmedi','Eşleşmedi','Belirsiz','Kaynak hatası','Skor eksik','PitchAPI lig eşlemesi'])+'</tr>'+''.join(rows)+'</table></div><h2>Alternatif kaynak son denemeleri</h2><table><tr><th>Tarih</th><th>Hata kategorisi</th><th>Deneme</th></tr>'+''.join(er)+'</table><p>—: kayıtlı hata yok; başarılı erişim garantisi değildir.</p></html>',encoding='utf-8')
if __name__=='__main__': main()
