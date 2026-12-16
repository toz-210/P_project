"""Read only the selected measurement data from the December 15 delivery."""
from pathlib import Path
import sys,tarfile,os,collections
archive, old, out = map(Path,sys.argv[1:])
out.mkdir()
seen=set(); size=0; matched=collections.Counter(); diff=collections.Counter()
with tarfile.open(archive,'r|gz') as tf:
 for m in tf:
  p=Path(m.name)
  assert not p.is_absolute() and not '..' in p.parts and p.parts[0]=='to_jeongwoo_1215' and p not in seen and '\\' not in m.name
  seen.add(p);size+=m.size
  assert (m.isfile() or m.isdir()) and m.size<25_000_000 and size<200_000_000 and len(seen)<180000
  if m.isdir():continue
  a=p.parts[1:]
  if len(a)==1 or a[0]=='logs' or a[0]=='crash':
   if len(a)==1:print(p.name)
   if p.name not in ('README.txt','main.log','crashes.tsv','crashes_latest.tsv','p1_summary.txt','crash_summary.txt'):continue
   dest=out/p.name
  else:
   if a[0]=='jq_smart':a=('jq','smart',*a[1:])
   if a[0] not in ('jq','calc') or len(a)<4:continue
   r=Path(*a)
   if 'demo_01' in a[2] and p.name not in ('run_meta.json','fuzzer_stats','measurement.json','coverage.csv'):continue
   if a[2].endswith('-coverage'):
    if p.name not in ('coverage.csv','gcovr-summary.json','measurement.json'):continue
   elif not (p.name in ('run_meta.json','llm_calls.jsonl','oversize_dropped.jsonl','fuzzer_stats','plot_data','queue_times.tsv') or (len(a)==6 and (a[-2] in ('queue','crashes','hangs') or p.name.endswith('_meta.json')))):continue
   if a[2].split('-')[0] not in ('m5_04','m5_05','demo_01'):
    if (old/r).is_file() and (old/r).read_bytes()==tf.extractfile(m).read(): matched[str(r.parents[len(a)-4])]+=1
    else: diff[(a[1],a[2],a[-2])]+=1
    continue
   dest=out/('demo' if a[2].startswith('demo') else 'add')/r
  dest.parent.mkdir(parents=True,exist_ok=True)
  with dest.open('xb') as f:f.write(tf.extractfile(m).read())
  os.utime(dest,(m.mtime,m.mtime));dest.chmod(0o400)
print(len(seen), size,matched,diff); assert not diff
