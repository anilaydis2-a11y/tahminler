import unittest,json,re,csv
from pathlib import Path
import production401 as p
class Integration(unittest.TestCase):
    def test_matrix(self):
        s=(p.D/'performance-matrix.html').read_text(); d=json.loads(re.search(r'id="data">(.*?)</script>',s,re.S)[1]); self.assertEqual(len(d['leagues']),14); self.assertEqual(len(d['markets']),9); self.assertTrue(all(r['version']==p.prod.VERSION for r in d['rows']))
    def test_active_archive(self):
        rows=json.loads((p.D/'live-audit.json').read_text())['details']; self.assertTrue(all(r['version']==p.prod.VERSION for r in rows)); self.assertTrue(all(r['market'] in p.matrix.MARKETS for r in rows))
        with (p.D/'production4-calibration.csv').open(encoding='utf-8-sig') as f: self.assertEqual(sum(int(r['n']) for r in csv.DictReader(f) if r['league']=='Tümü'),sum(r['status'] in ('Doğru','Yanlış') for r in rows))
    def test_distributions(self):
        for path in p.A.glob('*.json'):
            for x in json.loads(path.read_text()).values():
                q=p.distributions(x['prediction']); self.assertEqual(len(q),9)
                for v in q.values(): self.assertAlmostEqual(sum(v.values()),1)
if __name__=='__main__': unittest.main()
