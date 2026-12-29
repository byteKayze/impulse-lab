#!/usr/bin/env python3
"""Execute a real local request using a frozen, DEV-fitted prompt gate. No external API or additional model."""
import argparse,json,pathlib,tempfile,time
from bench import ROOT,MODES,prompt_score,run

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--policy',type=pathlib.Path,required=True);p.add_argument('--prompt-file',type=pathlib.Path,required=True);p.add_argument('--server',type=pathlib.Path,default=ROOT/'runtime/llama-b13368/llama-server');p.add_argument('--model',type=pathlib.Path,default=ROOT/'model.gguf');p.add_argument('--threads',type=int,default=4);p.add_argument('--tokens',type=int,default=64);a=p.parse_args();a.server=a.server.resolve(strict=True);a.model=a.model.resolve(strict=True)
 if not 1<=a.threads<=32 or not 1<=a.tokens<=512:raise SystemExit('invalid thread/token count')
 if not a.prompt_file.is_file() or a.prompt_file.stat().st_size>64*1024:raise SystemExit('prompt must be a regular file <=64 KiB')
 prompt=a.prompt_file.read_text(encoding='utf-8');policy=json.loads(a.policy.read_text()); mode=policy['fixed_mode']; threshold=policy['threshold'];
 if mode not in MODES or mode=='plain' or not isinstance(threshold,(float,int)) or not -1<=threshold<=5:raise SystemExit('invalid policy')
 start=time.perf_counter();sc=prompt_score(prompt);selected=mode if sc>=threshold else 'plain';route_s=time.perf_counter()-start
 with tempfile.TemporaryDirectory(prefix='impulse-') as tmp: result=run(prompt,selected,a,pathlib.Path(tmp)/'server.log')
 result.pop('tokens');result['route_score']=sc;result['routing_overhead_s']=route_s;print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
