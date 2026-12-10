"""
Run candidate inputs on the AutoTrace build and read which branches of a
condition they take, without AFL and without the LLM.

Used by method 3 (project_docs/design_input_independent.md): before calling the
LLM for a roadblock, run a few other seeds of AFL's queue (rule "queue",
incidents.md 5-7). If every one runs the condition line as many times as the
seed and with the same lines right after it, the condition does not depend on
the input and is deferred (selected only when nothing else is left), never
removed. The first rule (rule "mutants": random byte mutants of the seed must
take the seed's branches) is kept for comparison; it cannot tell a roadblock,
which random mutations rarely flip, from an input-independent condition.

The program runs in the agent's working directory, as in
utils.dump_execution_trace. `autobug get-branch` runs in a temporary directory
of its own, because it writes BRANCH.dump to its working directory, which the
tracker thread also uses; paths are made absolute for it and condition keys
are compared after normalising them (`norm_key`).

Fast branch check (project_docs/incidents.md 5-4): `get-branch` takes about 90%
of a probe's time, so `Prober` first compares, in the candidate's trace, the
lines that run right after the condition line with the seed's
(`successor_signatures`). Only a candidate whose lines differ goes through
`get-branch`; the others take the seed's branches. A candidate is "the same" only
when its set of line signatures equals the seed's (incidents.md 5-5). When
get-branch does run, it gets a trace trimmed to the condition's source file
(`trim_trace`), which gives the same branches for that condition. Used by
methods 1 and 3 only; `run_input` and the tracker's seed analysis
(task.Cond_Tracker) are unchanged.
"""
import logging
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Optional

import globals
import llm_log

_lock = threading.Lock()
# cond_key -> True (input-independent, deferred) / False (input-dependent or undecided)
_verdicts: dict = {}


def reset() -> None:
    with _lock:
        _verdicts.clear()


def enabled() -> bool:
    return bool(globals.input_independence_check)


def deferred() -> set:
    with _lock:
        return {k for k, v in _verdicts.items() if v}


def is_checked(cond_key: str) -> bool:
    with _lock:
        return cond_key in _verdicts


def norm_key(cond_key: str, base_dir: Optional[str] = None) -> str:
    """
    `dir/../file.c:12` relative to `base_dir` (default: CWD) -> absolute, with
    symlinks resolved.
    """
    path, sep, line = cond_key.rpartition(":")
    if not sep:
        return cond_key
    if not os.path.isabs(path):
        path = os.path.join(base_dir or os.getcwd(), path)
    return f"{os.path.realpath(path)}:{line}"


def _trace(subject: str, args: Optional[str], data: bytes, work: str) -> Optional[str]:
    """
    Run `data` on the AutoTrace build with its trace written into `work`.
    Returns the trace path, or None if no trace was written.
    """
    seed_path = os.path.join(work, "input")
    with open(seed_path, "wb") as f:
        f.write(data)
    trace = os.path.join(work, "TRACE.dump")
    env = {**os.environ, "TRACE_DUMP": trace}
    kwargs = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                  cwd=os.getcwd(), timeout=globals.PROBE_EXEC_TIMEOUT_SEC)
    try:
        # same three argument forms as utils.dump_execution_trace
        if args is None:
            with open(seed_path, "rb") as f:
                subprocess.run([subject], stdin=f, **kwargs)
        elif not args.endswith("@@"):
            with open(seed_path, "rb") as f:
                subprocess.run([subject] + args.split(), stdin=f, **kwargs)
        else:
            subprocess.run([subject] + args[:-2].split() + [seed_path], **kwargs)
    except subprocess.TimeoutExpired:
        pass  # a hang may still have written a partial trace
    except OSError as e:
        logging.error(f"Probe run failed: {e}")
        return None
    return trace if os.path.exists(trace) else None


def _get_branch(analyzer: str, source_code_dir: str, trace: str, work: str) -> Optional[dict]:
    """
    `autobug get-branch` on `trace`, run in `work`. Returns {normalised
    cond_key: frozenset of branch ids taken}, or None on failure.
    """
    try:
        result = subprocess.run([analyzer, "get-branch", source_code_dir, trace,
                                 "--output", "/dev/null"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                cwd=work, timeout=globals.PROBE_EXEC_TIMEOUT_SEC * 6)
    except (subprocess.TimeoutExpired, OSError) as e:
        logging.error(f"Probe get-branch failed: {e}")
        return None
    dump = os.path.join(work, "BRANCH.dump")
    if result.returncode != 0 or not os.path.exists(dump):
        return None
    return {norm_key(k, work): v for k, v in parse_branch_dump(dump).items()}


def _abs_tools(analyzer: str, source_code_dir: str) -> tuple:
    analyzer = os.path.abspath(analyzer) if os.sep in analyzer else analyzer
    return analyzer, os.path.abspath(source_code_dir)


def run_input(analyzer: str, source_code_dir: str, subject: str, args: Optional[str],
              data: bytes) -> Optional[dict]:
    """
    Run `data` on the AutoTrace build and return {normalised cond_key: frozenset
    of branch ids taken}, or None if no trace or branch dump could be made.
    """
    analyzer, source_code_dir = _abs_tools(analyzer, source_code_dir)
    work = tempfile.mkdtemp(prefix="probe_")
    try:
        trace = _trace(subject, args, data, work)
        if trace is None:
            return None
        return _get_branch(analyzer, source_code_dir, trace, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------- fast branch check

RETURNED = "<return>"   # the function returned before enough lines ran
ENDED = "<end>"         # the trace ended (exit, crash, timeout)


def successor_signatures(trace_path: str, cond_key: str, source_code_dir: str,
                         n_lines: Optional[int] = None) -> Optional[frozenset]:
    """
    For every time the condition line `cond_key` (normalised, as from
    `norm_key`) runs in the trace, the next `n_lines` different lines that run
    in the same function: lines of called functions (between CLL and its RET)
    are skipped, and RETURNED / ENDED close a signature early. Which lines run
    right after the condition shows which branch was taken.
    Returns the set of these tuples, or None if the condition line never runs.

    Trace lines are `EXE|CLL|RET #thread /abs/file.c:line` (AutoBug/autotrace.c);
    CLL is written on entering a function and RET on leaving it. Threads are
    not told apart (the subjects are single-threaded).
    """
    profiles = condition_profiles(trace_path, [cond_key], source_code_dir, n_lines)
    if profiles is None:
        return None
    hits, sigs = profiles[cond_key]
    return sigs if hits else None


def condition_profiles(trace_path: str, cond_keys, source_code_dir: str,
                       n_lines: Optional[int] = None) -> Optional[dict]:
    """
    One pass over the trace for several conditions (normalised keys):
    {cond_key: (hits, signatures)}, where `hits` is how many times the
    condition line ran (a line that writes several EXE in a row counts once)
    and `signatures` is as in `successor_signatures` (empty if hits is 0).
    None if the trace cannot be read.
    """
    n_lines = globals.FAST_CHECK_LINES if n_lines is None else n_lines
    keys = list(dict.fromkeys(cond_keys))
    real_src = os.path.realpath(source_code_dir)
    # line number -> [(key, path, "/relative/path" or None)]
    by_line = {}
    for key in keys:
        path, _, line = key.rpartition(":")
        try:
            rel = os.path.relpath(path, real_src)
        except ValueError:
            rel = None
        rel = "/" + rel if rel and not rel.startswith("..") else None
        by_line.setdefault(line.encode(), []).append((key, path, rel))
    single = None
    if len(keys) == 1:
        line = keys[0].rpartition(":")[2]
        single = (":" + line + "\n").encode()
    file_keys = {}     # (file bytes, line bytes) -> key or None

    def target_of(loc: bytes) -> Optional[str]:
        f, _, line = loc.rpartition(b":")
        got = file_keys.get((f, line), 0)
        if got == 0:
            got = None
            name = f.decode(errors="replace")
            for key, path, rel in by_line.get(line, ()):
                if (name == path or (rel is not None and name.endswith(rel))
                        or os.path.realpath(name) == path):
                    got = key
                    break
            file_keys[(f, line)] = got
        return got

    hits = {k: 0 for k in keys}
    sigs = {k: set() for k in keys}
    open_sigs = []     # [depth, lines so far, last line, key] per hit still collecting
    depth = 0
    try:
        f = open(trace_path, "rb")
    except OSError:
        return None
    with f:
        for raw in f:
            kind = raw[:1]
            if kind == b"C":                      # CLL: entering a function
                depth += 1
                continue
            if kind == b"R":                      # RET: leaving a function
                if open_sigs:
                    still = []
                    for s in open_sigs:
                        if s[0] >= depth:
                            sigs[s[3]].add(tuple(s[1]) + (RETURNED,))
                        else:
                            still.append(s)
                    open_sigs = still
                depth -= 1
                continue
            if kind != b"E":
                continue
            if single is not None:
                maybe = raw.endswith(single) or raw.endswith(single[:-1])
            else:
                maybe = raw.rstrip().rpartition(b":")[2] in by_line
            if not open_sigs and not maybe:
                continue                          # the common case: nothing to do
            loc = raw.split(b" ", 2)[-1].strip()
            key = target_of(loc) if maybe else None
            if open_sigs:
                still = []
                for s in open_sigs:
                    if s[0] == depth and loc != s[2]:
                        s[1].append(loc.decode(errors="replace"))
                        s[2] = loc
                        if len(s[1]) >= n_lines:
                            sigs[s[3]].add(tuple(s[1]))
                            continue
                    still.append(s)
                open_sigs = still
            if key is not None:
                # one hit per run of the line (a line can write several EXE)
                if not any(s[0] == depth and not s[1] and s[3] == key for s in open_sigs):
                    hits[key] += 1
                    open_sigs.append([depth, [], loc, key])
    for s in open_sigs:
        sigs[s[3]].add(tuple(s[1]) + (ENDED,))
    return {k: (hits[k], frozenset(sigs[k])) for k in keys}


def trim_trace(trace_path: str, cond_key: str, out_path: str) -> Optional[int]:
    """
    Copy to `out_path` only the trace lines (EXE, CLL and RET) whose file has
    the basename of the condition's file. Returns the number of lines kept, or
    None if the trace cannot be read or written.

    Why the branches of `cond_key` stay the same (AutoBug.cpp summarizeTrace):
    get-branch looks at each trace line on its own, finds the if/switch arm of
    its function that the line lies in and ORs that arm into the condition's
    mask. The lines inside a condition are in the condition's file, so lines
    of other files never change its mask. autobug finds a trace file by its
    basename (resolvePath), so keeping every line with that basename keeps all
    lines it could map to the condition's file. Source files are parsed only
    when a trace line names them, so fewer files are parsed too.
    """
    path = cond_key.rpartition(":")[0]
    needle = (os.path.basename(path) + ":").encode()
    kept = 0
    try:
        with open(trace_path, "rb") as src, open(out_path, "wb") as out:
            for raw in src:
                i = raw.find(needle)
                # the location is the last field: preceded by "/" or the space
                if i > 0 and raw[i - 1] in (0x2F, 0x20):
                    out.write(raw)
                    kept += 1
    except OSError as e:
        logging.error(f"Trace trim failed: {e}")
        return None
    return kept


class Prober:
    """
    Runs candidate inputs for one condition and reads the branches they take
    there, comparing each with one seed. With the fast check on, a candidate
    whose set of line signatures after the condition equals the seed's is taken
    to go the seed's way, and `get-branch` is not run for it; one that does not
    reach the condition line gives None, also without `get-branch`. Only the
    others (and every candidate when the check is off, or when the seed's trace
    does not show the condition line) go through `get-branch`, on the same
    trace, trimmed to the condition's file when TRIM_TRACE is on.

    `last_how` and `last_sigs` describe the last candidate (for
    tools/probe_control.py): how it was decided ("fast", "unreached",
    "precise") and its signatures (None if not computed or not reached).
    """

    def __init__(self, analyzer: str, source_code_dir: str, subject: str,
                 args: Optional[str], cond_key: str):
        self.analyzer, self.source_code_dir = _abs_tools(analyzer, source_code_dir)
        self.subject = subject
        self.args = args
        self.key = norm_key(cond_key)
        self.seed_taken: Optional[frozenset] = None
        self.seed_sigs: Optional[frozenset] = None
        self.fast_skipped = 0     # candidates decided without get-branch
        self.precise = 0          # candidates that went through get-branch
        self.last_how: Optional[str] = None
        self.last_sigs: Optional[frozenset] = None

    def _run(self, data: bytes, fn):
        work = tempfile.mkdtemp(prefix="probe_")
        try:
            trace = _trace(self.subject, self.args, data, work)
            return fn(trace, work) if trace is not None else None
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _precise(self, trace: str, work: str) -> Optional[frozenset]:
        """
        get-branch on `trace` (trimmed to the condition's file when TRIM_TRACE
        is on); the branches taken at the condition, or None.
        """
        if globals.TRIM_TRACE:
            trimmed = os.path.join(work, "TRACE.trim.dump")
            kept = trim_trace(trace, self.key, trimmed)
            if kept == 0:
                return None        # no line of the condition's file ran
            if kept is not None:
                trace = trimmed
        taken = _get_branch(self.analyzer, self.source_code_dir, trace, work)
        return taken.get(self.key) if taken else None

    def set_seed(self, data: bytes, seed_taken: Optional[frozenset] = None) -> Optional[frozenset]:
        """
        Run the seed once. Its branches come from `get-branch` unless the
        caller gives them (`seed_taken`). Returns the seed's branches.
        """
        if seed_taken is not None and not globals.FAST_BRANCH_CHECK:
            self.seed_taken = seed_taken
            return seed_taken                      # nothing to learn from running it
        def fn(trace, work):
            if globals.FAST_BRANCH_CHECK:
                self.seed_sigs = successor_signatures(trace, self.key, self.source_code_dir)
            if seed_taken is not None:
                return seed_taken
            return self._precise(trace, work)
        result = self._run(data, fn)
        self.seed_taken = result if result is not None else seed_taken
        if globals.FAST_BRANCH_CHECK and self.seed_sigs is None:
            logging.info(f"Fast branch check off for {self.key}: "
                         f"the seed's trace does not show the condition line")
        return self.seed_taken

    def taken(self, data: bytes) -> Optional[frozenset]:
        """
        The branches `data` takes at the condition; None if it does not reach
        the condition or the run failed.
        """
        self.last_how, self.last_sigs = None, None
        def fn(trace, work):
            if globals.FAST_BRANCH_CHECK and self.seed_sigs is not None:
                sigs = successor_signatures(trace, self.key, self.source_code_dir)
                self.last_sigs = sigs
                if sigs is None:
                    self.fast_skipped += 1
                    self.last_how = "unreached"
                    return None                    # the condition line never ran
                if sigs == self.seed_sigs:
                    self.fast_skipped += 1
                    self.last_how = "fast"
                    return self.seed_taken         # same lines as the seed: same branches
            self.precise += 1
            self.last_how = "precise"
            return self._precise(trace, work)
        return self._run(data, fn)

    def summary(self) -> str:
        return f"{self.fast_skipped} decided by the fast check, {self.precise} by get-branch"


def parse_branch_dump(path: str) -> dict:
    """
    Lines `cond_key [1,2]/3` -> {cond_key: frozenset({1, 2})}.
    """
    taken = {}
    with open(path, "r", errors="replace") as f:
        for line in f:
            parts = line.strip().split(" ")
            if len(parts) != 2:
                continue
            covered = parts[1].split("/")[0].strip("[]")
            taken[parts[0]] = frozenset(int(b) for b in covered.split(",") if b.strip().isdigit())
    return taken


def mutate(data: bytes, rng: random.Random) -> bytes:
    """
    Replace 1..PROBE_MAX_BYTES random bytes with random values.
    """
    out = bytearray(data)
    for _ in range(rng.randint(1, min(globals.PROBE_MAX_BYTES, len(out)))):
        out[rng.randrange(len(out))] = rng.randrange(256)
    return bytes(out)


def judge(cond_key: str, seed_taken: Optional[frozenset], mutant_taken: list) -> Optional[bool]:
    """
    True: input-independent; False: input-dependent; None: undecided (the seed
    does not reach the condition, or too few mutants do).
    `mutant_taken`: per mutant, the branch set at cond_key or None if not reached.
    """
    if not seed_taken:
        return None
    reached = [t for t in mutant_taken if t]
    if any(t != seed_taken for t in reached):
        return False
    if len(reached) < globals.PROBE_MIN_REACHED:
        return None
    return True


# ------------------------------------------- method 3, rule "queue" (5-7)

def queue_seeds(queue_dir: str, n: int, rng: random.Random,
                exclude: Optional[bytes] = None) -> list:
    """
    Up to `n` entries of an AFL queue directory (files named `id:...`) with
    contents different from each other and from `exclude`, picked at random.
    Returns [(path, data)]. Empty if the directory cannot be read.
    """
    try:
        names = sorted(x for x in os.listdir(queue_dir) if x.startswith("id:"))
    except OSError:
        return []
    rng.shuffle(names)
    seen = {exclude} if exclude is not None else set()
    out = []
    for name in names:
        if len(out) >= n:
            break
        path = os.path.join(queue_dir, name)
        try:
            if os.path.getsize(path) > globals.PROBE_MAX_SEED_BYTES:
                continue
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            continue
        if not data or data in seen:
            continue
        seen.add(data)
        out.append((path, data))
    return out


def profile_input(subject: str, args: Optional[str], data: bytes, cond_keys,
                  source_code_dir: str) -> Optional[dict]:
    """
    Run `data` on the AutoTrace build and return condition_profiles for
    `cond_keys` (normalised), or None if no trace was written.
    """
    work = tempfile.mkdtemp(prefix="probe_")
    try:
        trace = _trace(subject, args, data, work)
        if trace is None:
            return None
        return condition_profiles(trace, cond_keys, source_code_dir)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def judge_profiles(seed_profile: Optional[tuple], others: list) -> Optional[bool]:
    """
    Rule "queue". `seed_profile`: (hits, signatures) of the condition for the
    seed; `others`: the same for other queue seeds (None if the run failed).
    True (independent) only if at least PROBE_MIN_REACHED other seeds ran and
    every one has the seed's hit count and signatures; False (dependent) as
    soon as one differs, including one that does not reach the condition
    (0 hits); None (undecided) if the seed does not reach it or too few ran.
    """
    if not seed_profile or not seed_profile[0]:
        return None
    ran = [p for p in others if p is not None]
    if any(p != seed_profile for p in ran):
        return False
    if len(ran) < globals.PROBE_MIN_REACHED:
        return None
    return True


def why_differs(seed_profile: tuple, other: tuple) -> str:
    """
    For logs and tools/probe_control.py: "unreached", "hits" or "lines".
    """
    if not other[0]:
        return "unreached"
    if other[0] != seed_profile[0]:
        return "hits"
    return "lines"


def _check_queue(key: str, seed: bytes, source_code_dir: str, subject: str,
                 args: Optional[str], queue_dir: Optional[str],
                 rng: random.Random) -> tuple:
    """
    Rule "queue" for one condition. Returns (verdict, note for the log).
    """
    source_code_dir = os.path.abspath(source_code_dir)
    seed_prof = (profile_input(subject, args, seed, [key], source_code_dir) or {}).get(key)
    if not seed_prof or not seed_prof[0]:
        return None, "the seed does not reach the condition line"
    others = []
    note = ""
    for path, data in queue_seeds(queue_dir or "", globals.PROBE_QUEUE_SEEDS, rng, seed):
        prof = (profile_input(subject, args, data, [key], source_code_dir) or {}).get(key)
        others.append(prof)
        if prof is not None and prof != seed_prof:
            note = f"{os.path.basename(path)} differs ({why_differs(seed_prof, prof)})"
            break  # input-dependent: no need to run the rest
    ran = sum(p is not None for p in others)
    return judge_profiles(seed_prof, others), \
        f"{ran} queue seeds run, seed hits {seed_prof[0]}" + (f", {note}" if note else "")


def check(cond_key: str, seed_path: str, analyzer: str, source_code_dir: str,
          subject: str, args: Optional[str], rng: Optional[random.Random] = None,
          queue_dir: Optional[str] = None) -> bool:
    """
    Method 3 check of one roadblock with one seed, done once per roadblock.
    Returns True if the roadblock was deferred now. Writes the defer record.
    With PROBE_RULE "queue" the other inputs are seeds of `queue_dir`
    (default: AFL's queue, globals.fuzzer_seed_queue); with "mutants" they are
    random byte mutants of the seed.
    """
    with _lock:
        if cond_key in _verdicts:
            return False
    rng = rng or random.Random()
    try:
        with open(seed_path, "rb") as f:
            seed = f.read()
    except OSError:
        seed = b""
    verdict = None
    start = time.time()
    rule = "mutants" if globals.PROBE_RULE == "mutants" else "queue"
    if rule == "queue":
        note = "empty seed"
        if seed:
            verdict, note = _check_queue(norm_key(cond_key), seed, source_code_dir, subject,
                                         args, queue_dir or globals.fuzzer_seed_queue, rng)
    else:
        prober = Prober(analyzer, source_code_dir, subject, args, cond_key)
        if seed:
            seed_taken = prober.set_seed(seed)
            if seed_taken:
                mutants = []
                for _ in range(globals.PROBE_MUTANTS):
                    t = prober.taken(mutate(seed, rng))
                    mutants.append(t)
                    if t and t != seed_taken:
                        break  # input-dependent: no need to run the rest
                verdict = judge(cond_key, seed_taken, mutants)
        note = f"mutants: {prober.summary()}"
    with _lock:
        _verdicts[cond_key] = bool(verdict)
    logging.info(f"Input-independence check of {cond_key}: "
                 f"{ {True: 'independent', False: 'dependent', None: 'undecided'}[verdict] } "
                 f"in {time.time() - start:.1f} s (rule {rule}: {note})")
    if verdict:
        llm_log.write_record(llm_log.make_record(
            llm_log.roadblock_from_cond_key(cond_key), "defer", "input_independent"))
        return True
    return False
