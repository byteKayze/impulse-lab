#!/usr/bin/env python3
"""Validate the complete fixed Windows experiment, then emit four bounded public-safe files."""
import argparse, base64, gzip, hashlib, json, pathlib, random, re
from warmbench import (ROOT, MODES, MODEL_HASH, RUNTIME_HASH, RUNTIME_COMMIT, MAX_ROW_BYTES, MAX_JSON_BYTES,
                       read_corpus, validate_rows, freeze, report, sha, safe_label)
FILES=('meta.json','frozen_policy.json','summary.json','trials.jsonl')
CAPS={n:MAX_JSON_BYTES for n in FILES}
CAPS['trials.jsonl']=288*MAX_ROW_BYTES
CHUNK=2048
MAX_ENCODED=1100000
META_KEYS={'os','os_release','cpu_arch','cpu_model','runtime_build','runtime_commit','runtime_archive_sha256','model_sha256',
 'server_sha256','cpu_count','threads','tokens','runs','modes','corpus_sha256','harness_sha256',
 'ordered_unique_within_block','mode_order_seed','not_cold_disk_cache'}
def digest(data):return hashlib.sha256(data).hexdigest()
def decode(raw):
 def pairs(items):
  x={}
  for k,v in items:
   if k in x:raise ValueError('duplicate JSON key')
   x[k]=v
  return x
 def invalid(constant):raise ValueError('nonfinite JSON value')
 return json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)
def collect(folder):
 if not folder.is_dir() or folder.is_symlink() or {p.name for p in folder.iterdir()}!=set(FILES):raise ValueError('expected only four structured result files')
 raw={}
 for name in FILES:
  p=folder/name
  if not p.is_file() or p.is_symlink():raise ValueError('unexpected result file type')
  with p.open('rb') as f:raw[name]=f.read(CAPS[name]+1)
  if not 0<len(raw[name])<=CAPS[name]:raise ValueError('file exceeds public export bound')
 meta=decode(raw['meta.json'])
 if set(meta)!=META_KEYS or not all(safe_label(meta[k]) for k in ('os','os_release','cpu_arch','cpu_model')):raise ValueError('invalid metadata fields')
 wanted={'os':'Windows','runtime_build':13368,'runtime_commit':RUNTIME_COMMIT,'runtime_archive_sha256':RUNTIME_HASH['Windows'],
 'model_sha256':MODEL_HASH,'threads':4,'tokens':64,'runs':3,'modes':MODES,'corpus_sha256':sha(ROOT/'corpus.json'),
 'harness_sha256':sha(ROOT/'warmbench.py'),'ordered_unique_within_block':True,'mode_order_seed':631824,'not_cold_disk_cache':True}
 if any(type(meta[k])!=type(v) or meta[k]!=v for k,v in wanted.items()) or meta['cpu_arch'].lower() not in ('x86_64','amd64') or type(meta['cpu_count']) is not int or not 1<=meta['cpu_count']<=4096 or not isinstance(meta['server_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',meta['server_sha256']):raise ValueError('metadata does not match frozen Windows experiment')
 lines=raw['trials.jsonl'].splitlines()
 if len(lines)!=288 or any(not 0<len(l)<MAX_ROW_BYTES for l in lines):raise ValueError('expected exactly 288 bounded trial rows')
 rows=[decode(l) for l in lines]
 if any(r.get('split') not in ('dev','holdout') for r in rows):raise ValueError('invalid split')
 corpus=read_corpus();cats=list(corpus['dev'])
 for split in ('dev','holdout'):validate_rows(rows,corpus,split,3,64)
 # Verify the exact preregistered deterministic order, not merely aggregate count.
 rng=random.Random(631824);expected=[]
 for split in ('dev','holdout'):
  tasks=[(rep,c) for rep in range(3) for c in cats];rng.shuffle(tasks)
  for rep,c in tasks:
   order=list(MODES);rng.shuffle(order)
   for mode in order:
    for pos,p in enumerate(corpus[split][c]):expected.append((split,c,rep,mode,pos,p['id']))
 if expected!=[(r['split'],r['category'],r['rep'],r['mode'],r['position'],r['id']) for r in rows]:raise ValueError('unexpected trial order')
 policy=freeze(rows,cats)
 if decode(raw['frozen_policy.json'])!=policy or decode(raw['summary.json'])!=report(rows,cats,policy):raise ValueError('stored summaries do not match raw trials')
 packed=[];total=0
 for name in FILES:
  data=raw[name];gz=gzip.compress(data,compresslevel=9,mtime=0);encoded=base64.b64encode(gz).decode('ascii');total+=len(encoded)
  chunks=[encoded[i:i+CHUNK] for i in range(0,len(encoded),CHUNK)]
  packed.append((name,len(data),digest(data),len(gz),digest(gz),chunks))
 if total>MAX_ENCODED:raise ValueError('compressed export too large')
 return packed
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=pathlib.Path);a=p.parse_args()
 packed=collect(a.folder)
 # Emit no data until all files and all measurements are validated.
 for name,size,sha256,gz_size,gz_sha256,chunks in packed:
  print(f'IMPULSE_CI FILE {name} {size} {sha256} {gz_size} {gz_sha256} {len(chunks)}',flush=True)
  for i,chunk in enumerate(chunks,1):print(f'IMPULSE_CI CHUNK {name} {i}/{len(chunks)} {chunk}',flush=True)
 print('IMPULSE_CI COMPLETE 4 288',flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit(f'export refused ({type(e).__name__}); no data emitted') from None
