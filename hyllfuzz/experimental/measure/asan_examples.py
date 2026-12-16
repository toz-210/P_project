import subprocess, re, os
CB="/subjects/calc-asan/calc"
paths=[]
for line in open(os.path.expanduser("~/measure/asan.log")):
    m=re.search(r"ASAN_HIT \w+: (\S+)", line)
    if m: paths.append(m.group(1))
def frame(err):
    for ln in err.splitlines():
        ms=re.search(r"#\d+ 0x\w+ in (\w+) /subjects/calc-asan/(\w+\.c):(\d+)", ln)
        if ms: return "%s:%s"%(ms.group(2),ms.group(3))
    return "-"
seen={}
for p in paths:
    try: err=subprocess.run([CB],stdin=open(p,"rb"),capture_output=True,timeout=8).stderr.decode("utf-8","replace")
    except: err=""
    fr=frame(err)
    if fr not in seen: seen[fr]=p
for fr,p in seen.items(): print("%-18s %s"%(fr,p))
