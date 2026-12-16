import os, re, json, glob, sys
from collections import defaultdict
P = (2.00, 2.50, 0.10, 10.00)
def load(d):
    st = {l.split(":")[0].strip(): l.split(":", 1)[1].strip() for l in open(d + "/master/fuzzer_stats")}
    s = int(st["start_time"])
    q = d + "/master/queue"; ent = {}
    for f in os.listdir(q):
        m = re.match(r"id:(\d+),(.*)", f)
        if not m: continue
        i = int(m.group(1)); rest = m.group(2); t = os.stat(os.path.join(q, f)).st_mtime - s
        if rest.startswith("sync:agent"):
            a = int(re.search(r"src:(\d+)", rest).group(1)); ent[i] = dict(k="agent", p=[], t=t, cov="+cov" in rest, aid=a)
        elif rest.startswith("orig:"): ent[i] = dict(k="orig", p=[], t=t, cov=False)
        else:
            m2 = re.search(r"src:([\d+]+)", rest)
            ent[i] = dict(k="afl", p=[int(x) for x in m2.group(1).split("+")] if m2 else [], t=t, cov="+cov" in rest)
    calls = []
    for mf in sorted(glob.glob(d + "/agent/llm_io/call_*_meta.json")):
        j = json.load(open(mf)); u = j.get("usage") or {}
        ids = j.get("agent_seed_ids") or ([j["agent_seed_id"]] if j.get("agent_seed_id") is not None else [])
        inp = u.get("input_tokens", 0); cw = u.get("cache_creation_input_tokens", 0); cr = u.get("cache_read_input_tokens", 0); out = u.get("output_tokens", 0)
        cost = (P[0]*inp + P[1]*cw + P[2]*cr + P[3]*out)/1e6
        calls.append(dict(id=j["call_id"], t0=j["start_time"]-s, t1=j["end_time"]-s, tgt=j["solving_target"].split("+")[-1], ids=ids, cost=cost,
                          out=out, think=(u.get("output_tokens_details") or {}).get("thinking_tokens", 0), fin=j.get("finish_reason"), lines=j.get("sliced_code_lines")))
    return s, st, ent, calls
def root(ent, i):
    while ent[i]["k"] == "afl" and ent[i]["p"] and ent[i]["p"][0] in ent: i = ent[i]["p"][0]
    return i
def report(name, d):
    s, st, ent, calls = load(d)
    a2call = {}
    for c in calls:
        for a in c["ids"]: a2call[a] = c["id"]
    desc = defaultdict(int); late = defaultdict(int)
    for i, e in ent.items():
        r = root(ent, i)
        if ent[r]["k"] == "agent" and r != i: desc[r] += 1
    per = {c["id"]: dict(imp=0, cov=0, desc=0) for c in calls}
    for i, e in ent.items():
        if e["k"] == "agent":
            cid = a2call.get(e["aid"])
            if cid is None: continue
            per[cid]["imp"] += 1; per[cid]["cov"] += e["cov"]; per[cid]["desc"] += desc[i]
    print("=" * 70); print(name, "paths", st["paths_total"], "bitmap", st["bitmap_cvg"], "execs", st["execs_done"], "calls", len(calls), "cost %.3f" % sum(c["cost"] for c in calls))
    print(" per-call avg: cost %.4f out %.0f think %.0f lines %.0f" % (sum(c["cost"] for c in calls)/len(calls), sum(c["out"] for c in calls)/len(calls), sum(c["think"] for c in calls)/len(calls), sum(c["lines"] or 0 for c in calls)/len(calls)))
    hit = [c for c in calls if per[c["id"]]["cov"] > 0]
    print(" calls with >=1 +cov import: %d/%d (%.0f%%); imported entries %d, +cov %d, lineage desc %d" % (len(hit), len(calls), 100*len(hit)/len(calls), sum(v["imp"] for v in per.values()), sum(v["cov"] for v in per.values()), sum(v["desc"] for v in per.values())))
    print(" fin:", {f: sum(1 for c in calls if c["fin"] == f) for f in set(c["fin"] for c in calls)})
    # timeline
    print(" min   newpaths  aflonly agentlin  calls  callcost  execs/s")
    pd = [l.split(", ") for l in open(d + "/master/plot_data") if not l.startswith("#")]
    for w in range(8):
        lo, hi = w*1800, (w+1)*1800
        new = [e for e in ent.values() if lo <= e["t"] < hi and e["k"] != "orig"]
        lin = sum(1 for i, e in ent.items() if lo <= e["t"] < hi and e["k"] != "orig" and ent[root(ent, i)]["k"] == "agent")
        cs = [c for c in calls if lo <= c["t0"] < hi]
        sp = [float(r[10]) for r in pd if lo <= int(r[0]) - s < hi]
        print(" %3d %9d %8d %8d %6d %9.3f %8.0f" % (hi//60, len(new), len(new)-lin, lin, len(cs), sum(c["cost"] for c in cs), sum(sp)/max(len(sp),1)))
    print(" top calls by lineage:")
    for c in sorted(calls, key=lambda c: -per[c["id"]]["desc"])[:6]:
        v = per[c["id"]]
        print("  call %3d t=%5.1fmin %-18s imp %2d cov %2d desc %4d" % (c["id"], c["t0"]/60, c["tgt"], v["imp"], v["cov"], v["desc"]))
    return calls, per, ent, s
# Base dir holding <group>/01 run folders (master/queue, master/fuzzer_stats,
# master/plot_data, agent/llm_io). Override with ANALYZE_BASE; data lives outside
# the repo (shared via fuzzer_data), so this is just the default on the dev Mac.
BASE = os.environ.get("ANALYZE_BASE", os.path.expanduser("~/Desktop/fuzzer_data/calc_analysis"))
res = {}
for n in sys.argv[1:]:
    res[n] = report(n, os.path.join(BASE, n, "01"))
tg = {n: defaultdict(list) for n in res}
for n, (calls, per, ent, s) in res.items():
    for c in calls: tg[n][c["tgt"]].append((round(c["t0"]/60), per[c["id"]]["cov"], per[c["id"]]["desc"]))
A, B = list(res)
both = set(tg[A]) & set(tg[B])
print("=" * 70); print("targets: %s %d, %s %d, both %d" % (A, len(tg[A]), B, len(tg[B]), len(both)))
for t in sorted(both): print("  %-18s %s=%s  %s=%s" % (t, A, tg[A][t], B, tg[B][t]))
