import unittest
import numpy as np
import v5


class TestV5(unittest.TestCase):
    def test_market(self):
        r = dict(AvgH=2,AvgD=4,AvgA=4,AvgCH=1.1)
        r.update({'Avg>2.5':2,'Avg<2.5':2})
        np.testing.assert_allclose(v5.odds(r),[.5,.25,.25,.5])
        r['AvgH'] = 0
        self.assertIsNone(v5.odds(r))

    def test_missing(self):
        self.assertIsNone(v5.odds({'AvgCH':2}))
        self.assertEqual(v5.targets(dict(FTHG='0',FTAG='1')),[0,0,0,0,-1,-1,-1,2,-1])

    def test_labels(self):
        for ht,idx in [(('1','0'),1),(('0','1'),7)]:
            r = dict(FTHG='1',FTAG='1',HTHG=ht[0],HTAG=ht[1],HC='5',AC='4')
            self.assertEqual(v5.targets(r),[1,0,0,1,1,0,0,1,idx])

    def test_dates(self):
        rows = {(day,'L','A',opp):dict(FTHG='2',FTAG='0')
                for day,opp in [('2025-01-01','B'),('2025-01-01','C'),('2025-01-02','D')]}
        x = v5.features(rows)
        rows[min(rows)]['FTHG']='5'
        y = v5.features(rows)
        np.testing.assert_array_equal(x[:2],y[:2])
        self.assertNotEqual(x[2,0],y[2,0])

    def test_threshold(self):
        p = np.full(120,.81)
        self.assertIsNone(v5.cutoff(p[:99],np.ones(99),.7))
        self.assertIsNone(v5.cutoff(p,np.arange(120)<84,.7))
        self.assertEqual(v5.cutoff(p,np.ones(120),.8),.8)
