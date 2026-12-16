import subprocess, glob, random, os, sys, time
random.seed(0)
LOG=print
def collect(pats, cap=None, excl="README"):
    fs=[]
    for p in pats: fs+= [f for f in glob.glob(p) if os.path.isfile(f) and excl not in f]
    if cap and len(fs)>cap: fs=random.sample(fs, cap)
    return fs
def run_set(name, binary, inputs, stdin=False, tmo=5):
    n=0; aerr=0; hits=[]
    for f in inputs:
        n+=1
        try:
            if stdin:
                r=subprocess.run([binary], stdin=open(f,"rb"), capture_output=True, timeout=tmo)
            else:
                r=subprocess.run([binary,f], capture_output=True, timeout=tmo)
            err=r.stderr.decode("utf-8","replace")
        except subprocess.TimeoutExpired:
            continue
        except Exception:
            continue
        if "AddressSanitizer" in err or "runtime error:" in err:
            aerr+=1; hits.append(f)
            if len(hits)<=20: LOG("  ASAN_HIT %s: %s"%(name, f))
    LOG("SET %s: inputs=%d asan_hits=%d"%(name,n,aerr))
    return aerr, hits

MB="/subjects/mujs/build/sanitize/mujs"
CB="/subjects/calc-asan/calc"
LOG("=== REPLAY START %s ==="%time.strftime("%F %T"))
# MuJS (file arg): agent queue (LLM inputs) + hangs + master queue sample
if os.path.exists(MB):
    ag=collect(["results/mujs/smart/m5_0?/agent/queue/*","results/mujs/hyllfuzz/0?/agent/queue/*"])
    hg=collect(["results/mujs/*/*/master/hangs/*"])
    mq=collect(["results/mujs/*/*/master/queue/*"], cap=1500)
    LOG("MuJS sets: agent=%d hangs=%d queue_sample=%d"%(len(ag),len(hg),len(mq)))
    run_set("mujs_agent", MB, ag)
    run_set("mujs_hangs", MB, hg)
    run_set("mujs_queue_sample", MB, mq)
else: LOG("MuJS ASan binary missing")
# calc (stdin): agent queue + hangs + queue sample (non-crash)
if os.path.exists(CB):
    ag=collect(["results/calc/*/0?/agent/queue/*"])
    hg=collect(["results/calc/*/01/master/hangs/*"])
    cq=collect(["results/calc/*/01/master/queue/*"], cap=1500)
    LOG("calc sets: agent=%d hangs=%d queue_sample=%d"%(len(ag),len(hg),len(cq)))
    run_set("calc_agent", CB, ag, stdin=True)
    run_set("calc_hangs", CB, hg, stdin=True)
    run_set("calc_queue_sample", CB, cq, stdin=True)
else: LOG("calc ASan binary missing")
LOG("=== REPLAY DONE %s ==="%time.strftime("%F %T"))
