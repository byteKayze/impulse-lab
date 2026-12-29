import unittest, pathlib, tempfile, zipfile
from warmbench import parity, freeze, report, MODES
from reproduce import safe_path, unpack
def fake(mode,rep,id,pos,t=1,tokens=(1,2),split='dev'):
 return {'mode':mode,'rep':rep,'id':id,'position':pos,'wall_s':t,'ttft_s':.1,'rss_peak_kib':10,'model_ready_s':.3 if pos==0 else None,'tokens':tokens,'split':split,'category':'copy'}
class Tests(unittest.TestCase):
 def test_parity_requires_stability(self):
  a=[fake('plain',0,'p',0),fake('plain',1,'p',0)]
  b=[fake('simple',0,'p',0),fake('simple',1,'p',0,tokens=(1,3))]
  self.assertFalse(parity(a,b));self.assertTrue(parity(a,a))
 def test_parity_requires_all_ids(self):
  self.assertFalse(parity([fake('plain',0,'p',0)],[]))
 def test_freeze_prefers_equal_fast_mode(self):
  rows=[fake(m,r,'p'+str(i),i,t=(.6 if m=='simple' else .5 if m=='mod-dense' else 1),tokens=(1,3) if m=='mod-dense' else (1,2)) for m in MODES for r in range(3) for i in range(3)]
  self.assertEqual(freeze(rows,['copy'])['copy']['mode'],'simple')
 def test_abstain_small_gain(self):
  rows=[fake(m,r,'p'+str(i),i,t=.99 if m!='plain' else 1) for m in MODES for r in range(3) for i in range(3)]
  self.assertEqual(freeze(rows,['copy'])['copy']['mode'],'plain')
 def test_report_suppresses_nonparity(self):
  rows=[fake(m,r,'p'+str(i),i,t=.5 if m=='simple' else 1,tokens=(1,3) if m=='simple' else (1,2),split='holdout') for m in MODES for r in range(3) for i in range(3)]
  x=report(rows,['copy'],{'copy':{'mode':'simple'}})
  self.assertIsNone(x['equivalent_speedup']);self.assertFalse(x['exact_parity_all_selected'])
 def test_archive_path(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   for p in ('../escape','C:/bad','/absolute','nested/../../bad','nested\\..\\..\\bad'):
    with self.assertRaises(ValueError):safe_path(root,p)
 def test_archive_valid_and_escape(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); archive=root/'a.zip'
   with zipfile.ZipFile(archive,'w') as z:z.writestr('folder/a.txt','okay')
   unpack(archive,root/'x');self.assertEqual((root/'x/folder/a.txt').read_text(),'okay')
   with zipfile.ZipFile(archive,'w') as z:z.writestr('../bad.txt','bad')
   with self.assertRaises(ValueError):unpack(archive,root/'y')
   self.assertFalse((root/'bad.txt').exists())
if __name__=='__main__':unittest.main()
