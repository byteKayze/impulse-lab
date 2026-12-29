import json, pathlib, subprocess, sys, tempfile, shutil
binary=pathlib.Path(sys.argv[1]).resolve(); root=pathlib.Path(sys.argv[2]).resolve()
def run(*a, success=True):
 p=subprocess.run([binary,*map(str,a)],capture_output=True,text=True,timeout=20)
 assert (p.returncode==0)==success,(p.returncode,p.stdout,p.stderr)
 return json.loads(p.stdout) if success else None
def compare(a,b,path=''):
 if isinstance(b,dict):
  assert a.keys()==b.keys(),(path,a.keys(),b.keys())
  for k in b: compare(a[k],b[k],path+'/'+k)
 elif isinstance(b,list):
  assert len(a)==len(b)
  for i,v in enumerate(b): compare(a[i],v,path+'/'+str(i))
 elif isinstance(b,(float,int)) and not isinstance(b,bool):
  assert abs(a-b)<=1e-8*max(1,abs(b)),(path,a,b)
 else: assert a==b,(path,a,b)
for name,folder,expected in [('linux',root/'linux-source/linux-results',root/'linux-independent-crosscheck.json'),('windows',root/'windows',root/'windows/independent-replay.json')]:
 compare(run('replay',folder),json.loads(expected.read_text()),name)
 print(name,'replay PASS')
run('check',root)
print('manifest PASS')
with tempfile.TemporaryDirectory() as t:
 p=pathlib.Path(t)
 for name in ['trials.jsonl','frozen_policy.json','meta.json','summary.json']: shutil.copy(root/'windows'/name,p/name)
 original=(p/'trials.jsonl').read_text(); lines=original.splitlines()
 for variant in [lines[:-1], lines[:-1]+[lines[0]], [lines[1],lines[0]]+lines[2:], [json.dumps(dict(json.loads(lines[0]),wall_s=-1))]+lines[1:], [json.dumps(dict(json.loads(lines[0]),timings=dict(json.loads(lines[0])['timings'],cache_n=1)))]+lines[1:], [lines[0][:-1]+',"wall_s":1}']+lines[1:]]:
  (p/'trials.jsonl').write_text('\n'.join(variant)+'\n');run('replay',p,success=False)
 (p/'trials.jsonl').write_text(original)
 f=json.loads((p/'frozen_policy.json').read_text()); f['copy']['mode']='plain';(p/'frozen_policy.json').write_text(json.dumps(f));run('replay',p,success=False)
 (p/'frozen_policy.json').write_bytes((root/'windows/frozen_policy.json').read_bytes())
 for key,val in [('tokens',[]),('tokens',[4294967295]),('wall_s',1e308)]:
  (p/'trials.jsonl').write_text('\n'.join([json.dumps(dict(json.loads(lines[0]),**{key:val}))]+lines[1:])+'\n');run('replay',p,success=False)
 (p/'trials.jsonl').write_text(original)
 for name in ['meta.json','summary.json']:
  old=(p/name).read_bytes();(p/name).write_text('{}');run('replay',p,success=False);(p/name).write_bytes(old)
 print('12 malformed replay controls PASS')
with tempfile.TemporaryDirectory() as t:
 p=pathlib.Path(t)/'fixture';shutil.copytree(root,p);(p/'RESULTS.md').write_text('tampered');run('check',p,success=False)
 print('tampered manifest PASS')
