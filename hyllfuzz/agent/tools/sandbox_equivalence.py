"""
Does the generator sandbox change what method 5 queues? (security_review.md)

The main runs used commit f1f5e0a, where generator programs ran as a plain
subprocess. The fix runs them inside bubblewrap (GEN_SANDBOX="bwrap"). This
tool takes the programs a run saved (<out>/agent/generators/call_*.py), runs
each one the way the agent did (GEN_INPUTS calls of generate(rng), seeds from
0) in both ways and compares the inputs byte for byte:

  before    GEN_SANDBOX="none": the way the main runs executed it
  before2   the same again, to find programs whose output is not repeatable
            (time, os.urandom, ...), so their differences are not blamed on
            the sandbox
  after     GEN_SANDBOX="bwrap"

With --queue it also checks `before` against the inputs the run really
queued for that call (<out>/agent/queue/, ids from
<out>/agent/llm_io/call_*_meta.json, SAVE_LLM_IO=1), which shows that
`before` reproduces the experiment.

Verdict per program:
  same              after == before (and == queue, if checked)
  not_repeatable    before != before2; the sandbox cannot be judged on it
  differs           after != before although the program is repeatable
  queue_mismatch    before != what the run queued

Exit code 0 if no program `differs`, 1 if one does, 2 if bubblewrap does not
work here (nothing compared). Nothing in the run folders is written and no
LLM is called. Run it on the experiment machine after the runs end:

    python3 hyllfuzz/agent/tools/sandbox_equivalence.py --queue results/mujs/smart/m5_*
    python3 hyllfuzz/agent/tools/sandbox_equivalence.py --tsv out.tsv results/*/smart/m5_*
"""
import argparse
import glob
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import generator  # noqa: E402
import globals  # noqa: E402

HEADER = "# roadblock: "


def program_text(path: str) -> str:
    """The program as the agent ran it (save_program adds one comment line)."""
    with open(path) as f:
        text = f.read()
    if text.startswith(HEADER):
        text = text.split("\n", 1)[1] if "\n" in text else ""
    return text


def find_programs(paths: list) -> list:
    found = []
    for p in paths:
        if os.path.isfile(p):
            found.append(p)
        else:
            found += sorted(glob.glob(os.path.join(p, "**", "generators", "call_*.py"),
                                      recursive=True))
    return found


def queued_inputs(program_path: str):
    """
    The inputs the run queued for this call, in order; None if unknown.
    """
    gen_dir = os.path.dirname(program_path)
    agent_dir = os.path.dirname(gen_dir)
    call = os.path.basename(program_path)[len("call_"):-len(".py")]
    meta_path = os.path.join(agent_dir, "llm_io", f"call_{call}_meta.json")
    try:
        with open(meta_path) as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return None
    ids = meta.get("agent_seed_ids") or (
        [meta["agent_seed_id"]] if meta.get("agent_seed_id") is not None else [])
    if not ids:
        return []
    by_id = {}
    queue = os.path.join(agent_dir, "queue")
    for name in os.listdir(queue) if os.path.isdir(queue) else []:
        if name.startswith("id:"):
            try:
                by_id[int(name[3:].split(",", 1)[0])] = name
            except ValueError:
                pass
    out = []
    for i in ids:
        if i not in by_id:
            return None
        with open(os.path.join(queue, by_id[i]), "rb") as f:
            out.append(f.read())
    return out


def digest(inputs: list) -> str:
    h = hashlib.sha256()
    for data in inputs:
        h.update(len(data).to_bytes(8, "big") + data)
    return h.hexdigest()[:12]


def compare(code: str, queue=None) -> dict:
    before = generator.run_program(code, sandbox="none")
    before2 = generator.run_program(code, sandbox="none")
    after = generator.run_program(code, sandbox="bwrap")
    if queue is not None and before != queue:
        verdict = "queue_mismatch"
    elif before != before2:
        verdict = "not_repeatable"
    elif after != before:
        verdict = "differs"
    else:
        verdict = "same"
    first_diff = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b),
                      None if len(before) == len(after) else min(len(before), len(after)))
    return {"verdict": verdict, "before": len(before), "after": len(after),
            "queued": None if queue is None else len(queue),
            "before_sha": digest(before), "after_sha": digest(after),
            "first_diff": first_diff}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", help="run folders or generator files")
    ap.add_argument("--queue", action="store_true",
                    help="also compare with the inputs the run queued (needs llm_io)")
    ap.add_argument("--tsv", help="write one line per program to this file")
    args = ap.parse_args(argv)

    problem = generator.sandbox_problem("bwrap")
    if problem:
        print(f"cannot compare: {problem}", file=sys.stderr)
        return 2
    programs = find_programs(args.paths)
    if not programs:
        print("warning: no generators/call_*.py found", file=sys.stderr)
        return 0
    print(f"{len(programs)} programs, {globals.GEN_INPUTS} calls of generate each, "
          f"time limit {globals.GEN_TIMEOUT_SEC}s", file=sys.stderr)

    counts, rows = {}, []
    for i, path in enumerate(programs, 1):
        try:
            code = program_text(path)
        except OSError as e:
            print(f"warning: cannot read {path}: {e}", file=sys.stderr)
            continue
        queue = None
        if args.queue:
            queue = queued_inputs(path)
            if queue is None:
                print(f"warning: no queue record for {path}", file=sys.stderr)
        r = compare(code, queue)
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        rows.append((path, r))
        if r["verdict"] != "same":
            print(f"{r['verdict']}: {path} before={r['before']} after={r['after']} "
                  f"queued={r['queued']} first_diff={r['first_diff']}")
        if i % 20 == 0:
            print(f"... {i}/{len(programs)}", file=sys.stderr)

    if args.tsv:
        with open(args.tsv, "w") as f:
            f.write("program\tverdict\tbefore\tafter\tqueued\tbefore_sha\tafter_sha\tfirst_diff\n")
            for path, r in rows:
                f.write("\t".join(str(x) for x in (
                    path, r["verdict"], r["before"], r["after"], r["queued"],
                    r["before_sha"], r["after_sha"], r["first_diff"])) + "\n")
    total = sum(counts.values())
    print("summary: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
          + f" (of {total})")
    return 1 if counts.get("differs") else 0


if __name__ == "__main__":
    sys.exit(main())
