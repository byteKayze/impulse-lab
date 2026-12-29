#!/usr/bin/env python3
"""IMPULSE warm-history follow-up: standard-library Linux/Windows CPU harness."""
import argparse, contextlib, hashlib, json, os, pathlib, platform, random, secrets, socket, statistics, subprocess, time, urllib.error, urllib.request, re, math
ROOT=pathlib.Path(__file__).resolve().parent
MODES={
 'plain':['--spec-type','none'],
 'simple':['--spec-type','ngram-simple','--spec-ngram-simple-size-n','6','--spec-ngram-simple-size-m','16'],
 'mod-default':['--spec-type','ngram-mod'],
 'mod-dense':['--spec-type','ngram-mod','--spec-ngram-mod-n-match','24','--spec-ngram-mod-n-min','4','--spec-ngram-mod-n-max','24']}
MODEL_HASH='74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'
RUNTIME_HASH={'Windows':'6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f','Linux':'20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83'}
RUNTIME_COMMIT='7b923e60af99239b876f33c192b736623ab573cf'
MAX_ROW_BYTES=2048
MAX_TRIAL_BYTES=4*1024*1024
MAX_JSON_BYTES=64*1024
MAX_SSE_LINE=64*1024
MAX_SSE_BYTES=2*1024*1024
STOP_TYPES={'eos','limit','word'}
TIMING_KEYS={'cache_n','prompt_n','prompt_ms','prompt_per_token_ms','prompt_per_second','predicted_n','predicted_ms','predicted_per_token_ms','predicted_per_second','draft_n','draft_n_accepted'}
SAFE_ENV={'PATH','SYSTEMROOT','SYSTEMDRIVE','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','LANG','LC_ALL','LC_CTYPE'}
ROW_KEYS={'wall_s','ttft_s','tokens','timings','stop_type','split','category','mode','rep','id','position','model_ready_s','rss_peak_kib'}
def valid_args(runs,threads,tokens):return 1<=runs<=20 and 1<=threads<=32 and 16<=tokens<=128
def number(x):return type(x) in (float,int) and math.isfinite(x) and 0<=x<=1e12
def safe_label(x):return isinstance(x,str) and len(x)<=160 and re.fullmatch(r'[A-Za-z0-9 .(),_+\-]*',x) is not None
def check_row(r,n):
 if set(r)!=ROW_KEYS:raise ValueError('unexpected row fields')
 if not all(number(r[k]) and r[k]>0 for k in ('wall_s','ttft_s')) or r['ttft_s']>r['wall_s']:raise ValueError('invalid timing')
 if type(r['position']) is not int or r['position'] not in (0,1,2) or type(r['rep']) is not int or r['rep']<0:raise ValueError('invalid block key')
 if (not number(r['model_ready_s']) or r['model_ready_s']<=0) if r['position']==0 else r['model_ready_s'] is not None:raise ValueError('invalid readiness')
 if r['rss_peak_kib'] is not None and (type(r['rss_peak_kib']) is not int or not 0<r['rss_peak_kib']<=2**40):raise ValueError('invalid working set')
 if not isinstance(r['tokens'],list) or not 1<=len(r['tokens'])<=n or any(type(t) is not int or not 0<=t<=1000000 for t in r['tokens']):raise ValueError('invalid token stream')
 if r['stop_type'] not in STOP_TYPES:raise ValueError('invalid stop type')
 t=r['timings']
 if not isinstance(t,dict) or not set(t)<=TIMING_KEYS or not all(number(v) for v in t.values()):raise ValueError('invalid engine timing fields')
 if t.get('cache_n')!=0:raise ValueError('prompt-cache reuse or missing counter')
 if 'draft_n_accepted' in t and ('draft_n' not in t or t['draft_n_accepted']>t['draft_n']):raise ValueError('invalid acceptance counter')
def validate_rows(rows,corpus,split,runs,n):
 expected={(cat,mode,rep,p['id'],pos) for cat,block in corpus[split].items() for mode in MODES for rep in range(runs) for pos,p in enumerate(block)}
 selected=[r for r in rows if r['split']==split]
 actual=[(r['category'],r['mode'],r['rep'],r['id'],r['position']) for r in selected]
 if len(actual)!=len(expected) or set(actual)!=expected:raise ValueError('incomplete or duplicate paired blocks')
 for r in selected:check_row(r,n)

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''): h.update(b)
 return h.hexdigest()
def save(p,x):
 data=(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
 if len(data)>MAX_JSON_BYTES:raise ValueError('structured result exceeds size limit')
 with p.open('xb') as f:f.write(data)
def clean_env(): return {k:v for k,v in os.environ.items() if k.upper() in SAFE_ENV}
def read_corpus():
 return json.loads((ROOT/'corpus.json').read_text(encoding='utf-8'))
def working_set(pid):
 try:
  if os.name=='nt':
   import ctypes,ctypes.wintypes as wt
   class C(ctypes.Structure):
    _fields_=[('cb',wt.DWORD),('pagefault',wt.DWORD)]+[(s,ctypes.c_size_t) for s in ('peak','current','quota_peak_paged','quota_paged','quota_peak_nonpaged','quota_nonpaged','pagefile','peak_pagefile')]
   kernel=ctypes.WinDLL('kernel32',use_last_error=True); psapi=ctypes.WinDLL('psapi',use_last_error=True)
   kernel.OpenProcess.argtypes=[wt.DWORD,wt.BOOL,wt.DWORD]; kernel.OpenProcess.restype=wt.HANDLE
   kernel.CloseHandle.argtypes=[wt.HANDLE]; psapi.GetProcessMemoryInfo.argtypes=[wt.HANDLE,ctypes.POINTER(C),wt.DWORD]
   h=kernel.OpenProcess(0x1000|0x0010,False,pid)
   if not h: return None
   try:
    x=C();x.cb=ctypes.sizeof(x)
    return x.peak//1024 if psapi.GetProcessMemoryInfo(h,ctypes.byref(x),x.cb) else None
   finally: kernel.CloseHandle(h)
  return int(next(l for l in pathlib.Path(f'/proc/{pid}/status').read_text().splitlines() if l.startswith('VmHWM:')).split()[1])
 except (OSError,ValueError,StopIteration,AttributeError): return None
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise ValueError('local API redirect denied')
@contextlib.contextmanager
def server(a,mode):
 with socket.socket() as reserve: reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1]
 key=secrets.token_urlsafe(24)
 argv=[str(a.server),'-m',str(a.model),'-ngl','0','-c','1024','-t',str(a.threads),'-tb',str(a.threads),'-np','1','--host','127.0.0.1','--port',str(port),'--api-key',key,'--no-cache-prompt','--cache-ram','0']+MODES[mode]
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 def request(endpoint,data=None,timeout=1):
  req=urllib.request.Request(f'http://127.0.0.1:{port}'+endpoint,data=data,headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
  return opener.open(req,timeout=timeout)
 t=time.perf_counter(); p=subprocess.Popen(argv,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=clean_env(),cwd=a.server.parent)
 try:
  while time.perf_counter()-t<90:
   if p.poll() is not None: raise RuntimeError('server exited before health status')
   try:
    with request('/health',timeout=.4) as resp:
     if resp.status==200: break
   except (OSError,urllib.error.URLError):pass
   time.sleep(.04)
  else: raise RuntimeError('server health timeout')
  yield request,time.perf_counter()-t,p.pid
 finally:
  if p.poll() is None:p.terminate()
  try:p.wait(5)
  except subprocess.TimeoutExpired:p.kill();p.wait()
def complete(req,prompt,n):
 framed='<|im_start|>system\nТы полезный помощник.<|im_end|>\n<|im_start|>user\n'+prompt+'<|im_end|>\n<|im_start|>assistant\n'
 payload={'prompt':framed,'n_predict':n,'temperature':0,'seed':42,'stream':True,'cache_prompt':False,'return_tokens':True}
 t=time.perf_counter(); first=None; tokens=[]; final=None
 with req('/completion',json.dumps(payload,ensure_ascii=False).encode(),timeout=120) as resp:
  incoming=0
  while True:
   line=resp.readline(MAX_SSE_LINE+1);incoming+=len(line)
   if len(line)>MAX_SSE_LINE or incoming>MAX_SSE_BYTES or time.perf_counter()-t>180:raise ValueError('local SSE response exceeds bounds')
   if not line:break
   if not line.startswith(b'data:'): continue
   raw=line[5:].strip()
   if raw==b'[DONE]':break
   v=json.loads(raw)
   if v.get('error'):raise RuntimeError('server generation error')
   if first is None and (v.get('tokens') or v.get('content')):first=time.perf_counter()-t
   chunk=v.get('tokens',[])
   if not isinstance(chunk,list) or len(tokens)+len(chunk)>n or any(type(x) is not int or not 0<=x<=1000000 for x in chunk):raise ValueError('invalid token stream')
   tokens.extend(chunk)
   if v.get('stop'):final=v;break
 wall=time.perf_counter()-t
 if not tokens or final is None or first is None:raise RuntimeError('incomplete streamed generation')
 if final.get('stop_type') not in STOP_TYPES:raise ValueError('unexpected stop type')
 timings={k:v for k,v in final.get('timings',{}).items() if k in TIMING_KEYS}
 return {'wall_s':wall,'ttft_s':first,'tokens':tokens,'timings':timings,'stop_type':final['stop_type']}
def rows_by(rows,split,category,mode):
 return [r for r in rows if (r['split'],r['category'],r['mode'])==(split,category,mode)]
def parity(base,other):
 def groups(rows):
  d={};keys=set()
  for r in rows:
   key=(r['id'],r['rep'],r['position'])
   if key in keys:return {},set()
   keys.add(key);d.setdefault(r['id'],set()).add((tuple(r['tokens']),r.get('stop_type')))
  return d,keys
 a,ka=groups(base);b,kb=groups(other)
 return bool(a) and ka==kb and a.keys()==b.keys() and all(len(a[k]|b[k])==1 for k in a)
def med(xs):return statistics.median(xs)
def block_cost(rows):
 d={}
 for r in rows:d[r['rep']]=d.get(r['rep'],0)+r['wall_s']
 return med(list(d.values()))
def freeze(rows,cats):
 selected={}
 for cat in cats:
  a=rows_by(rows,'dev',cat,'plain');base=block_cost(a); choices={}
  for mode in MODES:
   b=rows_by(rows,'dev',cat,mode)
   choices[mode]={'parity':parity(a,b),'median_block_wall_s':block_cost(b)}
  eligible=[m for m,x in choices.items() if x['parity'] and x['median_block_wall_s']<=.97*base]
  selected[cat]={'mode':min(eligible,key=lambda m:choices[m]['median_block_wall_s']) if eligible else 'plain','dev':choices}
 return selected
def describe(rows):
 def pct(x):return sorted(x)[math.ceil(.95*len(x))-1]
 cold=[r for r in rows if r['position']==0];warm=[r for r in rows if r['position']>0]
 return {'requests':len(rows),'median_first_request_s':med([r['wall_s'] for r in cold]),'median_cold_ready_plus_first_s':med([r['wall_s']+r['model_ready_s'] for r in cold]),'median_warm_s':med([r['wall_s'] for r in warm]),'p95_warm_s':pct([r['wall_s'] for r in warm]),'median_ttft_s':med([r['ttft_s'] for r in rows]),'peak_working_set_kib':max((r['rss_peak_kib'] for r in rows if r['rss_peak_kib'] is not None),default=None),'block_median_wall_s':block_cost(rows)}
def report(rows,cats,policy):
 result={}
 for cat in cats:
  plain=rows_by(rows,'holdout',cat,'plain')
  result[cat]={}
  for mode in MODES:
   batch=rows_by(rows,'holdout',cat,mode); x=describe(batch);x['exact_token_parity']=parity(plain,batch);x['equivalent_block_speedup']=block_cost(plain)/block_cost(batch) if x['exact_token_parity'] else None;result[cat][mode]=x
  result[cat]['selected']=policy[cat]['mode']
 base=sum(result[c]['plain']['block_median_wall_s'] for c in cats)
 routed=sum(result[c][policy[c]['mode']]['block_median_wall_s'] for c in cats)
 exact=all(result[c][policy[c]['mode']]['exact_token_parity'] for c in cats)
 return {'categories':result,'selected_policy_is_counterfactual_matched_full_block':True,'exact_parity_all_selected':exact,'sum_category_block_medians_plain_s':base,'sum_category_block_medians_selected_s':routed,'equivalent_speedup':base/routed if exact else None}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--server',type=pathlib.Path,required=True);p.add_argument('--model',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--archive-sha256',required=True);p.add_argument('--runs',type=int,default=3);p.add_argument('--threads',type=int,default=4);p.add_argument('--tokens',type=int,default=64);a=p.parse_args()
 a.server=a.server.resolve();a.model=a.model.resolve();a.out=a.out.resolve()
 if not valid_args(a.runs,a.threads,a.tokens) or a.out.exists():raise SystemExit('invalid arguments or output already exists')
 if a.archive_sha256!=RUNTIME_HASH.get(platform.system()):raise SystemExit('unexpected pinned archive checksum')
 if sha(a.model)!=MODEL_HASH:raise SystemExit('unexpected model checksum')
 version=subprocess.check_output([str(a.server),'--version'],stderr=subprocess.STDOUT,text=True,env=clean_env(),cwd=a.server.parent)
 if '7b923e6' not in version or '13368' not in version:raise SystemExit('unexpected runtime version')
 a.out.mkdir();corpus=read_corpus(); cats=list(corpus['dev']);rows=[];rng=random.Random(631824)
 assert list(corpus['holdout'])==cats
 ids=[p['id'] for s in corpus.values() for cat in s.values() for p in cat]
 texts=[p['prompt'] for s in corpus.values() for cat in s.values() for p in cat]
 assert len(ids)==len(set(ids))==len(set(texts))
 cpu=platform.processor()
 if pathlib.Path('/proc/cpuinfo').exists():
  cpu=next((x.split(':',1)[1].strip() for x in pathlib.Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name')),cpu)
 labels={'os':platform.system(),'os_release':platform.release(),'cpu_arch':platform.machine(),'cpu_model':cpu}
 if not all(safe_label(v) for v in labels.values()):raise ValueError('unsafe machine metadata')
 meta={**labels,'runtime_build':13368,'runtime_commit':RUNTIME_COMMIT,'runtime_archive_sha256':a.archive_sha256,'model_sha256':MODEL_HASH,'server_sha256':sha(a.server),'cpu_count':os.cpu_count(),'threads':a.threads,'tokens':a.tokens,'runs':a.runs,'modes':MODES,'corpus_sha256':sha(ROOT/'corpus.json'),'harness_sha256':sha(__file__),'ordered_unique_within_block':True,'mode_order_seed':631824,'not_cold_disk_cache':True};save(a.out/'meta.json',meta)
 trial_bytes=0
 for split in ('dev','holdout'):
  tasks=[(rep,c) for rep in range(a.runs) for c in cats];rng.shuffle(tasks)
  for rep,c in tasks:
   order=list(MODES);rng.shuffle(order)
   for mode in order:
    with server(a,mode) as (req,ready,pid):
     for i,prompt in enumerate(corpus[split][c]):
      r=complete(req,prompt['prompt'],a.tokens);r.update(split=split,category=c,mode=mode,rep=rep,id=prompt['id'],position=i,model_ready_s=ready if i==0 else None,rss_peak_kib=working_set(pid))
      check_row(r,a.tokens);rows.append(r)
      line=(json.dumps(r,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')
      trial_bytes+=len(line)
      if len(line)>MAX_ROW_BYTES or trial_bytes>MAX_TRIAL_BYTES:raise ValueError('trial result exceeds size limit')
      with open(a.out/'trials.jsonl','ab') as f:f.write(line)
      print(len(rows),split,c,rep,mode,i,round(r['wall_s'],3),len(r['tokens']),flush=True)
   # next category/repeat starts with fresh server states
  validate_rows(rows,corpus,split,a.runs,a.tokens)
  if split=='dev':
   policy=freeze(rows,cats);save(a.out/'frozen_policy.json',policy)
   print('POLICY FROZEN',json.dumps(policy),flush=True)
 assert len(rows)==len(ids)*a.runs*len(MODES)
 save(a.out/'summary.json',report(rows,cats,policy));print('DONE',flush=True)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit(f'benchmark failed ({type(e).__name__}); no URLs, credentials or paths emitted') from None
