import subprocess, re, os, collections
CB="/subjects/calc-asan/calc"
paths=[]
for line in open(os.path.expanduser("~/measure/asan.log")):
    m=re.search(r"ASAN_HIT \w+: (\S+)", line)
    if m: paths.append(m.group(1))
def top_cframe(err):
    for ln in err.splitlines():
        ms=re.search(r"#\d+ 0x\w+ in (\w+) /subjects/calc-asan/(\w+\.c):(\d+)", ln)
        if ms: return "%s @ %s:%s"%(ms.group(1),ms.group(2),ms.group(3))
    return "-"
def kind(err):
    m=re.search(r"AddressSanitizer: ([\w-]+)", err)
    if m: return m.group(1)
    if "stack-overflow" in err: return "stack-overflow"
    return "?"
agg=collections.Counter(); ex={}
for p in paths:
    try: r=subprocess.run([CB],stdin=open(p,"rb"),capture_output=True,timeout=8); err=r.stderr.decode("utf-8","replace")
    except: err=""
    sig=(kind(err), top_cframe(err)); agg[sig]+=1; ex.setdefault(sig,p)
print("=== 분류 (오류종류 | 최상위 calc 소스 프레임) ===")
for (k,fr),c in agg.most_common():
    print("  %2d  %-20s %s"%(c,k,fr))
