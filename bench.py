#!/usr/bin/env python3
"""CPU local LLM speculation experiment. No extra model; every measured request uses a fresh server."""
import argparse, collections, hashlib, json, os, pathlib, random, re, secrets, socket, statistics, subprocess, time, urllib.error, urllib.request
ROOT=pathlib.Path(__file__).resolve().parent
MODES={'plain':['--spec-type','none'], 'n4m8':['--spec-type','ngram-simple','--spec-ngram-simple-size-n','4','--spec-ngram-simple-size-m','8'], 'n6m16':['--spec-type','ngram-simple','--spec-ngram-simple-size-n','6','--spec-ngram-simple-size-m','16']}
FEATURE_WORDS=('повтори','дословно','без изменений','замени','исправь','преобразуй','сохрани исходные','не меняй значения')

def prompt_score(text):
    """An instruction-based copy/edit cue plus bounded repeated word-trigrams; never labels or output."""
    t=text.casefold(); words=re.findall(r'\w+',t); grams=list(zip(words,words[1:],words[2:])); rep=1-len(set(grams))/len(grams) if grams else 0
    return round(min(3,sum(w in t for w in FEATURE_WORDS))+min(1.0,rep*4),6)

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def rss(pid):
    try:
        vals=dict((x.split(':',1)[0],x.split(':',1)[1].strip()) for x in pathlib.Path(f'/proc/{pid}/status').read_text().splitlines() if ':' in x)
        return int(vals['VmHWM'].split()[0])
    except (OSError,ValueError,KeyError):return None

def run(prompt, mode, args, log):
    reserve=socket.socket(); reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1];reserve.close()
    key=secrets.token_urlsafe(24)
    command=[str(args.server),'-m',str(args.model),'-ngl','0','-c','1024','-t',str(args.threads),'-tb',str(args.threads),'-np','1','--host','127.0.0.1','--port',str(port),'--api-key',key,'--no-cache-prompt','--cache-ram','0']+MODES[mode]
    # ignore HTTP proxy env; local request only, no network disclosures.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(endpoint, data=None, timeout=1):
        req=urllib.request.Request(f'http://127.0.0.1:{port}'+endpoint,data=data,headers={'Content-Type':'application/json','Authorization':'Bearer '+key}); return opener.open(req,timeout=timeout)
    started=time.perf_counter(); p=None
    with open(log,'w',encoding='utf-8') as f:
        try:
            p=subprocess.Popen(command,stdout=f,stderr=f,env=dict(os.environ))
            deadline=started+30
            while time.perf_counter()<deadline:
                if p.poll() is not None: raise RuntimeError(f'server exit {p.returncode}')
                try:
                    with request('/health',timeout=.4) as resp:
                        if resp.status==200:break
                except (OSError,urllib.error.URLError):pass
                time.sleep(.04)
            else:raise RuntimeError('server health timeout')
            ready=time.perf_counter()-started
            framed='<|im_start|>system\nТы полезный помощник.<|im_end|>\n<|im_start|>user\n'+prompt+'<|im_end|>\n<|im_start|>assistant\n'
            payload={'prompt':framed,'n_predict':args.tokens,'temperature':0,'seed':42,'stream':True,'cache_prompt':False,'return_tokens':True}
            t0=time.perf_counter(); first=None; chunks=[]; tokens=[]; final=None
            with request('/completion',json.dumps(payload,ensure_ascii=False).encode(),timeout=60) as resp:
                for line in resp:
                    if not line.startswith(b'data:'): continue
                    raw=line[5:].strip()
                    if raw==b'[DONE]':break
                    v=json.loads(raw)
                    if v.get('error'):raise RuntimeError(str(v['error']))
                    if first is None and (v.get('tokens') or v.get('content')):first=time.perf_counter()-t0
                    chunks.append(v.get('content','')); tokens.extend(v.get('tokens',[]))
                    if v.get('stop'): final=v;break
            wall=time.perf_counter()-t0
            if final is None or first is None or not tokens:raise RuntimeError('incomplete streamed generation')
            tim=final.get('timings',{})
            return {'mode':mode,'model_ready_s':ready,'ttft_s':first,'wall_s':wall,'rss_peak_kib':rss(p.pid),'tokens':tokens,'output':''.join(chunks),'tokens_predicted':final.get('tokens_predicted'),'timings':tim,'stop_type':final.get('stop_type'),'loadavg':os.getloadavg() if hasattr(os,'getloadavg') else None}
        finally:
            if p is not None:
                p.terminate()
                try:p.wait(5)
                except subprocess.TimeoutExpired:p.kill();p.wait()

def median(a):return statistics.median(a)
def summarize(rows, prompt_ids, mode):
    d={}
    for id in prompt_ids:d[id]=[x for x in rows if x['id']==id and x['mode']==mode]
    return d

def choose(rows, dev):
    """Select fixed n-gram variant on DEV only; pick threshold minimizing sum of medians,
     but never enable any config on dev examples where exact token parity failed."""
    ids=[p['id'] for p in dev]; scores={p['id']:prompt_score(p['prompt']) for p in dev}; plain=summarize(rows,ids,'plain'); variants={}
    for mode in ('n4m8','n6m16'):
        data=summarize(rows,ids,mode)
        variants[mode]={'cost':sum(median([x['wall_s'] for x in data[i]]) for i in ids),'parity':all({tuple(x['tokens']) for x in plain[i]+data[i]}.__len__()==1 for i in ids)}
    eligible=[m for m in variants if variants[m]['parity']]
    best=min(eligible,key=lambda m:variants[m]['cost']) if eligible else min(variants,key=lambda m:variants[m]['cost'])
    d=summarize(rows,ids,best)
    thresholds=sorted(set([-1,*scores.values(),max(scores.values())+1])); policies=[]
    for th in thresholds:
        on=[i for i in ids if scores[i]>=th]
        if any(len({tuple(x['tokens']) for x in plain[i]+d[i]})!=1 for i in on):continue
        cost=sum(median([x['wall_s'] for x in (d[i] if i in on else plain[i])]) for i in ids)
        policies.append({'threshold':th,'cost':cost,'enabled':on})
    base=sum(median([x['wall_s'] for x in plain[i]]) for i in ids)
    winner=min(policies,key=lambda x:(x['cost'],-x['threshold']))
    # Require at least 3% dev reduction versus always plain; if absent abstain.
    if winner['cost']>base*.97:winner=next(x for x in policies if not x['enabled'])
    return {'fixed_mode':best,'threshold':winner['threshold'],'plain_dev_cost_s':base,'dev_variants':variants,'dev_candidates':policies,'picked_dev':winner}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--server',type=pathlib.Path,default=ROOT/'runtime/llama-b13368/llama-server');p.add_argument('--model',type=pathlib.Path,default=ROOT/'model.gguf');p.add_argument('--runs',type=int,default=3);p.add_argument('--threads',type=int,default=4);p.add_argument('--tokens',type=int,default=64);p.add_argument('--out',type=pathlib.Path,default=ROOT/'results');a=p.parse_args();a.server=a.server.resolve();a.model=a.model.resolve();a.out=a.out.resolve()
    if a.out.exists():raise SystemExit('output already exists, use a unique directory')
    if not 1<=a.runs<=20 or not 1<=a.threads<=32 or not 1<=a.tokens<=512:raise SystemExit('invalid arguments')
    a.out.mkdir();(a.out/'logs').mkdir();prompts=json.loads((ROOT/'prompts.json').read_text()); rows=[];rng=random.Random(9217)
    meta={'runtime_version':subprocess.check_output([str(a.server),'--version'],stderr=subprocess.STDOUT,text=True).strip(),'model_sha256':sha(a.model),'server_sha256':sha(a.server),'threads':a.threads,'tokens':a.tokens,'runs':a.runs,'cpus_available':sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,'cpuinfo':next((x for x in pathlib.Path('/proc/cpuinfo').read_text().splitlines() if 'model name' in x),None) if pathlib.Path('/proc/cpuinfo').exists() else None,'cold_server_each_trial':True,'mode_argv':MODES}
    (a.out/'meta.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False)+'\n')
    def split_run(split,modes):
        batch=[x for x in prompts if x['split']==split]
        tasks=[(rep,q) for rep in range(a.runs) for q in batch];rng.shuffle(tasks)
        for rep,q in tasks:
            order=list(modes);rng.shuffle(order)
            for mode in order:
                name=f'{q["id"]}-{rep}-{mode}';rec=run(q['prompt'],mode,a,a.out/'logs'/f'{name}.log');rec.update(id=q['id'],split=split,category=q['category'],rep=rep,score=prompt_score(q['prompt']))
                logs=(a.out/'logs'/f'{name}.log').read_text();m=re.search(r'draft acceptance = ([\d.]+) \(\s*(\d+) accepted /\s*(\d+) generated\)',logs)
                rec['draft_acceptance']=float(m.group(1)) if m else None;rec['draft_accepted']=int(m.group(2)) if m else None;rec['draft_generated']=int(m.group(3)) if m else None
                rows.append(rec)
                with open(a.out/'trials.jsonl','a',encoding='utf-8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
                print(f'{len(rows):3d} {name:26} wall={rec["wall_s"]:.3f}s ttft={rec["ttft_s"]:.3f}s tokens={len(rec["tokens"])} acceptance={rec["draft_acceptance"]}',flush=True)
    split_run('dev',list(MODES));policy=choose(rows,[p for p in prompts if p['split']=='dev']);(a.out/'policy.json').write_text(json.dumps(policy,indent=2)+'\n');print('FIXED MODE',policy,flush=True)
    split_run('holdout',['plain',policy['fixed_mode']]);print('COMPLETE',a.out,flush=True)
if __name__=='__main__':main()
