"""
Did the LLM's inputs flip the branch they were asked for? Measured after a run,
the same way for the baseline (hyllfuzz) and smart.

Every input the agent saved in <out>/agent/queue/ is named
`id:N,<cond_key with '/' as '+'>,<covered branch ids joined by '-'>`: the
roadblock and the branches of it that were covered when the LLM was asked.
This tool runs each saved input again on the AutoTrace build through
input_probe.Prober (the precise path: `autobug get-branch` on the trace
trimmed to the condition's file, as method 2's immediate verdict decides
without the fast check) and sorts it into one of three groups:

  exact       the input takes a branch of its roadblock outside the covered ones
  incidental  it does not, but AFL imported it with new coverage
              (`id:...,sync:agent,src:N,+cov` in <out>/master/queue/)
  failed      neither (it may still have been imported for new hit counts only)

It also prints the number of LLM calls, their tokens (from
<out>/agent/llm_calls.jsonl, `call` lines only, failed calls included) and the
tokens per exact success.

Which queue inputs came from the LLM: method 1 (dictionary stage) saves inputs
under the same names. If the run saved its LLM I/O (SAVE_LLM_IO=1, files
<out>/agent/llm_io/call_*_meta.json with `agent_seed_id` or, for method 5's
many-inputs-per-call, `agent_seed_ids`), only those inputs are counted and the
rest are reported apart. Without it every queue input is
counted, with a warning when the log has `dict` lines.

Nothing in the run folder is written and no LLM is called. The fuzzer's code
is not changed by this tool.

    python3 hyllfuzz/agent/tools/llm_input_outcome.py <out_dir> \
        --subject <x.autotrace> --source-dir <ori source dir> --analyzer <autobug> \
        [--args "@@"] [--jobs 4] [--verbose] [--tsv <file>]
"""
import argparse
import collections
import concurrent.futures
import glob
import json
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import input_probe  # noqa: E402

IMPORT_RE = re.compile(r"sync:agent,src:(\d+)")
GROUPS = ("exact", "incidental", "failed")


def parse_agent_name(name: str):
    """
    `id:000008,+subjects+mujs-ori+jsparse.c:147,1-2` ->
    (8, "/subjects/mujs-ori/jsparse.c:147", frozenset({1, 2})); None if the
    name is not in that format.
    """
    if not name.startswith("id:"):
        return None
    head, sep, rest = name.partition(",")
    cond, sep2, branches = rest.rpartition(",")
    if not sep or not sep2 or not cond:
        return None
    try:
        seed_id = int(head[3:])
        covered = frozenset(int(b) for b in branches.split("-") if b.strip())
    except ValueError:
        return None
    return seed_id, cond.replace("+", "/"), covered


def read_imports(master_queue: str) -> dict:
    """
    {agent seed id: True if AFL imported it with new coverage (+cov), else
    False} for every `sync:agent` entry of the master queue.
    """
    imports = {}
    try:
        names = os.listdir(master_queue)
    except OSError:
        print(f"warning: cannot read {master_queue}; no input counts as imported",
              file=sys.stderr)
        return imports
    for name in names:
        m = IMPORT_RE.search(name)
        if m:
            sid = int(m.group(1))
            imports[sid] = imports.get(sid, False) or name.endswith(",+cov")
    return imports


def read_calls(log_path: str) -> dict:
    """
    Counts and token sums of the `call` lines of llm_calls.jsonl, and the
    number of `dict` lines. Bad lines are skipped with a warning.
    """
    out = collections.Counter()
    try:
        f = open(log_path, errors="replace")
    except OSError:
        print(f"warning: cannot read {log_path}; calls and tokens are 0", file=sys.stderr)
        return out
    with f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                print(f"warning: {log_path}:{n} is not JSON, skipped", file=sys.stderr)
                continue
            decision = rec.get("decision")
            if decision == "dict":
                out["dict_lines"] += 1
            if decision != "call":
                continue
            out["calls"] += 1
            out["calls_" + str(rec.get("result"))] += 1
            out["input_tokens"] += int(rec.get("input_tokens") or 0)
            out["output_tokens"] += int(rec.get("output_tokens") or 0)
    return out


def read_llm_seed_ids(io_dir: str):
    """
    {agent seed id: meta} from the saved LLM I/O, or None if the run did not
    save it.
    """
    metas = glob.glob(os.path.join(io_dir, "call_*_meta.json"))
    if not metas:
        return None
    ids = {}
    for path in metas:
        try:
            with open(path) as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue
        # Method 5 generates several inputs per call, recorded as the list
        # "agent_seed_ids"; a single-input call records "agent_seed_id". Map
        # every generated seed id to its call meta, or only the first input of
        # each method-5 call would be measured (the rest were dropped by the
        # "in llm_ids" filter in measure()).
        seed_ids = meta.get("agent_seed_ids")
        if seed_ids:
            for sid in seed_ids:
                try:
                    ids[int(sid)] = meta
                except (TypeError, ValueError):
                    continue
        elif meta.get("agent_seed_id") is not None:
            ids[int(meta["agent_seed_id"])] = meta
    return ids


def branches_taken(cond_key: str, data: bytes, analyzer: str, source_dir: str,
                   subject: str, args):
    """
    Run `data` and return (branches taken at the condition or None, how):
    how is "ran", or "no_trace" if the program wrote no trace.
    """
    prober = input_probe.Prober(analyzer, source_dir, subject, args, cond_key)
    work = tempfile.mkdtemp(prefix="outcome_")
    try:
        trace = input_probe._trace(prober.subject, args, data, work)
        if trace is None:
            return None, "no_trace"
        # no seed signatures: Prober decides every input on the precise path
        return prober._precise(trace, work), "ran"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def classify(flipped: bool, imported_cov: bool) -> str:
    if flipped:
        return "exact"
    return "incidental" if imported_cov else "failed"


def measure(out_dir: str, subject: str, source_dir: str, analyzer: str, args,
            jobs: int = 4, verbose: bool = False, tsv=None, stream=sys.stdout) -> dict:
    agent_queue = os.path.join(out_dir, "agent", "queue")
    imports = read_imports(os.path.join(out_dir, "master", "queue"))
    calls = read_calls(os.path.join(out_dir, "agent", "llm_calls.jsonl"))
    llm_ids = read_llm_seed_ids(os.path.join(out_dir, "agent", "llm_io"))

    entries, skipped_names = [], 0
    try:
        names = sorted(os.listdir(agent_queue))
    except OSError:
        names = []
        print(f"warning: cannot read {agent_queue}", file=sys.stderr)
    for name in names:
        parsed = parse_agent_name(name)
        if parsed is None:
            if not name.startswith("."):
                skipped_names += 1
            continue
        entries.append((name,) + parsed)

    not_llm = []
    if llm_ids is not None:
        not_llm = [e for e in entries if e[1] not in llm_ids]
        entries = [e for e in entries if e[1] in llm_ids]
    elif calls["dict_lines"]:
        print(f"warning: {calls['dict_lines']} dict lines in the log and no llm_io; "
              f"method 1's inputs cannot be told apart and are counted as LLM inputs",
              file=sys.stderr)

    def judge(entry):
        name, sid, cond, covered = entry
        try:
            with open(os.path.join(agent_queue, name), "rb") as f:
                data = f.read()
        except OSError:
            return entry, None, "unreadable"
        taken, how = branches_taken(cond, data, analyzer, source_dir, subject, args)
        return entry, taken, how

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        results = list(pool.map(judge, entries))

    counts = collections.Counter()
    per_file = collections.defaultdict(collections.Counter)
    verdict_agree = collections.Counter()
    rows = []
    for (name, sid, cond, covered), taken, how in results:
        flipped = bool(taken and set(taken) - covered)
        imported = sid in imports
        cov = imports.get(sid, False)
        group = classify(flipped, cov)
        counts[group] += 1
        per_file[os.path.basename(cond.rpartition(":")[0])][group] += 1
        if how != "ran":
            counts["not_run"] += 1
        elif taken is None:
            counts["unreached"] += 1
        if group == "failed" and imported:
            counts["failed_imported_no_cov"] += 1
        meta = (llm_ids or {}).get(sid) or {}
        if "immediate_flipped" in meta:
            verdict_agree["same" if bool(meta["immediate_flipped"]) == flipped else "differ"] += 1
        taken_s = "-" if taken is None else ",".join(map(str, sorted(taken)))
        row = (sid, cond, ",".join(map(str, sorted(covered))), taken_s, how,
               "+cov" if cov else ("imported" if imported else "-"), group)
        rows.append(row)
        if verbose:
            print("  id:%06d %s covered [%s] taken [%s] %s afl:%s -> %s" % row, file=stream)

    if tsv:
        with open(tsv, "w") as f:
            f.write("agent_seed_id\troadblock\tcovered\ttaken\trun\tafl\tgroup\n")
            for row in rows:
                f.write("\t".join(str(x) for x in row) + "\n")

    total = sum(counts[g] for g in GROUPS)
    tokens = calls["input_tokens"] + calls["output_tokens"]

    def pct(n):
        return f"{100.0 * n / total:.1f}%" if total else "-"

    p = lambda s="": print(s, file=stream)  # noqa: E731
    p(f"run: {out_dir}")
    p(f"LLM calls: {calls['calls']} (solved {calls['calls_solved']}, "
      f"unsolved {calls['calls_unsolved']}, error {calls['calls_error']})")
    p(f"tokens: {tokens} (input {calls['input_tokens']}, output {calls['output_tokens']})")
    src = "llm_io" if llm_ids is not None else "every agent queue input"
    p(f"LLM inputs judged: {total} (from {src})")
    if not_llm:
        p(f"  not counted: {len(not_llm)} agent queue inputs without an LLM call (method 1)")
    if skipped_names:
        p(f"  skipped: {skipped_names} files with names not in the agent format")
    p(f"  exact      {counts['exact']:6d}  {pct(counts['exact'])}   flips the target branch")
    p(f"  incidental {counts['incidental']:6d}  {pct(counts['incidental'])}   "
      f"no flip, imported by AFL with +cov")
    p(f"  failed     {counts['failed']:6d}  {pct(counts['failed'])}   neither")
    p(f"    of the failed: {counts['failed_imported_no_cov']} imported without +cov, "
      f"{counts['unreached']} did not reach the condition line, "
      f"{counts['not_run']} wrote no trace")
    per_exact = f"{tokens / counts['exact']:.0f}" if counts["exact"] else "- (no exact success)"
    p(f"tokens per exact success: {per_exact}")
    if verdict_agree:
        p(f"method 2 immediate verdict vs this re-run: {verdict_agree['same']} same, "
          f"{verdict_agree['differ']} differ")
    if per_file:
        p("per source file (exact / incidental / failed):")
        for fname, c in sorted(per_file.items(), key=lambda kv: -sum(kv[1].values())):
            p(f"  {fname:24s} {c['exact']:4d} {c['incidental']:4d} {c['failed']:4d}")
    return {"calls": calls["calls"], "tokens": tokens, "counts": dict(counts),
            "tokens_per_exact": (tokens / counts["exact"]) if counts["exact"] else None,
            "rows": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out_dir", help="run folder (with agent/ and master/)")
    ap.add_argument("--subject", required=True, help="AutoTrace build (x.autotrace)")
    ap.add_argument("--source-dir", required=True, help="source dir of the -ori build")
    ap.add_argument("--analyzer", required=True, help="autobug binary")
    ap.add_argument("--args", default=None, help='program arguments, @@ for the file ("@@")')
    ap.add_argument("--jobs", type=int, default=4, help="inputs run at once (default 4)")
    ap.add_argument("--verbose", action="store_true", help="one line per input")
    ap.add_argument("--tsv", default=None, help="write one row per input to this file")
    a = ap.parse_args(argv)
    measure(a.out_dir, a.subject, a.source_dir, a.analyzer, a.args,
            jobs=a.jobs, verbose=a.verbose, tsv=a.tsv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
