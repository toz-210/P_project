"""Independent checks of archived counts, metadata and queue SHA-256 only."""
from pathlib import Path
from collections import defaultdict
import csv,hashlib,json,sys
root,ref,out=map(Path,sys.argv[1:4])
summary={r['run']:r for r in csv.DictReader(ref.read_text().splitlines(),delimiter=' ')}
all=[]; signatures=defaultdict(set)
include={r['run_id'] for r in csv.DictReader((out.parent/'runs_internal.csv').open(encoding='utf-8-sig'))}
for file in sorted(root.glob('*/*/*-coverage/measurement.json')):
 if '-'.join(file.relative_to(root).parts[:3]).removesuffix('-coverage') not in include:continue
 cov=file.parent; run=cov.with_name(cov.name.removesuffix('-coverage'))
 key=run.relative_to(root).as_posix()
 rec=json.loads(file.read_text()); source=json.loads((run/'run_meta.json').read_text())
 last,=list(csv.DictReader((cov/'coverage.csv').open()))
 g=json.loads((cov/'gcovr-summary.json').read_text())
 stats=dict((s.split(':',1)[0].strip(),s.split(':',1)[1].strip()) for s in (run/'master/fuzzer_stats').read_text().splitlines() if ':' in s)
 assert rec['status']=='complete' and not rec['errors'] and rec['final_only']
 assert rec['run_id']==source['run_id'] and rec['start_ts']==source['start_ts']
 assert last['is_final']==last['reliable']=='true'
 u=rec['seeds']; total=int(last['branch_total']); covered=int(last['branch_covered'])
 assert total==rec['baseline_branch_total']==g['branch_total'] and covered==g['branch_covered']
 assert abs(100*covered/total-float(last['branch_percent']))<1e-8 and abs(100*covered/total-g['branch_percent'])<.11
 t=source['target'];signatures[t].add(json.dumps([rec[k] for k in ('source_revision','binary_sha256','gcno_sha256','tool_versions','target_args','timeout_sec','gcovr_timeout_sec','baseline_branch_total')],sort_keys=True))
 q={p.name:p for p in (run/'master/queue').glob('id:*')}
 assert len(u)==int(last['seeds_processed'])==int(last['seeds_with_data'])==len(q)
 assert set(q)=={s['name'] for s in u}
 mismatch=sum(hashlib.sha256(q[s['name']].read_bytes()).hexdigest()!=s['sha256'] for s in u)
 timeout=sum(s['timeout'] for s in u); reject=sum(not s['accepted'] for s in u)
 row=summary.get(key)
 if row:assert (row['status'],int(row['branch_covered']),int(row['branch_total']),float(row['branch_percent']),int(row['seeds']),int(row['timeouts']),int(row['rejected']))==('complete',covered,total,float(last['branch_percent']),len(u),timeout,reject)
 data=dict(target=t,group=source['fuzzer'],run=key,n=1,summary='match' if row else 'not in reference',seeds=len(u),paths_total=stats['paths_total'],mismatched_sha256=mismatch,timeout=timeout,rejected=reject,exit_nonzero=sum(s['returncode']!=0 for s in u),covered=covered,denominator=total,pct=last['branch_percent'],duration_s=last['elapsed_sec'],revision=rec['source_revision'],args=' '.join(rec['target_args']) or 'stdin',version=rec['tool_versions']['gcovr'].splitlines()[0])
 all.append(data)
 if mismatch or len(u)!=int(stats['paths_total']):print('REVIEW',key,mismatch,len(u),stats['paths_total'])
assert len(all)==len(include) and max(len(v) for v in signatures.values())==1 and not any(r['mismatched_sha256'] or r['timeout'] or r['rejected'] or int(r['paths_total'])!=r['seeds'] for r in all)
assert set(summary)<={r['run'] for r in all}
print('runs',len(all),'signatures',{k:len(v) for k,v in signatures.items()})
print({k:sum(r[k] for r in all) for k in ('seeds','mismatched_sha256','timeout','rejected','exit_nonzero')})
with out.open('x',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,list(all[0]));w.writeheader();w.writerows(all)
