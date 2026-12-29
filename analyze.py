#!/usr/bin/env python3
"""Summarize actual paired trials. A speed claim is invalid when exact greedy token parity fails."""
import argparse,collections,json,math,pathlib,statistics,sys

def med(values):return statistics.median(values)
def pct(values,p):return sorted(values)[max(0,math.ceil(p*len(values))-1)]
def roundn(x):return None if x is None else round(x,4)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=pathlib.Path);a=p.parse_args();d=a.folder
 rows=[json.loads(x) for x in (d/'trials.jsonl').read_text().splitlines()];policy=json.loads((d/'policy.json').read_text());meta=json.loads((d/'meta.json').read_text()); mode=policy['fixed_mode'];hold=[x for x in rows if x['split']=='holdout']; ids=sorted({x['id'] for x in hold});
 if len(ids)!=8 or len(hold)!=8*2*meta['runs']:raise SystemExit('refuse incomplete held-out experiment')
 by=collections.defaultdict(list)
 for r in hold:by[r['id'],r['mode']].append(r)
 examples=[];sets={k:[] for k in ('plain','fixed','routed')}
 for id in ids:
  a1=by[id,'plain'];b1=by[id,mode];assert len(a1)==len(b1)==meta['runs'];assert {x['rep'] for x in a1}=={x['rep'] for x in b1}==set(range(meta['runs']))
  parity=len({tuple(x['tokens']) for x in a1+b1})==1;stable_plain=len({tuple(x['tokens']) for x in a1})==1;stable_fixed=len({tuple(x['tokens']) for x in b1})==1; routed=b1 if a1[0]['score']>=policy['threshold'] else a1
  med_a=med([x['wall_s'] for x in a1]); med_b=med([x['wall_s'] for x in b1]); med_r=med([x['wall_s'] for x in routed]);routed_parity=parity if routed is b1 else stable_plain
  examples.append({'id':id,'category':a1[0]['category'],'score':a1[0]['score'],'route':mode if routed is b1 else 'plain','same_token_ids':parity,'stable_plain':stable_plain,'stable_fixed':stable_fixed,'routing_token_parity':routed_parity,'wall_plain_s':roundn(med_a),'wall_fixed_s':roundn(med_b),'wall_routed_s':roundn(med_r),'fixed_speedup':roundn(med_a/med_b) if parity else None,'routed_speedup':roundn(med_a/med_r) if routed_parity else None,'median_acceptance':roundn(med([x['draft_acceptance'] for x in b1 if x['draft_acceptance'] is not None])) if any(x['draft_acceptance'] is not None for x in b1) else None,'tokens_plain':len(a1[0]['tokens']),'tokens_fixed':len(b1[0]['tokens'])})
  for k,v in zip(sets,(a1,b1,routed)):sets[k].extend(v)
 def agg(s):
  groups=collections.defaultdict(list)
  for r in s:groups[r['id']].append(r['wall_s'])
  gg={'sum_prompt_medians_wall_s':roundn(sum(med(x) for x in groups.values())),'median_wall_s':roundn(med([r['wall_s'] for r in s])),'p95_wall_s_nearest_rank':roundn(pct([r['wall_s'] for r in s],.95)),'median_ttft_s':roundn(med([r['ttft_s'] for r in s])),'p95_ttft_s_nearest_rank':roundn(pct([r['ttft_s'] for r in s],.95)),'median_end_to_end_tokens_s':roundn(med([len(r['tokens'])/r['wall_s'] for r in s])),'median_peak_rss_mib':roundn(med([r['rss_peak_kib']/1024 for r in s if r['rss_peak_kib'] is not None])) if any(r['rss_peak_kib'] is not None for r in s) else None,'median_model_ready_s':roundn(med([r['model_ready_s'] for r in s])),'median_cold_ready_plus_request_s':roundn(med([r['model_ready_s']+r['wall_s'] for r in s])),'p95_cold_ready_plus_request_s_nearest_rank':roundn(pct([r['model_ready_s']+r['wall_s'] for r in s],.95)),'sum_prompt_medians_cold_s':roundn(sum(med([r['model_ready_s']+r['wall_s'] for r in s if r['id']==id]) for id in groups))}
  return gg
 m={k:agg(v) for k,v in sets.items()};base=m['plain']['sum_prompt_medians_wall_s'];routed_parity=all(x['routing_token_parity'] for x in examples);fixed_parity=all(x['same_token_ids'] for x in examples)
 dev_rows=[x for x in rows if x['split']=='dev']; dev_ids=sorted({x['id'] for x in dev_rows}); dev_parity={mode:{id:len({tuple(x['tokens']) for x in dev_rows if x['id']==id and x['mode'] in ('plain',mode)})==1 for id in dev_ids} for mode in ('n4m8','n6m16')}
 summary={'dev_exact_parity_by_prompt':dev_parity,'method':'actual baseline and ngram paired runs; routed result selects measured mode per frozen dev-only policy, not a third independent benchmark','holdout_prompts':len(ids),'holdout_repeats':meta['runs'],'holdout_executions':len(hold),'all_executions':len(rows),'fixed_exact_parity_prompts':sum(x['same_token_ids'] for x in examples),'routed_exact_parity_prompts':sum(x['routing_token_parity'] for x in examples),'fixed_equivalent_speedup':roundn(base/m['fixed']['sum_prompt_medians_wall_s']) if fixed_parity else None,'routed_equivalent_speedup':roundn(base/m['routed']['sum_prompt_medians_wall_s']) if routed_parity else None,'routed_equivalent_cold_speedup':roundn(m['plain']['sum_prompt_medians_cold_s']/m['routed']['sum_prompt_medians_cold_s']) if routed_parity else None,'fixed_equivalent_cold_speedup':roundn(m['plain']['sum_prompt_medians_cold_s']/m['fixed']['sum_prompt_medians_cold_s']) if fixed_parity else None,'metrics':m,'examples':examples,'policy':policy,'meta':meta}
 (d/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
