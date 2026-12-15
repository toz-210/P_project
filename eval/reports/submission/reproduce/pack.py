"""Package a fixed closed-study snapshot. No raw prompts, paths or inputs exported."""
import csv
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

from eval.log_reader import read_log
from eval.metrics import verify_timeouts
from eval.usage_analysis import usage_analysis

root, data, incoming, out = map(Path, sys.argv[1:])
out.mkdir()
def read(name):
    with (data / (name+'.csv')).open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))

def save(name, rows):
    with (out / (name+'.csv')).open('x',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n')

rows=read('runs_internal')
manifest=read('inventory')
p1=read('p1_independent')
assert len({i['run_id'] for i in rows})==len(rows)==len(p1)==33
assert len({i['run_id'] for i in manifest})==33
assert all(i['mismatched_sha256']==i['timeout']==i['rejected']=='0' for i in p1)
checks=read('queue_meta_audit')
assert all(i['model_mismatch']==i['usage_mismatch']=='0' for i in checks)
amounts=[]
fields='run_id target group C1_usd normalized_C1_usd C2_input_inclusive C2_uncached C2_cache_write C2_cache_read C2_output total_tokens C3_calls C4_tokens_per_call C5_usd_per_hour error_calls timeout_calls C1_timeout_scenario_USD'.split()
costs=[]
for r,m in zip(rows,manifest,strict=True):
    t,g,k=r['target'],r['group'],r['run_id']
    assert k==m['run_id']
    rep=k.split('-')[-1]
    rel=Path(t)/g/rep
    folder=root/rel
    meta=json.loads((folder/'run_meta.json').read_text())
    assert meta['duration_sec']==14400 and r['methods']==('m5' if g=='smart' else 'none')
    source='results_1212'
    if t=='calc' or (t=='jq' and g=='smart'):
        source='to_jeongwoo_1215' if rep in ('m5_04','m5_05') else 'to_jeongwoo_p1'
    elif t=='jq' and g=='hyllfuzz':source='jq_hyllfuzz_01-05'
    elif g=='smart':source='mujs_smart_m5_01-05'
    m.update(relative_run=str(rel),archive=source,measurement_archive='to_jeongwoo_1215' if source=='to_jeongwoo_1215' else 'to_jeongwoo_p1',
             original_rep=json.dumps(meta.get('rep')),planned_seconds=meta['duration_sec'],
             evaluation='case' if t=='calc' else 'included',individual_exit='verified' if m['exit_code']=='0' else 'unverified')
    known=[int(r[key]) for key in fields[6:10]]
    assert sum(known)==int(r['total_tokens']) and sum(known[:3])==int(r['C2_input_inclusive'])
    c=dict((k,r[k]) for k in fields)
    for token,unit,key in zip(known,[20,25,1,100],['input','write','read','output']):
        c[key+'_usd']=token*unit/1e7
    assert math.isclose(sum(c[k+'_usd'] for k in ('input','write','read','output')),float(r['C1_usd']))
    costs.append(c)
    if g!='afl':
        log=read_log(folder/'agent/llm_calls.jsonl')
        info=usage_analysis(verify_timeouts(log,folder,meta))
        assert info['state']=='complete' and not info['repeated_records'] and not info['rejected_records']
        a,=info['runs']
        solved,unsolved=[a['roadblock_outcomes'][s]['cost_usd'] for s in ('recorded_solved','no_recorded_solution')]
        assert math.isclose(solved+unsolved,float(r['C1_usd']))
        amounts.append(dict(run_id=k,top10pct_token_share=a['concentration']['top_10_percent']['token_share'],
                            recorded_solved_cost=solved,no_recorded_solution_cost=unsolved,error_call_cost=a['error_calls']['cost_usd']))
save('final_run_manifest',manifest)
save('internal_usage',amounts)
save('final_cost_breakdown',costs)
save('final_run_metrics',[{k:v for k,v in r.items() if k not in ('C6_usd_per_solved','P3_solved','P4_unsolved_fraction','P5_first_solve_histogram','solved_calls','unsolved_calls')} for r in rows])
for k,v in {'final_statistics':'B6_tests','final_summary':'group_means','final_descriptive':'run_summary',
            'final_coverage':'P1_check','final_sensitivity':'goal_comparison','final_m5_offline':'final_m5_offline',
            'internal_queue':'queue_meta_audit','p1_independent':'p1_independent','E2':'E2_branches_per_USD'}.items():
    items=read(v)
    if v=='run_summary':items=[r for r in items if not r['metric'].startswith(('C6','P3','P4','P5','solved','unsolved'))]
    if v=='queue_meta_audit':
        for r in items:
            if int(r['unknown_timing'])==int(r['import_calls'])>0:
                for key in ['within_600_from_saved_mtime','within_600_from_call_end','saved_mtime_only','log_only','boundary_calls','distinct_roads_by_saved_mtime']:
                    r[key]='N/A'
    save(k,items)

obj=[]
for goal in read('goal_comparison')[:2]:
    t=goal['target']
    x={r['group']:r for r in read('group_means') if r['target']==t}
    for g in ['hyllfuzz','smart']:
        for f in ['C1_usd','P1_percent']:
            goal[g+'_'+f]=x[g]['mean_'+f]
    for f,ratio in [('C1_usd','C1_usd_reduction_pct'),('P1_percent','P1_branches_retention_pct')]:
        value=float(goal['smart_'+f])/float(goal['hyllfuzz_'+f])
        assert math.isclose(100*(1-value if f=='C1_usd' else value),float(goal[ratio]))
    assert (float(goal['C1_usd_reduction_pct'])>=30)==(goal['C1_target_30pct']=='met')
    assert (float(goal['P1_branches_retention_pct'])>=95)==(goal['P1_target_95pct']=='met')
    obj.append(goal)
save('final_objectives',obj)
def stored(name):
    results={}
    with (incoming/name).open() as f:
        for row in csv.DictReader(f,delimiter='\t'):
            key=('/'.join(row['dir'].split('/')[-4:-2]), row['input'])
            assert key not in results
            results[key]=bool(row['signal'])
    return results
old,new=stored('crashes.tsv'),stored('crashes_latest.tsv')
assert old.keys()==new.keys()
crashes=[]
for k,count in sorted(Counter(x[0] for x in old).items()):
    def signals(a):return sum(v for (group,_),v in a.items() if group==k)
    if 'demo' not in k:
        assert count==int(next(r['P6_AFL_unique_crashes'] for r in rows if r['run_id']=='calc-'+k.replace('/','-')))
    else:
        assert re.search(r'(?m)^unique_crashes\s*:\s*'+str(count)+r'$',(incoming/'demo/calc/smart/demo_01/master/fuzzer_stats').read_text())
    crashes.append(dict(run=k,scope='demo_excluded' if 'demo' in k else 'case',n=1,P6=count,
                        recorded_replay_signals=signals(old),without_signal=count-signals(old),
                        latest_recorded_signals=signals(new),independent_replay='not performed'))
save('final_calc_crashes',crashes)

def typed(x):
    if x in ('N/A',''):return None
    if x in ('True','False'):return x=='True'
    if re.fullmatch(r'-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?',x):return json.loads(x)
    return x
results={}
for file in sorted(out.glob('*.csv')):
    with file.open(encoding='utf-8-sig') as stream:
        results[file.stem]=[{k:typed(v) for k,v in r.items()} for r in csv.DictReader(stream)]
dump(out/'final_results.json',results)
assert json.loads((out/'final_results.json').read_text())==results
dump(out/'final_validation.json',dict(run_count=len(rows),repeated=30,case=3,
    queue_files_checked=sum(int(r['seeds']) for r in p1),sha256_mismatches=0,all_final_only=True,
    calls=sum(int(r['meta_count']) for r in checks),inconsistent_token_records=0,
    b6_pair_tests=len(read('B6_tests')),individual_exit_missing=[r['run_id'] for r in manifest if r['exit_code']!='0'],
    missing_p1_summary=[r['run'] for r in p1 if r['summary']!='match'],
    time_uncertain_calls=sum(int(r['unknown_timing']) for r in checks),P2=None,E1=None,
    warnings=['No time-series P1','New jq 04/05 archived queue times postdate completion',
              'Case signals are from the supplied classifications only','No multiple testing correction']))
