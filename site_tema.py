"""Apply the Piyasa theme after report generation. No model or data dependencies."""
from pathlib import Path
from html import escape,unescape
import argparse, os, re, tempfile

HERE=Path(__file__).resolve().parent
MARK='data-site-tema="piyasa-v1"'
NAV=[
    ("index","Günlük analiz"),("piyasa","Piyasa Tahminleri"),("daily-picks","Günün Önerileri"),
    ("bulletin","Bülten"),("live-audit","Gerçekleşen Tahminler"),("rc20","RC20"),("rc19","RC19"),("rc18","RC18"),("rc17","RC17"),("rc16","RC16"),("rc15","RC15"),("rc14","RC14"),("rc13","RC13"),("reports","Raporlar")
]
TITLES={
    'index':'Günün maçları ve model olasılıkları',
    'daily-picks':'Başlamamış karşılaşmalarda öne çıkan seçenekler',
    'live-audit':'Maç öncesi tahminler ve kesinleşen sonuçlar',
    'reports':'Performans, veri kalitesi ve model karşılaştırmaları',
    'bulletin':'Gelecek karşılaşmalar ve maç bazında olasılıklar',
    'bulletin-picks':'Gelecek günlerde öne çıkan seçenekler',
    'performance-matrix':'Liglere ve bahis türlerine göre sonuçlar',
    'performance-live':'Dönem ve lig bazında performans',
    'rc13':'Günlük liste, beraberlik adayları ve model karşılaştırmaları'
}
LINK=re.compile(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>.*?</a>',re.S|re.I)
SCRIPTS=re.compile(r'<script\b[^>]*>.*?</script\s*>',re.I|re.S)
STYLE=re.compile(r'<style\b[^>]*>.*?</style\s*>',re.I|re.S)

def text(s):
    return ' '.join(unescape(re.sub('<[^>]*>',' ',s)).split())

def navigation(page):
    active=page
    if page=='bulletin-picks':
        active='bulletin'
    elif page not in dict(NAV):
        active='reports'
    links=[]
    for k,title in NAV:
        selected=(' aria-current="page"' if k==page else ' aria-current="location"') if active==k else ''
        links.append(f'<a href="{k}.html"{selected}>{title}</a>')
    return '<nav class="pt-nav" aria-label="Ana menü">'+''.join(links)+'</nav>'

def hero(page,title,sub,stamp):
    subtitle=f'<p>{escape(sub)}</p>' if sub else ''
    time=f'<span class="pt-time">{escape(stamp)}</span>' if stamp else ''
    return ('<header class="pt-head"><div class="pt-inner">'+navigation(page)+
            '<div class="pt-title"><div><h1>'+title+'</h1>'+subtitle+'</div>'+time+'</div></div></header>')

def chips(s,skip=()):
    out={}
    for a in LINK.finditer(s):
        href=a.group(1)
        if href not in skip:
            out.setdefault(href,a.group(0))
    return '<div class="pt-links">'+''.join(out.values())+'</div>' if out else ''

def stats(rows):
    return '<div class="pt-stats">'+''.join(f'<div><strong>{escape(str(n))}</strong>{escape(k)}</div>' for n,k in rows)+'</div>'

def header_parts(page,old):
    # Keep the original links (including file downloads and section anchors).
    skip={k+'.html' for k,_ in NAV}
    if page=='index':
        skip.discard("rc13.html")
    additions=chips(old,skip)
    title=re.search(r'<h1\b[^>]*>(.*?)</h1>',old,re.S|re.I)
    title=title[1] if title else escape(page)
    local=LINK.sub('',old)
    local=re.sub(r'<h1\b[^>]*>.*?</h1>',' ',local,flags=re.S|re.I)
    time=''
    stamp=re.search(r'<div class="sub">(.*?)</div>',local,re.S)
    if stamp:
        time=text(stamp[1]).split(' · ')[0].removeprefix('Son güncelleme: ')
        local=local.replace(stamp[0],text(stamp[1]).partition(' · ')[2])
        if page=='daily-picks':
            time=text(stamp[1]).replace('Güncelleme ','')
        if page=='reports':
            local=local.replace('kategorisi<p>', 'kategorisi · <p>')
    if page in ('bulletin','bulletin-picks','rc13'):
        date=re.search(r'(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)(?::\d\d(?:\.\d+)?(?:\+03:00)?)?(?: TSİ)?',local)
        if date:
            time='.'.join(reversed(date[1].split('-')))+' · '+date[2]+' TSİ'
            local=local.replace(date[0],'')
    badges=re.findall(r'<p class="flex">.*?</p>',local,re.S)
    for item in badges:
        local=local.replace(item,'')
    local=re.sub(r'<(?:small|b)>[^<]*</(?:small|b)>',lambda m:m[0]+' · ',local)
    extra=' · '.join(x.strip() for x in text(local).split('·') if x.strip())
    sub=TITLES.get(page,extra)
    if page in ('rc13','index','reports','bulletin','bulletin-picks') and extra:
        sub=extra
    if page in ('index','reports') and additions:
        additions='<details class="pt-more"><summary>Model sürümleri ve veri denetimi</summary>'+additions+'</details>'
    return hero(page,title,sub,time),''.join(badges)+additions

def body_parts(page,body,context):
    headline=re.search(r'<header\b[^>]*>(.*?)</header>',body,re.I|re.S)
    if headline:
        top,links=header_parts(page,headline[1])
        body=body[:headline.start()]+body[headline.end():]
    else:
        h1=re.search(r'<h1\b[^>]*>(.*?)</h1>',body,re.S|re.I)
        if not h1:
            return hero(page,'Günlük Futbol Analizi','',''),body
        pre,body=body[:h1.start()],body[h1.end():]
        top=hero(page,h1[1],TITLES.get(page,''),'')
        if re.fullmatch(r'[\s·]*',LINK.sub('',pre).replace('<main>','')):
            links=chips(pre,{k+'.html' for k,_ in NAV})
            if '<main>' in pre:
                body='<main>'+body
        else:
            links=pre
    lead=''
    if page=='index':
        cards=re.findall(r'<article\b[^>]*class="card fixture"[^>]*>',body)
        leagues=set(re.findall('data-league="([^"]+)"',''.join(cards)))
        lead=stats([(len(cards),'Analiz edilen maç'),(len(leagues),'Analiz edilen lig'),
                    (context.get('picks','—'),'Öneri bulunan maç'),(context.get('market','—'),'Piyasa verisi olan maç')])
        body=re.sub(r'<h2>Günün analiz edilen \d+ karşılaşması</h2>','',body,count=1)
        if not cards:
            body=body.replace('<div class="card">Seçim yapılabilecek yeterli veriyle eşleşen fikstür bulunamadı. Veri indirme iş akışını kontrol edin.</div>',
                '<section class="pt-empty"><h2>Bugün için analiz edilebilen maç bulunamadı</h2><p>Gelecek karşılaşmaları bültenden, veri durumunu fikstür sayfasından kontrol edebilirsin.</p><div class="pt-links"><a href="bulletin.html">Çok Günlü Bülten</a><a href="fixture-reliability.html">Fikstür denetimi</a></div></section>')
        body=body.replace('<h2>Maç filtreleri</h2>','',1)
        body+=links
        links=''
    if page=='reports':
        body=re.sub(r'<p>(<a class="navbutton".*?)</p>',lambda m:'<details class="pt-directory" open><summary>Rapor dizini</summary>'+chips(m[1])+'</details>',body,1,flags=re.S)
    if page in ('bulletin','bulletin-picks'):
        days=re.findall(r'<article\b[^>]*data-day="([^"]+)"',body)
        lead=stats([(len(days),'Bültendeki maç'),(len(set(days)),'Maç günü')])
        if page=='bulletin-picks':
            links='<div class="pt-links"><a href="bulletin.html">Çok Günlü Bülten</a></div>'+links
        count='<p id="count"></p>'
        if count in body and '</select></label>' in body:
            body=body.replace(count,'',1).replace('</select></label>','</select></label>'+count,1)
        controls=re.search(r'<label>Tarih <select id="day">.*?</select></label><p id="count"></p>',body,re.S)
        if controls:
            body=body[:controls.start()]+'<div class="pt-tools">'+controls[0]+links+'</div>'+body[controls.end():]
            links=''
    if page=='daily-picks':
        picks=re.findall(r'data-count="(\d+)"',body)
        lead=stats([(len(picks),'Rapor anındaki maç'),(sum(map(int,picks)),'Rapor anındaki seçenek')])
    if page=='live-audit':
        body=re.sub(r'^<a href="legacy-live-audit.html">.*?</a>',lambda m:chips(m[0]),body,count=1)
    if page.startswith('rc') and links:
        m=re.match(r'(\s*(?:<main>\s*)?<div class="cards">\s*(?:(?:<article>.*?</article>|<div>.*?</div>)\s*)+</div>)',body,re.S)
        if m:
            body=body[:m.end()]+links+body[m.end():]
            links=''
    return top,lead+links+body

def theme(source,page,css,context=None):
    if MARK in source:
        return re.sub(r'<nav class="pt-nav"[^>]*>.*?</nav>',navigation(page),source,count=1,flags=re.S)
    if re.search(r'http-equiv=["\x27]?refresh',source,re.I):
        return source
    # The legacy table builder iterates its header as a data row.
    # Only real numbers can be assigned to HTMLMeterElement.value.
    if page=='validation':
        source=source.replace("if(k==='mean_probability'||k==='observed'){const m=document.createElement('meter')",
                              "if((k==='mean_probability'||k==='observed')&&Number.isFinite(r[k])){const m=document.createElement('meter')")
    # Replace script blocks with opaque references. Never parse strings inside a script.
    scripts=[]
    def keep(m):
        scripts.append(m[0])
        return f'<!--pt-js-{len(scripts)}-->'
    s=SCRIPTS.sub(keep,source)
    if page=='piyasa':
        # Keep the market page as the reference. Only unify navigation.
        s=re.sub(r'<nav\b[^>]*>.*?</nav>',navigation(page),s,1,flags=re.I|re.S)
        s=s.replace('</head>','<style '+MARK+'>'+css.split('/* CONTENT */')[0]+'</style></head>',1)
    else:
        styles=STYLE.findall(s)
        s=STYLE.sub('',s)
        title=re.search(r'<title[^>]*>.*?</title>',s,re.I|re.S)
        title=title[0] if title else '<title>'+escape(page)+' · Günlük Futbol Analizi</title>'
        body=re.sub(r'<!doctype[^>]*>|</?(?:html|body|head)\b[^>]*>|<meta\b[^>]*>|<title[^>]*>.*?</title>','',s,flags=re.I|re.S).strip()
        top,body=body_parts(page,body,context or {})
        # Wrapping static tables keeps long rows scrollable without altering table contents.
        body=re.sub(r'(<table\b[^>]*>.*?</table>)',r'<div class="pt-table">\1</div>',body,flags=re.I|re.S)
        s=('<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
           title+''.join(styles)+'<style '+MARK+'>'+css+'</style></head><body class="pt-site" data-page="'+escape(page,quote=True)+'">'+
           top+'<div id="pt-content">'+body+'</div></body></html>')
    for i,script in enumerate(scripts,1):
        s=s.replace(f'<!--pt-js-{i}-->',script,1)
    if SCRIPTS.findall(s)!=scripts or s.count(MARK)!=1:
        raise ValueError('Tema denetimi başarısız: '+page)
    return s

def counters(folder):
    import json
    result={}
    if (folder/'daily-picks.html').is_file():
        result['picks']=len(re.findall(r'<article\b[^>]*class="card pick"',(folder/'daily-picks.html').read_text(encoding='utf8')))
    try:
        data=json.loads((folder/'piyasa.json').read_text(encoding='utf8'))
        if data.get('protocol')=='Package3-publication-v1':
            status=json.loads((folder/'production4-status.json').read_text(encoding='utf8'))
            state={'day':status['date'],'protocol':data['protocol']}
        else:
            state=json.loads((folder/'rc13-status.json').read_text(encoding='utf8'))
        if data['day']==state['day'] and data['protocol']==state['protocol'] and not data['preview']:
            result['market']=sum(bool(m['rows']) for m in data['matches'])
    except (OSError,KeyError,TypeError,ValueError):
        pass
    return result

def apply(folder,pages=()):
    css=(HERE/'site_tema.css').read_text(encoding='utf8')
    targets=[folder/(page+'.html') for page in pages] if pages else sorted(folder.glob('*.html'))
    if not targets:
        raise ValueError('HTML bulunamadı')
    context=counters(folder)
    changed=0
    for path in targets:
        if path.is_symlink() or path.parent!=folder:
            raise ValueError('Beklenmeyen dosya yolu')
        original=path.read_text(encoding='utf8')
        updated=theme(original,path.stem,css,context)
        if updated!=original:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',delete=False,dir=folder) as tmp:
                tmp.write(updated)
            os.chmod(tmp.name,path.stat().st_mode & 0o777)
            os.replace(tmp.name,path)
            changed+=1
    print(f'Tema kontrolü · {len(targets)} HTML · {changed} güncellendi')
    return changed

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('pages',nargs='*')
    apply(Path('docs'),args.parse_args().pages)
