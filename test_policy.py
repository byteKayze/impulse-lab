import unittest
from bench import choose,prompt_score
class PolicyTests(unittest.TestCase):
 def data(self, fixed_copy=.7, fixed_other=1.1, bad_copy=False):
  dev=[{'id':'copy','prompt':'Повтори дословно строку.'},{'id':'new','prompt':'Расскажи о дисках.'}]; rows=[]
  for x in dev:
   for mode in ('plain','n4m8','n6m16'):
    for i in range(3):
     cost=1.0 if mode=='plain' else (fixed_copy if x['id']=='copy' else fixed_other) if mode=='n4m8' else 1.2
     ids=[42,6] if bad_copy and x['id']=='copy' and mode=='n4m8' else [42,5]
     rows.append({'id':x['id'],'mode':mode,'wall_s':cost,'tokens':ids})
  return rows,dev
 def test_prompt_score(self):
  self.assertGreater(prompt_score('Повтори дословно строку'),prompt_score('Объясни архитектуру'))
  self.assertEqual(prompt_score(''),0)
 def test_gate_selects_copy(self):
  rows,dev=self.data();p=choose(rows,dev);self.assertEqual(p['fixed_mode'],'n4m8');self.assertEqual(p['picked_dev']['enabled'],['copy'])
 def test_gate_abstains_without_three_percent_gain(self):
  rows,dev=self.data(fixed_copy=.98);p=choose(rows,dev);self.assertEqual(p['picked_dev']['enabled'],[])
 def test_gate_abstains_on_output_mismatch(self):
  rows,dev=self.data(bad_copy=True);p=choose(rows,dev);self.assertEqual(p['picked_dev']['enabled'],[])
 def test_ignores_holdout_data(self):
  rows,dev=self.data();x=choose(rows,dev);rows += [{'id':'holdout','mode':'plain','wall_s':99999,'tokens':[123]}];self.assertEqual(x,choose(rows,dev))
if __name__=='__main__':unittest.main()
