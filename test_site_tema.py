import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from site_tema import theme, apply, MARK, NAV, counters

class SiteTemaTests(unittest.TestCase):
    def test_original_script_ids_and_links(self):
        script='<script>const a="<h1>örnek</h1>";</script>'
        body=('<header><h1>Rapor</h1><a href="abc.csv" download>CSV</a></header>'
              '<label>Lig<select id="lg"><option>Tümü</option></select></label>'
              '<table><tr><td>48.3%</td></tr></table>'+script)
        s=theme(body,'rc1','')
        for old in [script,'id="lg"','<option>Tümü</option>','href="abc.csv" download','<td>48.3%</td>']:
            self.assertIn(old,s)
        self.assertEqual(theme(s,'rc1',''),s)
        self.assertEqual(s.count('aria-current'),1)
        for page,_ in NAV:
            self.assertIn('href="'+page+'.html"',s)

    def test_market(self):
        body='<head></head><header><nav>test</nav><h1>Piyasa Tahminleri</h1></header><main>veri</main>'
        s=theme(body,'piyasa','nav{}/* CONTENT */.pt-site{}')
        self.assertIn('<main>veri</main>',s)
        self.assertIn('href="piyasa.html" aria-current="page"',s)
        self.assertNotIn('.pt-site',s)

    def test_index(self):
        s=theme('<h1>Günlük</h1><article class="card fixture" data-league="A"></article>','index','')
        self.assertIn('<strong>1</strong>Analiz edilen maç',s)
        self.assertIn('<strong>1</strong>Analiz edilen lig',s)

    def test_applies_only_once_to_html(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            raw='<meta http-equiv="refresh" content="0;url=index.html">'
            (root/'final4.html').write_text(raw)
            (root/'beta4.html').write_text('<h1>Beta</h1>')
            (root/'piyasa.json').write_text('{"day":"B"}')
            (root/'rc13-status.json').write_text('{"day":"A"}')
            self.assertNotIn('market',counters(root))
            self.assertEqual(apply(root),1)
            self.assertEqual(apply(root),0)
            self.assertEqual((root/'beta4.html').read_text().count(MARK),1)
            self.assertEqual((root/'final4.html').read_text(),raw)
            self.assertEqual((root/'piyasa.json').read_text(),'{"day":"B"}')

    def test_validation_table(self):
        fragment="<script>if(k==='mean_probability'||k==='observed'){const m=document.createElement('meter');m.value=r[k]}</script>"
        html=theme('<h1>Tablo</h1>'+fragment,'validation','')
        self.assertIn('Number.isFinite(r[k])',html)
        self.assertIn(fragment,theme('<h1>Tablo</h1>'+fragment,'other',''))
