"""
Control test for method 3 and the fast branch check, on one seed
(project_docs/incidents.md 5 and 5-5).

1. Runs the seed and PROBE_MUTANTS byte mutants through `autobug get-branch`
   on the whole trace (the precise path) and judges every condition the seed
   reaches, so the verdicts can be read per source file: conditions in the
   input parser should come out `dependent`, conditions in start-up code
   `independent`.
2. Trimmed trace check (5-5, item 3): for every input and every source file
   with a condition in its result, runs get-branch again on the trace trimmed
   to that file (input_probe.trim_trace) and compares the branches of that
   file's conditions with the whole-trace result, with the time of each call.
   Skip it with --no-trim-check.
3. For a sample of conditions, runs the same mutants through
   input_probe.Prober (fast check, then the trimmed get-branch; TRIM_TRACE=0
   and FAST_BRANCH_CHECK=0 in the environment turn either off) and counts how
   often it gives the same branches as the precise path. Every mismatch is
   printed with how it was decided and the line signatures that differ
   (5-5, item 1), and so is every run where the old rule (signatures a subset
   of the seed's) would have answered wrongly.

4. With --queue (incidents.md 5-7): the "queue" rule of method 3. Runs the
   seed and --queue-seeds other seeds of an AFL queue, reads for every
   condition the seed reaches how many times its line ran and the lines right
   after it (input_probe.condition_profiles, no get-branch), and judges it
   with input_probe.judge_profiles. Prints the verdicts per source file, with
   why each dependent condition differs (another hit count, other lines, or
   a seed that does not reach it), next to the mutant rule's verdicts when
   steps 1-3 ran. --cond prints every seed's profile for chosen conditions.
   --skip-mutants runs only the seed's get-branch (for the list of
   conditions) and this step.

No LLM is called and nothing is written outside temporary folders.

    python3 hyllfuzz/agent/tools/probe_control.py --subject <x.autotrace> \
        --source-dir <src> --analyzer <autobug> --args ". @@" --seed <file> \
        [--sample 8] [--rng 1] [--no-trim-check] \
        [--queue <out>/master/queue [--queue-seeds 8] [--skip-mutants] [--cond file.c:N ...]]
"""
import argparse
import collections
import os
import random
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import input_probe  # noqa: E402

NAMES = {True: "independent", False: "dependent", None: "undecided"}


def fmt(taken) -> str:
    return "-" if taken is None else "[" + ",".join(map(str, sorted(taken))) + "]"


def short(sig: tuple) -> str:
    return " > ".join(os.path.basename(x) for x in sig)


def precise_run(analyzer, source_dir, subject, args, data, trim, stats):
    """
    One input on the precise path: trace it, run get-branch on the whole trace
    and, with `trim`, once more per source file on the trace trimmed to it.
    Returns the whole-trace result ({} on failure). Adds to `stats`.
    """
    work = tempfile.mkdtemp(prefix="control_run_")
    try:
        trace = input_probe._trace(subject, args, data, work)
        if trace is None:
            return {}
        started = time.monotonic()
        full = input_probe._get_branch(analyzer, source_dir, trace, work) or {}
        stats["full_sec"].append(time.monotonic() - started)
        if not trim:
            return full
        by_file = collections.defaultdict(list)
        for key in full:
            by_file[key.rpartition(":")[0]].append(key)
        for path, keys in sorted(by_file.items()):
            trimmed = os.path.join(work, "TRACE.trim.dump")
            sub = os.path.join(work, "trim")
            os.makedirs(sub, exist_ok=True)
            started = time.monotonic()
            kept = input_probe.trim_trace(trace, keys[0], trimmed)
            part = (input_probe._get_branch(analyzer, source_dir, trimmed, sub) or {}) \
                if kept else {}
            stats["trim_sec"].append(time.monotonic() - started)
            stats["trim_lines"].append(kept or 0)
            same_file = set(keys) | {k for k in part if k.rpartition(":")[0] == path}
            for key in sorted(same_file):
                stats["compared"] += 1
                if full.get(key) != part.get(key):
                    stats["wrong"].append((stats["input"], key, full.get(key), part.get(key)))
            shutil.rmtree(sub, ignore_errors=True)
        return full
    finally:
        stats["input"] += 1
        shutil.rmtree(work, ignore_errors=True)


def avg(xs) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def resolve_cond(text, base, source_dir):
    """
    `file.c:N` (or a path) -> a normalised key: the condition of the seed's
    result whose key ends with it, else the path joined to the source dir.
    """
    for key in base:
        if key == text or key.endswith("/" + text):
            return key
    if os.path.isabs(text.rpartition(":")[0]):
        return input_probe.norm_key(text)
    return input_probe.norm_key(os.path.join(source_dir, text))


def queue_rule(a, subject, source_dir, args, seed, base, verdicts, rng):
    """
    Step 4: the queue rule for every condition of the seed's result and every
    --cond. Prints the table per file and the details of --cond.
    """
    extra = [resolve_cond(c, base, source_dir) for c in a.cond]
    keys = list(dict.fromkeys(list(base) + extra))
    picked = input_probe.queue_seeds(a.queue, a.queue_seeds, rng, seed)
    print(f"queue rule: {len(picked)} other seeds of {a.queue} "
          f"(distinct contents, rng {a.rng}), {len(keys)} conditions")
    if not picked:
        print("  no queue seed to compare with\n")
        return
    started = time.monotonic()
    seed_prof = input_probe.profile_input(subject, args, seed, keys, source_dir) or {}
    # the seed once more: a condition whose profile changes between two runs of
    # the same input (time, addresses) would look dependent for that reason only
    again = input_probe.profile_input(subject, args, seed, keys, source_dir) or {}
    unstable = {k for k in keys if seed_prof.get(k) != again.get(k)}
    profs = []
    for path, data in picked:
        profs.append((os.path.basename(path), len(data),
                      input_probe.profile_input(subject, args, data, keys, source_dir)))
    took = time.monotonic() - started
    print(f"  {len(picked) + 2} runs in {took:.0f} s ({took / (len(picked) + 2):.2f} s per input "
          f"for all conditions in one pass)")
    print(f"  unstable (profile differs between two runs of the seed): {len(unstable)}\n")

    per_file = collections.defaultdict(collections.Counter)
    new_verdicts = {}
    for key in base:
        sp = seed_prof.get(key)
        others = [p.get(key) if p is not None else None for _, _, p in profs]
        v = input_probe.judge_profiles(sp, others)
        new_verdicts[key] = v
        rel = os.path.relpath(key.rpartition(":")[0], os.path.realpath(source_dir))
        c = per_file[rel]
        c[NAMES[v]] += 1
        if key in unstable:
            c["unstable"] += 1
        if v is False:
            whys = {input_probe.why_differs(sp, o) for o in others if o is not None and o != sp}
            for why in ("hits", "lines", "unreached"):
                if why in whys:
                    c["by " + why] += 1
                    break
        if verdicts:
            c["old " + NAMES[verdicts.get(key)]] += 1
    head = f"{'file':<32} {'dep':>5} {'(hits':>6} {'lines':>5} {'unre)':>5} {'indep':>6} {'undec':>6} {'unstb':>6}"
    if verdicts:
        head += f"   {'mutant rule: dep':>16} {'indep':>6} {'undec':>6}"
    print(head)
    total = collections.Counter()
    for rel in sorted(per_file):
        c = per_file[rel]
        total.update(c)
        line = (f"{rel[:32]:<32} {c['dependent']:>5} {c['by hits']:>6} {c['by lines']:>5} "
                f"{c['by unreached']:>5} {c['independent']:>6} {c['undecided']:>6} {c['unstable']:>6}")
        if verdicts:
            line += (f"   {c['old dependent']:>16} {c['old independent']:>6} "
                     f"{c['old undecided']:>6}")
        print(line)
    line = (f"{'total':<32} {total['dependent']:>5} {total['by hits']:>6} {total['by lines']:>5} "
            f"{total['by unreached']:>5} {total['independent']:>6} {total['undecided']:>6} {total['unstable']:>6}")
    if verdicts:
        line += (f"   {total['old dependent']:>16} {total['old independent']:>6} "
                 f"{total['old undecided']:>6}")
    print(line)
    print("  dep = dependent, by reason (checked in this order): hits = another hit count, "
          "lines = other lines after it, unre = a seed that does not reach it")
    print("  unstb = the seed's own two runs differ there (counted in the other columns too)\n")
    if verdicts:
        flips = collections.Counter((NAMES[verdicts.get(k)], NAMES[v])
                                    for k, v in new_verdicts.items())
        print("mutant rule -> queue rule:")
        for (old, new), n in sorted(flips.items()):
            print(f"  {old:<11} -> {new:<11} {n}")
        print()

    for key in extra:
        rel = os.path.relpath(key, os.path.realpath(source_dir))
        sp = seed_prof.get(key)
        others = [p.get(key) if p is not None else None for _, _, p in profs]
        v = input_probe.judge_profiles(sp, others)
        print(f"condition {rel}: {NAMES[v]}"
              + (f" (mutant rule: {NAMES[verdicts.get(key)]})" if key in verdicts else ""))
        print(f"  seed {os.path.basename(a.seed)}: hits {sp[0] if sp else '-'}, "
              f"{len(sp[1]) if sp else 0} signatures"
              + ("  (UNSTABLE: differs in a second run of the seed)" if key in unstable else ""))
        for (name, size, _), o in zip(profs, others):
            if o is None:
                state = "run failed"
            elif sp is not None and o == sp:
                state = "same"
            elif sp is not None and sp[0]:
                state = "differs: " + input_probe.why_differs(sp, o)
            else:
                state = "-"
            print(f"  {name[:40]:<40} {size:>7} B  hits {o[0] if o else '-':>5}, "
                  f"{len(o[1]) if o else 0:>3} signatures  {state}")
        if sp and sp[0]:
            for sig in sorted(sp[1])[:3]:
                print(f"    seed signature: {short(sig)}")
        print()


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
    p.add_argument("--no-trim-check", action="store_true",
                   help="skip the trimmed-trace comparison (step 2)")
    p.add_argument("--queue", help="an AFL queue directory: run the queue rule (step 4)")
    p.add_argument("--queue-seeds", type=int, default=globals.PROBE_QUEUE_SEEDS,
                   help=f"other queue seeds to run (default {globals.PROBE_QUEUE_SEEDS})")
    p.add_argument("--cond", action="append", default=[],
                   help="file.c:N to show in detail in step 4 (repeatable)")
    p.add_argument("--skip-mutants", action="store_true",
                   help="skip steps 1-3 (only the seed's get-branch, then step 4)")
    a = p.parse_args(argv)
    if a.skip_mutants and not a.queue:
        p.error("--skip-mutants needs --queue")

    subject = os.path.abspath(a.subject)
    source_dir = os.path.abspath(a.source_dir)
    analyzer = os.path.abspath(a.analyzer)
    args = a.args if a.args else None
    with open(a.seed, "rb") as f:
        seed = f.read()
    rng = random.Random(a.rng)
    mutants = [input_probe.mutate(seed, rng) for _ in range(globals.PROBE_MUTANTS)]
    if a.queue:
        a.queue = os.path.abspath(a.queue)
    os.chdir(tempfile.mkdtemp(prefix="control_"))  # the target runs in the CWD
    print(f"FAST_BRANCH_CHECK={int(globals.FAST_BRANCH_CHECK)} "
          f"TRIM_TRACE={int(globals.TRIM_TRACE)} FAST_CHECK_LINES={globals.FAST_CHECK_LINES}")

    trim = not a.no_trim_check and not a.skip_mutants
    stats = {"full_sec": [], "trim_sec": [], "trim_lines": [], "compared": 0, "wrong": [],
             "input": 0}
    started = time.monotonic()
    base = precise_run(analyzer, source_dir, subject, args, seed, trim, stats)
    if not base:
        print("the seed gave no branch dump", file=sys.stderr)
        return 1
    if a.skip_mutants:
        print(f"seed {os.path.basename(a.seed)} ({len(seed)} bytes), {len(base)} conditions "
              f"(get-branch {time.monotonic() - started:.0f} s); steps 1-3 skipped\n")
        queue_rule(a, subject, source_dir, args, seed, base, {}, random.Random(a.rng))
        return 0
    precise = [precise_run(analyzer, source_dir, subject, args, m, trim, stats)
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

    if trim:
        wrong = stats["wrong"]
        print(f"trimmed trace against the whole trace: {stats['compared'] - len(wrong)} of "
              f"{stats['compared']} condition results agree "
              f"({len(stats['trim_sec'])} trimmed get-branch runs)")
        print(f"  whole trace: get-branch {avg(stats['full_sec']):.2f} s on average")
        print(f"  trimmed:     trim + get-branch {avg(stats['trim_sec']):.2f} s on average, "
              f"max {max(stats['trim_sec'], default=0):.2f} s, "
              f"{avg(stats['trim_lines']):.0f} lines kept on average")
        for i, key, full, part in wrong[:40]:
            rel = os.path.relpath(key, os.path.realpath(source_dir))
            print(f"  MISMATCH input {i} ({'seed' if i == 0 else 'mutant'}) {rel}: "
                  f"whole {fmt(full)} trimmed {fmt(part)}")
        if len(wrong) > 40:
            print(f"  ... {len(wrong) - 40} more")
        print()

    if a.queue:
        queue_rule(a, subject, source_dir, args, seed, base, verdicts, random.Random(a.rng))

    if a.sample <= 0:
        return 0
    # half of the sample from dependent conditions, the rest from the others
    dep = sorted(k for k, v in verdicts.items() if v is False)
    other = sorted(k for k, v in verdicts.items() if v is not False)
    rng.shuffle(dep)
    rng.shuffle(other)
    half = min(len(dep), (a.sample + 1) // 2)
    sample = dep[:half] + other[:a.sample - half]
    same = differ = old_differ = 0
    seconds = []
    print(f"fast check against the precise path, {len(sample)} conditions:")
    for key in sample:
        prober = input_probe.Prober(analyzer, source_dir, subject, args, key)
        prober.set_seed(seed, seed_taken=base[key])
        started = time.monotonic()
        wrong = old_wrong = 0
        notes = []
        for idx, (m, pm) in enumerate(zip(mutants, precise), 1):
            got, want = prober.taken(m), pm.get(key)
            sigs, seed_sigs = prober.last_sigs, prober.seed_sigs
            # what the old rule (a subset of the seed's signatures = same) answered
            old = got
            if sigs is not None and seed_sigs is not None and sigs <= seed_sigs:
                old = prober.seed_taken
            if got != want:
                wrong += 1
            if old != want:
                old_wrong += 1
            if got != want or old != want:
                note = (f"    mutant {idx}: {prober.last_how}, answer {fmt(got)}, "
                        f"old rule {fmt(old)}, precise {fmt(want)}")
                if sigs is not None and seed_sigs is not None:
                    only_seed = sorted(seed_sigs - sigs)
                    only_mut = sorted(sigs - seed_sigs)
                    note += (f"\n      signatures: seed {len(seed_sigs)}, mutant {len(sigs)}, "
                             f"only in seed {len(only_seed)}, only in mutant {len(only_mut)}")
                    for sig in only_seed[:3]:
                        note += f"\n        seed only:   {short(sig)}"
                    for sig in only_mut[:3]:
                        note += f"\n        mutant only: {short(sig)}"
                notes.append(note)
        took = time.monotonic() - started
        seconds.append(took / max(1, len(mutants)))
        same += len(mutants) - wrong
        differ += wrong
        old_differ += old_wrong
        rel = os.path.relpath(key, os.path.realpath(source_dir))
        print(f"  {rel:<36} {NAMES[verdicts[key]]:<11} mismatches {wrong}/{len(mutants)} "
              f"(old rule {old_wrong})  {took:.1f} s  ({prober.summary()})")
        for note in notes:
            print(note)
    print(f"\nfast check agreed on {same} of {same + differ} mutant runs "
          f"(old subset rule: {same + differ - old_differ}); "
          f"{avg(seconds):.2f} s per candidate on average, max {max(seconds, default=0):.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
