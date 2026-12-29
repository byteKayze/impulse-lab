#!/usr/bin/env python3
"""Independent, non-inference replay of fixed and two frozen policies."""
import collections,itertools,json,math,pathlib,random,statistics as st,sys
MODES=['plain','simple','mod-default','mod-dense']
TRANSFER={'copy':'simple','edit':'simple','json':'mod-dense','explain':'mod-default'}
root=pathlib.Path(sys.argv[1]); corpus=json.loads(pathlib.Path(sys.argv[2]).read_text())
rows=[json.loads(line) for line in (root/'trials.jsonl').read_text().splitlines()]
cats=list(corpus['dev']);assert set(cats)==set(TRANSFER) and cats==list(corpus['holdout'])
assert len(rows)==288
rng=random.Random(631824);expected=[]
for split in ('dev','holdout'):
 tasks=[(rep,c) for rep in range(3) for c in cats];rng.shuffle(tasks)
 for rep,c in tasks:
  order=MODES[:];rng.shuffle(order)
  for mode in order:
   for pos,p in enumerate(corpus[split][c]):expected.append((split,c,rep,mode,pos,p['id']))
assert expected==[(r['split'],r['category'],r['rep'],r['mode'],r['position'],r['id']) for r in rows]
groups=collections.defaultdict(list)
for r in rows:
 assert r['wall_s']>0 and 0<r['ttft_s']<=r['wall_s'] and len(r['tokens'])<=64 and r['stop_type'] in ('eos','limit','word') and r['timings']['cache_n']==0
 groups[r['split'],r['category'],r['mode']].append(r)
def sig(rs):
 out=collections.defaultdict(set)
 for r in rs:out[r['id']].add((tuple(r['tokens']),r['stop_type']))
 return out
def parity(a,b):
 x,y=sig(a),sig(b);return sum(x[k]==y[k] and len(x[k])==1 for k in x) if set(x)==set(y) else 0
def costs(rs):
 d=collections.defaultdict(float)
 for r in rs:d[r['rep']]+=r['wall_s']
 assert set(d)=={0,1,2}
 return [d[x] for x in range(3)]
def block(rs):return st.median(costs(rs))
dev={}
for c in cats:
 baseline=groups['dev',c,'plain'];valid=[m for m in MODES if parity(baseline,groups['dev',c,m])==3 and block(groups['dev',c,m])<=.97*block(baseline)]
 dev[c]=min(valid,key=lambda m:block(groups['dev',c,m])) if valid else 'plain'
saved=json.loads((root/'frozen_policy.json').read_text())
assert dev=={c:v['mode'] for c,v in saved.items()}
fixed={m:{c:m for c in cats} for m in MODES}
policies={**fixed,'transfer-linux':TRANSFER,'selected-dev':dev}
def metrics(mapping):
 groupsel={c:groups['holdout',c,mapping[c]] for c in cats};rs=[r for c in cats for r in groupsel[c]]
 cold=[r for r in rs if r['position']==0];warm=[r for r in rs if r['position']>0]
 p95=lambda v:sorted(v)[math.ceil(.95*len(v))-1]
 stop=collections.Counter()
 for c in cats:
  for k,v in sig(groupsel[c]).items():
   stop['stable_'+next(iter(v))[1] if len(v)==1 else 'unstable']+=1
 return dict(policy=mapping.copy(),parity=sum(parity(groups['holdout',c,'plain'],groupsel[c]) for c in cats),distinct_stop_counts=dict(stop),
  sum_median_block_s=sum(block(groupsel[c]) for c in cats),
  first_median_s=st.median(r['wall_s'] for r in cold),cold_ready_plus_first_median_s=st.median(r['wall_s']+r['model_ready_s'] for r in cold),
  warm_median_s=st.median(r['wall_s'] for r in warm),warm_p95_s=p95([r['wall_s'] for r in warm]),
  ttft_median_s=st.median(r['ttft_s'] for r in rs),peak_working_set_kib=max((r['rss_peak_kib'] for r in rs if r['rss_peak_kib'] is not None),default=None))
out={k:metrics(p) for k,p in policies.items()}
eligible=[m for m in MODES if out[m]['parity']==12]
best=min(eligible,key=lambda m:out[m]['sum_median_block_s'])
def empirical(policy,baseline):
 pa=policies[policy];pb=policies[baseline];combos=[];wins=equals=losses=0
 for c in cats:
  a=costs(groups['holdout',c,pa[c]]);b=costs(groups['holdout',c,pb[c]])
  for x,y in zip(a,b):
   if x<y:wins+=1
   elif x==y:equals+=1
   else:losses+=1
  combos.append([(st.median(a[i] for i in idx),st.median(b[i] for i in idx)) for idx in itertools.product(range(3),repeat=3)])
 vals=[]
 for p in itertools.product(*combos):
  a=sum(x[0] for x in p);b=sum(x[1] for x in p);vals.append(100*(1-a/b))
 vals.sort();n=len(vals)
 return dict(paired_blocks=[wins,equals,losses],empirical_2p5=vals[math.floor(.025*(n-1))],empirical_97p5=vals[math.floor(.975*(n-1))],nonpositive_fraction=sum(v<=0 for v in vals)/n,weighted_combinations=n,not_population_ci=True)
for k in out:
 for base in ('plain',best):
  if k==base:continue
  out[k]['reduction_vs_'+base+'_percent']=100*(1-out[k]['sum_median_block_s']/out[base]['sum_median_block_s']) if out[k]['parity']==12 and out[base]['parity']==12 else None
for k in ('transfer-linux','selected-dev'):
 out[k]['empirical_vs_plain']=empirical(k,'plain');out[k]['empirical_vs_best_fixed']=empirical(k,best)
print(json.dumps({'best_parity_fixed':best,'policies':out},indent=2))
