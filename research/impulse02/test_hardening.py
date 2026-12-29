import base64, gzip, hashlib, io, json, os, pathlib, random, tempfile, unittest, zipfile
from unittest.mock import patch
import warmbench as w
import reproduce as r
import export_ci as e

def fake_rows():
 corpus=w.read_corpus();cats=list(corpus['dev']);rows=[];rng=random.Random(631824)
 for split in ('dev','holdout'):
  tasks=[(rep,c) for rep in range(3) for c in cats];rng.shuffle(tasks)
  for rep,c in tasks:
   order=list(w.MODES);rng.shuffle(order)
   for mode in order:
    for pos,p in enumerate(corpus[split][c]):
     rows.append({'split':split,'category':c,'mode':mode,'rep':rep,'position':pos,'id':p['id'],
      'wall_s':1.0 if mode=='plain' else 0.9,'ttft_s':.1,'model_ready_s':.2 if pos==0 else None,
      'rss_peak_kib':600000,'tokens':[123,456],'stop_type':'eos',
      'timings':{'cache_n':0,'predicted_n':2}})
 return corpus,cats,rows

def fixture(folder):
 corpus,cats,rows=fake_rows()
 meta={'os':'Windows','os_release':'2025Server','cpu_arch':'AMD64','cpu_model':'Synthetic CPU',
       'cpu_count':4,'runtime_build':13368,'runtime_commit':w.RUNTIME_COMMIT,
       'runtime_archive_sha256':w.RUNTIME_HASH['Windows'],'model_sha256':w.MODEL_HASH,
       'server_sha256':'a'*64,'threads':4,'tokens':64,'runs':3,'modes':w.MODES,
       'corpus_sha256':w.sha(w.ROOT/'corpus.json'),'harness_sha256':w.sha(w.ROOT/'warmbench.py'),
       'ordered_unique_within_block':True,'mode_order_seed':631824,'not_cold_disk_cache':True}
 policy=w.freeze(rows,cats)
 w.save(folder/'meta.json',meta);w.save(folder/'frozen_policy.json',policy)
 w.save(folder/'summary.json',w.report(rows,cats,policy))
 (folder/'trials.jsonl').write_text(''.join(json.dumps(x,separators=(',',':'))+'\n' for x in rows),encoding='utf-8')
 return corpus,rows

class Hardening(unittest.TestCase):
 def test_complete_ordered_export_roundtrip(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);_,rows=fixture(root);self.assertEqual(len(rows),288)
   packed=e.collect(root);self.assertEqual([x[0] for x in packed],list(e.FILES))
   for name,size,sha,gz_size,gz_sha,chunks in packed:
    self.assertTrue(all(len(c)<=e.CHUNK for c in chunks))
    gz=base64.b64decode(''.join(chunks));self.assertEqual(len(gz),gz_size);self.assertEqual(e.digest(gz),gz_sha)
    data=gzip.decompress(gz);self.assertEqual(data,(root/name).read_bytes());self.assertEqual(len(data),size);self.assertEqual(e.digest(data),sha)

 def test_missing_duplicate_stop_and_cache_refused(self):
  c,_,rows=fake_rows();w.validate_rows(rows,c,'dev',3,64)
  for invalid in [rows[:-1],rows[:-1]+[rows[-2]]]:
   with self.assertRaises(ValueError):w.validate_rows(invalid,c,'holdout',3,64)
  bad=dict(rows[0],timings={'cache_n':1})
  with self.assertRaises(ValueError):w.check_row(bad,64)
  self.assertFalse(w.parity([rows[0]],[dict(rows[0],rep=9)]))
  self.assertFalse(w.parity([rows[0]],[dict(rows[0],stop_type='limit')]))

 def test_export_rejects_text_extra_file_and_wrong_policy(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);fixture(root)
   p=root/'trials.jsonl';original=p.read_bytes();rows=[json.loads(s) for s in original.splitlines()]
   rows[0]['output']='forbidden generated text';p.write_text(''.join(json.dumps(x)+'\n' for x in rows))
   with self.assertRaises(ValueError):e.collect(root)
   p.write_bytes(original);extra=root/'server.log';extra.write_text('not public')
   with self.assertRaises(ValueError):e.collect(root)
   extra.unlink();p=root/'frozen_policy.json';data=json.loads(p.read_bytes());data['copy']['mode']='plain';p.write_text(json.dumps(data))
   with self.assertRaises(ValueError):e.collect(root)

 def test_sse_no_text_and_token_bound(self):
  class Res(io.BytesIO):
   pass
  raw=b'data: {"tokens":[42],"content":"test"}\n\ndata: {"tokens":[99],"stop":true,"stop_type":"eos","timings":{"cache_n":0,"ignored":"secret"}}\n\n'
  result=w.complete(lambda *a,**k:Res(raw),'synthetic',64)
  self.assertNotIn('output',result);self.assertEqual(result['tokens'],[42,99]);self.assertEqual(result['timings'],{'cache_n':0})
  with self.assertRaises(ValueError):w.complete(lambda *a,**k:Res(raw),'synthetic',1)
  with self.assertRaises(ValueError):w.complete(lambda *a,**k:Res(b'data: '+b' '*w.MAX_SSE_LINE+b'\n'),'synthetic',64)

 def test_fetch_exact_bound_and_cleanup(self):
  class Response(io.BytesIO):
   headers={}
  class Opener:
   def __init__(self,data):self.data=data
   def open(self,*a,**k):return Response(self.data)
  url='https://github.com/example';data=b'fixture';sha=hashlib.sha256(data).hexdigest()
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);out=root/'asset'
   for illegal in (data+b'x',data[:-1],b'X'+data[1:]):
    with patch('urllib.request.build_opener',return_value=Opener(illegal)):
     with self.assertRaises(ValueError):r.fetch(url,out,sha,len(data))
    self.assertEqual(list(root.iterdir()),[])
   with patch('urllib.request.build_opener',return_value=Opener(data)):r.fetch(url,out,sha,len(data))
   self.assertEqual(out.read_bytes(),data)
   with self.assertRaises(ValueError):r.fetch(url,out,sha,len(data)+1)

 def test_extraction_bounds_and_windows_forms(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d)
   for name in ('NUL.txt','a.','folder/CON','a:stream','folder/control\x01'):
    with self.assertRaises(ValueError):r.safe_path(root,name)
   z=root/'small.zip'
   with zipfile.ZipFile(z,'w') as f:f.writestr('folder/a.txt','12345')
   with patch.object(r,'MAX_EXPANDED',4):
    with self.assertRaises(ValueError):r.unpack(z,root/'limited')
   self.assertFalse((root/'limited/folder/a.txt').exists())

 def test_child_environment_has_no_credentials(self):
  with patch.dict(os.environ,{'GITHUB_TOKEN':'test value','OPENAI_API_KEY':'test value','LLAMA_ARG_THREADS':'9'}):
   self.assertTrue(set(w.clean_env())<={k for k in os.environ if k.upper() in w.SAFE_ENV})
   for k in ('GITHUB_TOKEN','OPENAI_API_KEY','LLAMA_ARG_THREADS'):self.assertNotIn(k,w.clean_env())

if __name__=='__main__':unittest.main()
