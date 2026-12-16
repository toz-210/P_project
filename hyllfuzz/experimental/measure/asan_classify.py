import subprocess, re, os, collections
CB="/subjects/calc-asan/calc"
# asan.log에 기록된 ASAN_HIT 경로 수집
paths=[]
for line in open(os.path.expanduser("~/measure/asan.log")):
    m=re.search(r"ASAN_HIT \w+: (\S+)", line)
    if m: paths.append(m.group(1))
print("characterizing %d logged hits"%len(paths))
def classify(f):
    try:
        r=subprocess.run([CB], stdin=open(f,"rb"), capture_output=True, timeout=8)
        err=r.stderr.decode("utf-8","replace")
    except subprocess.TimeoutExpired: return ("TIMEOUT","-")
    except Exception as e: return ("RUNERR",str(e)[:40])
    # 오류 종류
    kind="?"
    m=re.search(r"ERROR: AddressSanitizer: ([\w-]+)", err)
    if m: kind=m.group(1)
    elif "runtime error:" in err: kind="ubsan/other"
    # 첫 앱 스택 프레임 (libasan/interceptor 제외, calc 소스 파일 추정)
    frame="-"
    for ln in err.splitlines():
        ms=re.search(r"#\d+ 0x\w+ in (\S+) .*/(\w+\.c):(\d+)", ln)
        if ms and "asan" not in ln.lower() and "interceptor" not in ln.lower():
            frame="%s @ %s:%s"%(ms.group(1),ms.group(2),ms.group(3)); break
    if frame=="-":
        for ln in err.splitlines():
            ms=re.search(r"#\d+ .* in (\S+)", ln)
            if ms and "asan" not in ln.lower(): frame=ms.group(1); break
    return (kind,frame)
agg=collections.Counter()
samples={}
for p in paths:
    k,fr=classify(p)
    sig=(k,fr); agg[sig]+=1
    samples.setdefault(sig,p)
print("=== 오류 유형 x 스택 위치 집계 ===")
for (k,fr),c in agg.most_common():
    print("  %2d  %-22s %s"%(c,k,fr))
    print("       예: %s"%samples[(k,fr)])
