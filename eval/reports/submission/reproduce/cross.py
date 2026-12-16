import json,sys,statistics as st,csv,math
from pathlib import Path
from itertools import combinations
from collections import defaultdict
from eval.log_reader import read_log
from eval.cost import analyze
from contextlib import redirect_stdout
from io import StringIO
from eval import validate_log
from datetime import datetime
from hashlib import sha256
root=Path(sys.argv[1]); tables=Path(sys.argv[2])
def rows(k):return list(csv.DictReader((tables/(k+'.csv')).open(encoding='utf-8-sig')))
def save(name,records):
 with (tables/(name+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(records[0]));w.writeheader();w.writerows(records)
all=rows('runs_internal')
pairs=rows('B6_tests')
def extract(t,a,k):return [float(r[k]) for r in all if r['target']==t and r['group']==a]
for p in pairs:
 t,k=p['target'],p['metric']
 a=extract(t,'smart',k); b=extract(t,'hyllfuzz',k)
 def u(a,b):return sum(1 if x>y else .5 if x==y else 0 for x in a for y in b)
 obs=u(a,b); us=[]
 for perm in combinations(range(len(a+b)),len(a)):
  us.append(u([x for i,x in enumerate(a+b) if i in perm],[x for i,x in enumerate(a+b) if i not in perm]))
 ref=len(a)*len(b)
 assert obs==float(p['u_first']) and math.isclose(obs/ref,float(p['a12']))
 assert math.isclose(sum(abs(2*i-ref)>=abs(2*obs-ref) for i in us)/len(us),float(p['p_two_sided']))
 assert len(a)==int(p['n_first']) and len(b)==int(p['n_second'])
print('Enumeration OK',len(pairs))
contrast=[]; inventory=[]; stats=[]
for t in ('mujs','jq','calc'):
 for a in ['afl','hyllfuzz','smart']:
  g=[r for r in all if r['target']==t and r['group']==a]
  s=dict(target=t,status=g[0]['status'],group=a,n=len(g))
  for k in ['C1_usd','C1_timeout_scenario_USD','P1_branches','P1_percent','C3_calls','total_tokens','P6_AFL_unique_crashes','paths_total','unique_hangs','execs_per_sec_run']:
   s['mean_'+k]=st.mean(extract(t,a,k))
  stats.append(s)
 n=len(extract(t,'smart','C1_usd'))
 c=dict(target=t,scope=stats[-1]['status'],smart_n=n,hyllfuzz_n=len(extract(t,'hyllfuzz','C1_usd')))
 for k in ('C1_usd','C1_timeout_scenario_USD','total_tokens','P1_branches'):
  q=st.mean(extract(t,'smart',k))/st.mean(extract(t,'hyllfuzz',k))
  c[k+('_retention_pct' if k=='P1_branches' else '_reduction_pct')]=100*(q if k=='P1_branches' else 1-q)
 c['C1_target_30pct']=('met' if c['C1_usd_reduction_pct']>=30 else 'not met') if t!='calc' else 'N/A'
 c['P1_target_95pct']=('met' if c['P1_branches_retention_pct']>=95 else 'not met') if t!='calc' else 'N/A'
 contrast.append(c)
 for a in ['hyllfuzz','smart']:
  b=st.mean(extract(t,'afl','P1_branches'))
  delta=st.mean(extract(t,a,'P1_branches'))-b
  if t!='calc':print(t,a,'E2 with all completed AFL runs (duration sensitivity)',delta/st.mean(extract(t,a,'C1_usd')))
save('group_means',stats);save('goal_comparison',contrast)
assert len(set(r['run_id'] for r in all))==len(all)
seeds=defaultdict(set)
for r in all:
 t,a=r['target'],r['group']
 p=root/t/a/r['run_id'].split('-')[-1]
 meta=json.loads((p/'run_meta.json').read_text())
 seeds[t].add(tuple(sorted((f.name,sha256(f.read_bytes()).hexdigest()) for f in (p/'master/queue').glob('id:*,orig:*'))))
 assert len(seeds[t])==1 and next(iter(seeds[t]))
 crashes=len(list((p/'master/crashes').glob('id:*')))
 assert crashes==int(r['P6_AFL_unique_crashes'])
 rec=dict(target=t,scope=r['status'],group=a,run_id=r['run_id'],start_ts=meta['start_ts'],end_ts=meta['end_ts'],duration_sec=r['duration_s'],commit=r['commit'],model=r['model'],methods=r['methods'],exit_code=r['exit_code'],evidence=r['exit_evidence'],base=meta['base_fuzzer'],cores=meta['cores'],n=1,seed_content_match=True,log='N/A',rows='N/A',inverted_adjacent_ts='N/A',B2_C1_match='N/A',crash_files=crashes)
 if a!='afl':
  log=p/'agent/llm_calls.jsonl'; calls=read_log(log); b=analyze(log)
  assert calls.state=='ok' and b['valid'] and b['metrics']['cost_usd']==float(r['C1_usd'])
  times=[json.loads(line)['elapsed_sec'] for line in log.read_text().splitlines()]
  rec.update(log=calls.state,rows=len(calls.records),inverted_adjacent_ts=sum(y<x for x,y in zip(times,times[1:])),B2_C1_match=True)
 inventory.append(rec)
save('inventory',inventory)
print('Checked',len(inventory),'rows',sum(i['rows'] for i in inventory if i['rows']!='N/A'),'out of order',sum(i['inverted_adjacent_ts'] for i in inventory if i['rows']!='N/A'))
