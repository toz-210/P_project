"""One-off offline tables. Run in the reviewed repository with PYTHONPATH=."""
import csv, json, math, re, sys, hashlib
from collections import Counter,defaultdict
from pathlib import Path
from datetime import datetime
from eval import stats, submission, cost
from eval.run_data import read_run
from eval.log_reader import read_log
from eval.imports import call_metadata,seed_ids
from eval.metrics import timeout_meta
root, results, out=map(Path,sys.argv[1:4])
out.mkdir()
read=lambda f:json.loads(f.read_text())
b6=read(results/'statistics.json')
audit={a['run_id']:a for a in read(results/'audit.json')['runs']}
exit_log=Path(sys.argv[4]).read_text().splitlines() if len(sys.argv)>4 else []
def table(name, rows):
 if not rows:return
 with (out/(name+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)))
  w.writeheader()
  for r in rows:w.writerow({k:'N/A' if v is None else v for k,v in r.items()})
def exit_evidence(meta):
 if 'exit_code' in meta:return meta['exit_code'],'run_meta'
 for line in exit_log:
  s=line.split()
  if len(s)<8 or s[0]!=meta['run_id'].replace('-','_'):continue
  if 'KST' in s and abs((datetime.strptime(' '.join(s[2:]).replace('KST','+0900'),'%a %b %d %H:%M:%S %z %Y')-datetime.fromisoformat(meta['end_ts'])).total_seconds())<=2:
   return int(s[1].split('=')[1]),'main.log, end within 2 s'
 return None,'missing'
def meta_check(p,r):
 log=read_log(p/'agent/llm_calls.jsonl')
 assert log.state=='ok'
 c=Counter()
 for i,call,info in call_metadata(p,log):
  c['meta_count']+=1
  if info.get('model')!=call['model']:c['model_mismatch']+=1
  usage=info.get('usage') or {}
  if timeout_meta(info) and not usage:
   c['empty_timeout']+=1
   assert sum(call[k] for k in ('input_tokens','cache_write_tokens','cache_read_tokens','output_tokens'))==0
   continue
  w=usage['cache_creation_input_tokens'];rd=usage['cache_read_input_tokens']
  u=usage['input_tokens'];o=usage['output_tokens']
  if (call['input_tokens'],call['cache_write_tokens'],call['cache_read_tokens'],call['output_tokens'])!=(u+w+rd,w,rd,o):c['usage_mismatch']+=1
  ttl=usage.get('cache_creation',{})
  c['write_1h']+=ttl.get('ephemeral_1h_input_tokens',0)
  c['write_5m']+=ttl.get('ephemeral_5m_input_tokens',0)
  c['unknown_ttl']+=w-sum(ttl.values())
  c['usd_e7']+=u*20+w*25+rd+o*100
 for k in ['write_1h','write_5m','unknown_ttl','meta_count','model_mismatch','usage_mismatch','empty_timeout']:c[k]+=0
 c['meta_usd']=c.pop('usd_e7')/1e7
 assert math.isclose(c['meta_usd'],r['values']['C1_usd'])
 assert c['meta_count']==r['values']['C3_calls']
 return dict(c)
rows=[]; details=[]; tst=[]; goals=[]; groups=defaultdict(list); quality=[]; p1rows=[]
cs={c['id']:c['conditions']['target'] for c in b6['cohorts']}
runs=b6['runs'][:]
for p in sorted((root/'calc').glob('*/01')):
 r=stats.load_run(p)
 if r['errors']:raise ValueError((p,r['errors']))
 r['cohort']='case'
 audit[r['meta']['run_id']]=submission.audit(r)
 runs.append(r)
jq_final = any(c['conditions']['target']=='jq' and all(
 sum(g['metrics'][key]['n'] for g in c['groups'] if g['fuzzer']==f)==5
 for f in stats.FUZZERS for key in ('C1_usd','P1_branches')) for c in b6['cohorts'])
for r in runs:
 if r['errors'] or r['synthetic'] or r['cost_errors']: raise ValueError(('check before reporting',r['path'],r['errors'],r['cost_errors']))
 m=r['meta'];k=m['run_id'];a=audit[k]; v=r['values']; p=Path(r['path'])
 d=read_run(p); f=d['stats']; q=a.get('queue_check',{})
 arm=m['fuzzer']; t=m['target']; e,src=exit_evidence(m); assert e in (None,0)
 if k in ('jq-smart-m5_04','jq-smart-m5_05') and e is None:
  # The delivery has a group attestation, not a per-run exit log.
  attestation=Path(sys.argv[5]).read_text()
  dates={'jq-smart-m5_04':'2026-12-15T14:33:15+09:00','jq-smart-m5_05':'2026-12-15T18:33:16+09:00'}
  assert 'jq_smart/  — jq smart m5_01..05' in attestation and '모두 exit=0' in attestation
  assert m['start_ts']==dates[k] and m['commit'].startswith('750b861')
  src='No individual log; delivery README and STATUS 954cf7b report group exit 0'
 label={'jq':'공식' if jq_final else '잠정','mujs':'공식','calc':'사례'}[t]
 base=dict(target=t,status=label,group=arm,run_id=k,cohort=r['cohort'])
 assert d['state']=='completed'
 cov=d['p1']; assert (cov['covered'] if cov else None)==v['P1_branches']
 if cov:
  manifest=read(p.with_name(p.name+'-coverage')/'measurement.json')
  assert len(manifest['seeds'])==a['final_inventory']
  assert manifest['target_args']=={'calc':[],'mujs':['@@'],'jq':['.','@@']}[t]
  p1rows.append(dict(**base,covered=cov['covered'],denominator=cov['total'],percent=100*cov['covered']/cov['total'],status_B4=manifest['status'],source_revision=manifest.get('source_revision'),processed=len(manifest['seeds']),timeouts=sum(s['timeout'] for s in manifest['seeds']),rejected=sum(not s['accepted'] for s in manifest['seeds']),final_only=manifest['final_only'],binary_sha256=manifest['binary_sha256'],signature=hashlib.sha256(json.dumps(r['coverage_signature'],sort_keys=True).encode()).hexdigest()))
 if arm!='afl':
  mc=meta_check(p,r)
  assert d['metrics']['cost_usd']==v['C1_usd'] and d['live']['cost_usd']==v['C1_usd'] and not d['live']['mismatch']
  assert d['live']['tokens']==d['metrics']['tokens'] and not d['live']['partial']
  quality.append(dict(**base,**mc,**{i:len(q[i]) if isinstance(q[i],list) else q[i] for i in q}))
 row=dict(**base,n=1,commit=m['commit'],duration_s=r['duration'],exit_code=e,exit_evidence=src,model=m.get('model'),methods=','.join(k for k,vv in m['methods'].items() if vv) or 'none',
  **v,C2_input_inclusive=v['C2_uncached']+v['C2_cache_write']+v['C2_cache_read'],P1_percent=(100*cov['covered']/cov['total'] if cov else None),P2_s=None,P4_unsolved_fraction=a.get('P4_unsolved_fraction'),P5_first_solve_histogram=json.dumps(a['P5_first_logged_solve']) if 'P5_first_logged_solve' in a else None,
  P6_AFL_unique_crashes=int(f['unique_crashes']),unique_hangs=int(f['unique_hangs']),paths_total=int(f['paths_total']),execs_per_sec_last=float(f['execs_per_sec']),execs_per_sec_run=int(f['execs_done'])/r['duration'],bitmap_pct=d['bitmap_percent'],
  timeout_calls=d['metrics']['confirmed_timeouts'] if arm!='afl' else None,
  C1_timeout_scenario_USD=r.get('timeout_sensitivity',{}).get('hypothetical_usd',v['C1_usd']),
  queued_agent_ids=q.get('queued_ids'),import_calls=q.get('import_calls'),cov_calls=q.get('cov_calls'),cov_inputs=q.get('cov_inputs'),usd_per_cov_input=v['C1_usd']/q['cov_inputs'] if q.get('cov_inputs') else None,
  dropped_recorded=a['dropped']['recorded'],drop_log=a['dropped']['state'])
 groups[(t,arm,label)].append(row);rows.append(row)
for (t,arm,label),items in groups.items():
 for metric in list(rows[0])[12:]:
  if metric in ('drop_log','P5_first_solve_histogram'):continue
  vals=[r[metric] for r in items if isinstance(r[metric],(int,float))]
  details.append(dict(target=t,status=label,group=arm,metric=metric,**stats.describe(vals,extended=True)))
for c in b6['comparisons']:
 if not c['goals']:continue
 for metric in ('C1_usd','P1_branches','total_tokens'):
  a=c['metrics'][metric]
  tst.append(dict(target=cs[c['cohort']],cohort=c['cohort'],first=c['first'],second=c['second'],metric=metric,**a))
  if metric in c['goals']:
   goals.append(dict(target=cs[c['cohort']],cohort=c['cohort'],metric=metric,**c['goals'][metric]))
efficiency=[]
for c in b6['cohorts']:
 for g in c['groups']:
  if 'afl_comparison' in g:
   efficiency.append(dict(target=c['conditions']['target'],group=g['fuzzer'],cohort=c['id'],duration_s=c['conditions']['actual_duration_sec'],status=next(r['status'] for r in rows if r['cohort']==c['id']),**g['afl_comparison']))
table('E2_branches_per_USD',efficiency)
table('runs_internal',rows)
table('run_summary',details)
table('B6_tests',tst);table('goals',goals)
table('queue_meta_audit',quality);table('P1_check',p1rows)
for name,ks in {'costs':'C1_usd C1_timeout_scenario_USD timeout_calls total_tokens C3_calls','coverage':'P1_branches P1_percent P2_s bitmap_pct','crashes':'P6_AFL_unique_crashes unique_hangs paths_total execs_per_sec_last execs_per_sec_run','imports':'C3_calls queued_agent_ids agent_imports import_calls cov_calls cov_inputs usd_per_cov_input'}.items():
 table(name,[{k:r[k] for k in ['target','status','group','run_id','n']+ks.split()} for r in rows])
for tag,items in groups.items():
 print(tag,len(items),[(k,round(sum(r[k] or 0 for r in items)/len(items),7)) for k in ('C1_usd','C1_timeout_scenario_USD','C3_calls','paths_total','P6_AFL_unique_crashes','unique_hangs','execs_per_sec_run')])
print(Counter(r['exit_evidence'] for r in rows))
print({k:sum(x[k] for x in quality) for k in quality[-1] if isinstance(quality[-1][k],(float,int))})
