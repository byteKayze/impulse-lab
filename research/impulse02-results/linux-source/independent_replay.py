#!/usr/bin/env python3
"""Read-only independent replay of the pinned IMPULSE raw evidence (no imports/execution from archive)."""
import argparse,collections,hashlib,itertools,json,math,random,statistics as st
from pathlib import Path
CATS=['copy','edit','json','explain']
MODES=['plain','simple','mod-default','mod-dense']
SPLITS=['dev','holdout']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pct(v,q=.95):return sorted(v)[math.ceil(len(v)*q)-1]
def choose_metrics(rows):
    cold=[r for r in rows if r['position']==0];warm=[r for r in rows if r['position']!=0]
    def pair(values): return {'median':st.median(values),'p95':pct(values),'n':len(values)}
    return {'request_n':len(rows),'ready_s':pair([r['model_ready_s'] for r in cold]),
            'first_wall_s':pair([r['wall_s'] for r in cold]),'cold_ready_plus_first_s':pair([r['wall_s']+r['model_ready_s'] for r in cold]),
            'warm_wall_s':pair([r['wall_s'] for r in warm]),'ttft_s':pair([r['ttft_s'] for r in rows]),
            'cold_ttft_s':pair([r['ttft_s'] for r in cold]),'warm_ttft_s':pair([r['ttft_s'] for r in warm]),
            'rss_peak_request_kib':{'median':st.median(r['rss_peak_kib'] for r in rows),'max':max(r['rss_peak_kib'] for r in rows)},
            'rss_peak_end_of_block_kib':{'median':st.median(r['rss_peak_kib'] for r in rows if r['position']==2),'max':max(r['rss_peak_kib'] for r in rows if r['position']==2)},
            'stop_counts':dict(collections.Counter(r['stop_type'] for r in rows))}
def equal(a,b):
    if isinstance(a,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):return math.isclose(a,b,abs_tol=1e-10,rel_tol=1e-10)
    return a==b
def bootstrap(cost,winners,m0):
    # Exact empirical resampling of paired repetitions within each category. Repeats = 3.
    # This is NOT a confidence interval on unseen prompts or a population; descriptive sensitivity.
    choices=[]
    for cat in CATS:
        combo=collections.Counter()
        for picks in itertools.product(range(3),repeat=3):
            a=st.median(cost['holdout'][cat][m0][i] for i in picks)
            b=st.median(cost['holdout'][cat][winners[cat]][i] for i in picks)
            combo[(a,b)]+=1
        choices.append(list(combo.items()))
    points=[]
    for c in itertools.product(*choices):
        base=sum(x[0][0] for x in c);selected=sum(x[0][1] for x in c)
        points.append((100*(1-selected/base),math.prod(x[1] for x in c)))
    points.sort();n=sum(w for _,w in points)
    def quantile(q):
        target=math.ceil(n*q);running=0
        for v,w in points:
            running+=w
            if running>=target:return v
    return {'weighted_resamples':n,'minimum_pct':points[0][0],'empirical_2p5_pct':quantile(.025),'median_pct':quantile(.5),'empirical_97p5_pct':quantile(.975),'maximum_pct':points[-1][0],'nonpositive_fraction':sum(w for x,w in points if x<=0)/n,'scope':'descriptive paired repetition-level empirical bootstrap of known blocks; not new prompts or statistical guarantee'}
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('--smoke',action='store_true');a=a.parse_args()
    root=a.root;d=root/('smoke-results' if a.smoke else 'linux-results')
    rows=[json.loads(l) for l in (d/'trials.jsonl').read_text(encoding='utf-8').splitlines()]
    meta=json.loads((d/'meta.json').read_text(encoding='utf-8'));corpus=json.loads((root/'corpus.json').read_text(encoding='utf-8'))
    policy=json.loads((d/'frozen_policy.json').read_text(encoding='utf-8'));summary=json.loads((d/'summary.json').read_text(encoding='utf-8'))
    assert list(corpus)==SPLITS and all(list(corpus[s])==CATS for s in SPLITS) and list(meta['modes'])==MODES
    prompts=[p for s in SPLITS for cat in CATS for p in corpus[s][cat]]
    assert len(prompts)==len(set(p['id'] for p in prompts))==len(set(p['prompt'] for p in prompts))==24
    assert all(len(corpus[s][cat])==3 for s in SPLITS for cat in CATS)
    assert meta['corpus_sha256']==sha(root/'corpus.json') and meta['harness_sha256']==sha(root/'warmbench.py')
    assert meta['model_sha256']=='74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'
    assert meta['server_sha256']=='83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006'
    assert meta['version'].startswith('version: 1.2.0-dev (build 13368, commit 7b923e60a)')
    assert meta['runs']==(1 if a.smoke else 3) and meta['tokens']==(16 if a.smoke else 64) and meta['threads']==4
    expected_modes={'plain':['--spec-type','none'],'simple':['--spec-type','ngram-simple','--spec-ngram-simple-size-n','6','--spec-ngram-simple-size-m','16'],'mod-default':['--spec-type','ngram-mod'],'mod-dense':['--spec-type','ngram-mod','--spec-ngram-mod-n-match','24','--spec-ngram-mod-n-min','4','--spec-ngram-mod-n-max','24']}
    assert meta['modes']==expected_modes and meta['mode_order_seed']==631824
    n=meta['runs'];rng=random.Random(meta['mode_order_seed']);expected=[]
    for split in SPLITS:
        tasks=list(itertools.product(range(n),CATS));rng.shuffle(tasks)
        for rep,cat in tasks:
            order=MODES.copy();rng.shuffle(order)
            for m in order:
                for pos,prompt in enumerate(corpus[split][cat]):
                    expected.append((split,cat,rep,m,prompt['id'],pos))
    actual=[tuple(r[u] for u in ['split','category','rep','mode','id','position']) for r in rows]
    assert actual==expected and len(actual)==len(set(actual))==24*4*n
    # Match the text progress transcript to each exact raw row, including frozen policy event.
    logfile=root/('smoke-run.log' if a.smoke else 'linux-run.log')
    lines=logfile.read_text(encoding='utf-8').splitlines()
    if a.smoke:
        assert lines.pop(0)=='SHA256 runtime archive: 20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83 server: 83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006'
    midpoint=len(rows)//2
    for i,r in enumerate(rows):
        if i==midpoint:
            assert lines[i].startswith('POLICY FROZEN ') and json.loads(lines[i][14:])==policy
        line=lines[i+(i>=midpoint)]
        assert line==f"{i+1} {r['split']} {r['category']} {r['rep']} {r['mode']} {r['position']} {round(r['wall_s'],3)} {len(r['tokens'])}"
    assert lines[-1]=='DONE' and len(lines)==len(rows)+2
    blocks={}
    maxlen=meta['tokens']
    for i in range(0,len(rows),3):
        block=rows[i:i+3]
        assert [x['position'] for x in block]==[0,1,2]
        assert [x['model_ready_s'] is not None for x in block]==[True,False,False]
        assert block[0]['model_ready_s']>0
        assert all(isinstance(x['rss_peak_kib'],int) and x['rss_peak_kib']>0 for x in block)
        assert sorted(x['rss_peak_kib'] for x in block)==[x['rss_peak_kib'] for x in block]
        assert all(math.isfinite(x['wall_s']) and math.isfinite(x['ttft_s']) and 0<x['ttft_s']<=x['wall_s'] for x in block)
        for x in block:
            assert all(type(t) is int and t>=0 for t in x['tokens']) and 1<=len(x['tokens'])<=maxlen
            assert x['timings']['cache_n']==0 and x['timings']['predicted_n']==len(x['tokens'])
            assert x['stop_type'] in ('eos','limit') and (x['stop_type']!='limit' or len(x['tokens'])==maxlen)
            assert all(math.isfinite(float(y)) and y>=0 for y in x['timings'].values())
        key=actual[i][:4];assert key not in blocks
        blocks[key]=block
    costs={s:{cat:{m:[sum(x['wall_s'] for x in blocks[s,cat,rep,m]) for rep in range(n)] for m in MODES} for cat in CATS} for s in SPLITS}
    def select_rows(s,c,m):return [r for rep in range(n) for r in blocks[s,c,rep,m]]
    def per_id(s,c,m):
        base=select_rows(s,c,'plain');other=select_rows(s,c,m)
        out={}
        for p in corpus[s][c]:
            x=[r for r in base if r['id']==p['id']];y=[r for r in other if r['id']==p['id']]
            assert len(x)==len(y)==n
            tok={tuple(r['tokens']) for r in x+y}
            stop={r['stop_type'] for r in x+y}
            text={r['output'] for r in x+y} if all('output' in r for r in x+y) else None
            compared={'tokens_equal':len(tok)==1,'stop_equal':len(stop)==1,'token_and_stop_equal':len(tok)==len(stop)==1,
                      'output_text_equal':len(text)==1 if text is not None else None,
                      'baseline_stop':x[0]['stop_type'],'baseline_length':len(x[0]['tokens']),
                      'pairwise_repetitions_tokens_equal':sum(xx['tokens']==yy['tokens'] for xx,yy in zip(x,y))}
            out[p['id']]=compared
        return out
    parity={s:{c:{m:per_id(s,c,m) for m in MODES} for c in CATS} for s in SPLITS}
    winners={}
    for cat in CATS:
        choices={m:{'parity':all(x['tokens_equal'] for x in parity['dev'][cat][m].values()),'median_block_wall_s':st.median(costs['dev'][cat][m])} for m in MODES}
        elig=[m for m,x in choices.items() if x['parity'] and x['median_block_wall_s']<=.97*choices['plain']['median_block_wall_s']]
        win=min(elig,key=lambda m:choices[m]['median_block_wall_s']) if elig else 'plain';winners[cat]=win
        assert equal(policy[cat],{'mode':win,'dev':choices})
        assert summary['categories'][cat]['selected']==win
        for m in MODES:
            catrows=select_rows('holdout',cat,m); metrics=choose_metrics(catrows)
            same=all(x['tokens_equal'] for x in parity['holdout'][cat][m].values())
            cost=st.median(costs['holdout'][cat][m]);base=st.median(costs['holdout'][cat]['plain'])
            expect={'requests':len(catrows),'median_first_request_s':metrics['first_wall_s']['median'],'median_cold_ready_plus_first_s':metrics['cold_ready_plus_first_s']['median'],'median_warm_s':metrics['warm_wall_s']['median'],'p95_warm_s':metrics['warm_wall_s']['p95'],'median_ttft_s':metrics['ttft_s']['median'],'peak_working_set_kib':metrics['rss_peak_request_kib']['max'],'block_median_wall_s':cost,'exact_token_parity':same,'equivalent_block_speedup':base/cost if same else None}
            assert equal(summary['categories'][cat][m],expect)
    modes=MODES+['selected'];totals={};counts={};metrics={};blocks_by_mode={}
    for m in modes:
        catmode={cat:winners[cat] if m=='selected' else m for cat in CATS}
        totals[m]=sum(st.median(costs['holdout'][cat][mode]) for cat,mode in catmode.items())
        data=[r for cat,mode in catmode.items() for r in select_rows('holdout',cat,mode)]
        matches=[v for cat,mode in catmode.items() for v in parity['holdout'][cat][mode].values()]
        counts[m]={'unique_prompt_n':len(matches),'stream_parity':sum(x['token_and_stop_equal'] for x in matches),
                   'full_eos_stream_parity':sum(x['token_and_stop_equal'] and x['baseline_stop']=='eos' for x in matches),
                   'capped_prefix_parity':sum(x['token_and_stop_equal'] and x['baseline_stop']=='limit' for x in matches),
                   'pairwise_repetition_parity':sum(x['pairwise_repetitions_tokens_equal'] for x in matches),
                   'output_text_parity':sum(x['output_text_equal'] for x in matches) if all(x['output_text_equal'] is not None for x in matches) else None}
        metrics[m]=choose_metrics(data)
        blocks_by_mode[m]=[{'category':cat,'rep':rep,'wall_s':costs['holdout'][cat][mode][rep]} for cat,mode in catmode.items() for rep in range(n)]
    assert equal(summary['sum_category_block_medians_plain_s'],totals['plain']) and equal(summary['sum_category_block_medians_selected_s'],totals['selected'])
    assert summary['exact_parity_all_selected']==(counts['selected']['stream_parity']==12)
    assert equal(summary['equivalent_speedup'],totals['plain']/totals['selected'] if summary['exact_parity_all_selected'] else None)
    matched={}
    for base in MODES:
        bd={(x['category'],x['rep']):x['wall_s'] for x in blocks_by_mode[base]}
        sd={(x['category'],x['rep']):x['wall_s'] for x in blocks_by_mode['selected']}
        differences=[100*(1-sd[k]/bd[k]) for k in bd]
        matched[base]={'selected_faster_n':sum(x>0 for x in differences),'equal_n':sum(x==0 for x in differences),'slower_n':sum(x<0 for x in differences),'median_pair_pct':st.median(differences),'min_pct':min(differences),'max_pct':max(differences)}
    out={'raw_sha256':sha(d/'trials.jsonl'),'rows':len(rows),'blocks':len(blocks),'unique_prompts':len(prompts),'full_grid_seed_and_progress_log_verified':True,
         'all_cache_token_counts_zero':True,'winners':winners,'category_mode_block_costs_s':costs,'parity_per_id':parity,
         'holdout_sum_category_medians_s':totals,'holdout_parity':counts,'holdout_metrics':metrics,'matched_block_comparison_selected':matched,
         'selected_reduction_vs_plain_pct':100*(1-totals['selected']/totals['plain']),
         'selected_reduction_vs_mod_default_pct':100*(1-totals['selected']/totals['mod-default']),
         'all_mode_wall_reduction_pct_vs_plain':{m:100*(1-totals[m]/totals['plain']) for m in modes},
         'bootstrap':{m:bootstrap(costs,winners,m) for m in ['plain','mod-default']} if not a.smoke else None,
         'limits':'Replay of archive, not independent execution; token parity at EOS/cap does not measure answer accuracy; small corpus; selected modes are matched-block counterfactual, not live routing.'}
    a.out.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in out.items() if k not in ('category_mode_block_costs_s','parity_per_id','holdout_metrics')},indent=2))
if __name__=='__main__':main()
