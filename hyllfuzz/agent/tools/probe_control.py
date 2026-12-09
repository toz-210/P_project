"""
Control test for method 3 and the fast branch check, on one seed
(project_docs/incidents.md 5: no `dependent` verdict was ever seen in a run).

1. Runs the seed and PROBE_MUTANTS byte mutants through `autobug get-branch`
   (the precise path) and judges every condition the seed reaches, so the
   verdicts can be read per source file: conditions in the input parser should
   come out `dependent`, conditions in start-up code `independent`.
2. For a sample of conditions, runs the same mutants through input_probe.Prober
   (the fast check) and counts how often it gives the same branches.

No LLM is called and nothing is written outside temporary folders.

    python3 hyllfuzz/agent/tools/probe_control.py --subject <x.autotrace> \
        --source-dir <src> --analyzer <autobug> --args ". @@" --seed <file> \
        [--sample 8] [--rng 1]
"""
import argparse
import collections
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import input_probe  # noqa: E402

NAMES = {True: "independent", False: "dependent", None: "undecided"}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Method 3 control test on one seed.")
    p.add_argument("--subject", required=True, help="the AutoTrace build")
    p.add_argument("--source-dir", required=True)
    p.add_argument("--analyzer", required=True, help="path of autobug")
    p.add_argument("--args", default="", help='target arguments ("" = input on stdin)')
    p.add_argument("--seed", required=True, help="a seed file")
    p.add_argument("--sample", type=int, default=8,
                   help="conditions to run through the fast check (default 8, 0 = skip)")
    p.add_argument("--rng", type=int, default=1, help="random seed for the mutants")
    a = p.parse_args(argv)

    subject = os.path.abspath(a.subject)
    source_dir = os.path.abspath(a.source_dir)
    analyzer = os.path.abspath(a.analyzer)
    args = a.args if a.args else None
    with open(a.seed, "rb") as f:
        seed = f.read()
    rng = random.Random(a.rng)
    mutants = [input_probe.mutate(seed, rng) for _ in range(globals.PROBE_MUTANTS)]
    os.chdir(tempfile.mkdtemp(prefix="control_"))  # the target runs in the CWD

    started = time.monotonic()
    base = input_probe.run_input(analyzer, source_dir, subject, args, seed)
    if not base:
        print("the seed gave no branch dump", file=sys.stderr)
        return 1
    precise = [input_probe.run_input(analyzer, source_dir, subject, args, m) or {}
               for m in mutants]
    print(f"seed {os.path.basename(a.seed)} ({len(seed)} bytes), {len(base)} conditions, "
          f"{len(mutants)} mutants, precise path {time.monotonic() - started:.0f} s\n")

    verdicts = {}
    per_file = collections.defaultdict(collections.Counter)
    for key, taken in base.items():
        v = input_probe.judge(key, taken, [m.get(key) for m in precise])
        verdicts[key] = v
        rel = os.path.relpath(key.rpartition(":")[0], os.path.realpath(source_dir))
        per_file[rel][NAMES[v]] += 1
    print(f"{'file':<40} {'dependent':>9} {'independent':>11} {'undecided':>9}")
    for rel in sorted(per_file):
        c = per_file[rel]
        print(f"{rel[:40]:<40} {c['dependent']:>9} {c['independent']:>11} {c['undecided']:>9}")
    total = collections.Counter(NAMES[v] for v in verdicts.values())
    print(f"{'total':<40} {total['dependent']:>9} {total['independent']:>11} "
          f"{total['undecided']:>9}\n")

    if a.sample <= 0:
        return 0
    # half of the sample from dependent conditions, the rest from the others
    dep = sorted(k for k, v in verdicts.items() if v is False)
    other = sorted(k for k, v in verdicts.items() if v is not False)
    rng.shuffle(dep)
    rng.shuffle(other)
    half = min(len(dep), (a.sample + 1) // 2)
    sample = dep[:half] + other[:a.sample - half]
    same = differ = 0
    print(f"fast check against the precise path, {len(sample)} conditions:")
    for key in sample:
        prober = input_probe.Prober(analyzer, source_dir, subject, args, key)
        prober.set_seed(seed, seed_taken=base[key])
        started = time.monotonic()
        wrong = 0
        for m, pm in zip(mutants, precise):
            if prober.taken(m) != pm.get(key):
                wrong += 1
        same += len(mutants) - wrong
        differ += wrong
        rel = os.path.relpath(key, os.path.realpath(source_dir))
        print(f"  {rel:<36} {NAMES[verdicts[key]]:<11} mismatches {wrong}/{len(mutants)}  "
              f"{time.monotonic() - started:.1f} s  ({prober.summary()})")
    print(f"\nfast check agreed on {same} of {same + differ} mutant runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
