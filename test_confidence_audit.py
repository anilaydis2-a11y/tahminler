import unittest
from confidence_audit import summarize
class Test(unittest.TestCase):
 def test_threshold(self):
  p={'1x2':{'1':.8,'X':.1,'2':.1},'btts':{'yes':.81,'no':.19},'htft':{'1/1':1},'ou':{k:{'over':.7,'under':.3} for k in ('1.5','2.5','3.5')},'corners':{s+'_'+k:v for k in ('8_5','9_5','10_5') for s,v in [('over',.2),('under',.8)]}}
  r={x['market']:x for x in summarize([{'prediction':p}])};self.assertEqual(len(r),9);self.assertEqual(r['1X2']['above80'],0);self.assertEqual(r['BTTS']['above80'],1);self.assertEqual(r['CORNER 8.5']['above80'],0)
  p['btts']['yes']=.9
  with self.assertRaises(ValueError):summarize([{'prediction':p}])
