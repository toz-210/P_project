"""
Measure where the time of one input_probe.run_input goes: the AutoTrace build
writing its trace, and `autobug get-branch` reading it. The agent's seed
tracker (task.Cond_Tracker) runs the same two commands for every new queue
entry, and methods 1 and 3 run them for every candidate input, so this is the
cost behind "about 14 s per seed" (project_docs/incidents.md).

No LLM is called and nothing is written outside a temporary folder.

    python3 hyllfuzz/agent/tools/probe_timing.py --target jq \
        --seeds ~/results/jq/hyllfuzz/pre01/master/queue [--limit 10] [--repeat 1]

For each seed it prints the time of each step, the trace size and, for
comparison, the same run with TRACE_DUMP=/dev/null (the trace is formatted and
written but not stored) and, with --plain-binary, the build before AutoTrace.
Usage and how to read the output: project_docs/probe_tools.md.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import input_probe  # noqa: E402
import target_paths  # noqa: E402


def time_run(binary: str, args, seed: str, env_extra: dict) -> float:
    """
    Seconds of one run of `binary` on `seed`, with the argument forms of
    utils.dump_execution_trace, in a temporary working folder.
    """
    with tempfile.TemporaryDirectory(prefix="timing_") as work:
        env = {**os.environ, **env_extra}
        kwargs = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                      cwd=work, timeout=globals.PROBE_EXEC_TIMEOUT_SEC * 6)
        started = time.monotonic()
        try:
            if args is None:
                with open(seed, "rb") as f:
                    subprocess.run([binary], stdin=f, **kwargs)
            elif not args.endswith("@@"):
                with open(seed, "rb") as f:
                    subprocess.run([binary] + args.split(), stdin=f, **kwargs)
            else:
                subprocess.run([binary] + args[:-2].split() + [seed], **kwargs)
        except subprocess.TimeoutExpired:
            pass
        return time.monotonic() - started


def measure(paths: dict, seed: str, plain_binary=None) -> dict:
    with open(seed, "rb") as f:
        data = f.read()
    t: dict = {}
    started = time.monotonic()
    result = input_probe.run_input(paths["ANALYZER"], paths["TARGET_SRC_DIR"],
                                   paths["TARGET_AUTOTRACE_BIN"], paths["ARGS"], data,
                                   timings=t)
    t["total_sec"] = time.monotonic() - started
    t["ok"] = result is not None
    t["devnull_exec_sec"] = time_run(paths["TARGET_AUTOTRACE_BIN"], paths["ARGS"], seed,
                                     {"TRACE_DUMP": os.devnull})
    if plain_binary:
        t["plain_exec_sec"] = time_run(plain_binary, paths["ARGS"], seed, {})
    t["seed"] = os.path.basename(seed)
    t["seed_bytes"] = len(data)
    return t


def summary(rows: list, key: str) -> str:
    values = [r[key] for r in rows if key in r]
    if not values:
        return "-"
    return (f"mean {statistics.mean(values):.2f}  median {statistics.median(values):.2f}  "
            f"max {max(values):.2f}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Time the two steps of input_probe.run_input.")
    p.add_argument("--target", default="jq", help="scripts/targets/<target>.env (default jq)")
    p.add_argument("--seeds", help="a seed file or a folder (e.g. <out>/master/queue); "
                                   "default: the target's seed folder")
    p.add_argument("--limit", type=int, default=10,
                   help="seeds to take from a folder, spread over it (default 10, 0 = all)")
    p.add_argument("--repeat", type=int, default=1, help="runs per seed (default 1)")
    p.add_argument("--plain-binary", help="the -O0 build before AutoTrace, to time without "
                                          "instrumentation (optional)")
    p.add_argument("--subject", help="override TARGET_AUTOTRACE_BIN")
    p.add_argument("--source-dir", help="override TARGET_SRC_DIR")
    p.add_argument("--analyzer", help="override the autobug path")
    p.add_argument("--args", help='override TARGET_ARGS ("" = input on stdin)')
    p.add_argument("--json", help="also write every measurement to this file")
    a = p.parse_args(argv)

    paths = target_paths.load(a.target)
    if a.subject:
        paths["TARGET_AUTOTRACE_BIN"] = a.subject
    if a.source_dir:
        paths["TARGET_SRC_DIR"] = a.source_dir
    if a.analyzer:
        paths["ANALYZER"] = a.analyzer
    paths["ARGS"] = target_paths.args_or_none(a.args if a.args is not None
                                              else paths["TARGET_ARGS"])
    for key in ("TARGET_AUTOTRACE_BIN", "TARGET_SRC_DIR", "ANALYZER"):
        if not os.path.exists(paths[key]):
            print(f"missing {key}: {paths[key]}", file=sys.stderr)
            return 2
    seeds = target_paths.pick_seeds(os.path.expanduser(a.seeds or paths["TARGET_SEEDS"]),
                                    a.limit)
    if not seeds:
        print("no seeds", file=sys.stderr)
        return 2

    print(f"subject {paths['TARGET_AUTOTRACE_BIN']}  args {paths['ARGS']!r}")
    print(f"{len(seeds)} seed(s) x {a.repeat} run(s)\n")
    header = (f"{'seed':<28} {'bytes':>7} {'exec':>7} {'get-br':>7} {'total':>7} "
              f"{'devnull':>7} {'plain':>7} {'trace MB':>9} {'lines':>10} {'conds':>6}")
    print(header)
    rows = []
    for seed in seeds:
        for _ in range(a.repeat):
            t = measure(paths, seed, a.plain_binary)
            rows.append(t)
            print(f"{t['seed'][:28]:<28} {t['seed_bytes']:>7} {t.get('exec_sec', 0):>7.2f} "
                  f"{t.get('get_branch_sec', 0):>7.2f} {t['total_sec']:>7.2f} "
                  f"{t['devnull_exec_sec']:>7.2f} "
                  f"{t['plain_exec_sec'] if 'plain_exec_sec' in t else float('nan'):>7.2f} "
                  f"{t.get('trace_bytes', 0) / 1e6:>9.1f} {t.get('trace_lines', 0):>10} "
                  f"{t.get('branch_lines', 0):>6}" + ("" if t["ok"] else "  FAILED"), flush=True)
    print()
    for key, label in (("exec_sec", "AutoTrace run (trace to file)"),
                       ("get_branch_sec", "autobug get-branch"),
                       ("total_sec", "run_input total"),
                       ("devnull_exec_sec", "AutoTrace run (TRACE_DUMP=/dev/null)"),
                       ("plain_exec_sec", "plain build (no AutoTrace)")):
        print(f"{label:<40} {summary(rows, key)}")
    failed = sum(1 for r in rows if not r["ok"])
    if failed:
        print(f"\n{failed} run(s) gave no branch dump (see the agent's 'Probe' errors)")
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"paths": paths, "rows": rows}, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
