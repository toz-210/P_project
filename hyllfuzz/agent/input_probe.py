"""
Run candidate inputs on the AutoTrace build and read which branches of a
condition they take, without AFL and without the LLM.

Used by method 3 (project_docs/design_input_independent.md): before calling the
LLM for a roadblock, run a few random byte mutants of the seed. If every mutant
that reaches the condition takes exactly the branches the seed takes, the
branch is judged input-independent and deferred (selected only when nothing
else is left), never removed.

The program runs in the agent's working directory, as in
utils.dump_execution_trace. `autobug get-branch` runs in a temporary directory
of its own, because it writes BRANCH.dump to its working directory, which the
tracker thread also uses; paths are made absolute for it and condition keys
are compared after normalising them (`norm_key`).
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


def run_input(analyzer: str, source_code_dir: str, subject: str, args: Optional[str],
              data: bytes, timings: Optional[dict] = None) -> Optional[dict]:
    """
    Run `data` on the AutoTrace build and return {normalised cond_key: frozenset
    of branch ids taken}, or None if no trace or branch dump could be made.
    `timings` (measurement only, tools/probe_timing.py): if given, filled with
    exec_sec, trace_bytes, trace_lines, get_branch_sec and branch_lines.
    """
    cwd = os.getcwd()
    analyzer = os.path.abspath(analyzer) if os.sep in analyzer else analyzer
    source_code_dir = os.path.abspath(source_code_dir)
    work = tempfile.mkdtemp(prefix="probe_")
    try:
        seed_path = os.path.join(work, "input")
        with open(seed_path, "wb") as f:
            f.write(data)
        trace = os.path.join(work, "TRACE.dump")
        env = {**os.environ, "TRACE_DUMP": trace}
        kwargs = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                      cwd=cwd, timeout=globals.PROBE_EXEC_TIMEOUT_SEC)
        started = time.monotonic()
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
        if timings is not None:
            timings["exec_sec"] = time.monotonic() - started
        if not os.path.exists(trace):
            return None
        if timings is not None:
            timings["trace_bytes"] = os.path.getsize(trace)
            timings["trace_lines"] = _count_lines(trace)
        started = time.monotonic()
        try:
            result = subprocess.run([analyzer, "get-branch", source_code_dir, trace,
                                     "--output", "/dev/null"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    cwd=work, timeout=globals.PROBE_EXEC_TIMEOUT_SEC * 6)
        except (subprocess.TimeoutExpired, OSError) as e:
            logging.error(f"Probe get-branch failed: {e}")
            return None
        if timings is not None:
            timings["get_branch_sec"] = time.monotonic() - started
        dump = os.path.join(work, "BRANCH.dump")
        if result.returncode != 0 or not os.path.exists(dump):
            return None
        taken = parse_branch_dump(dump)
        if timings is not None:
            timings["branch_lines"] = len(taken)
        return {norm_key(k, work): v for k, v in taken.items()}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _count_lines(path: str) -> int:
    count = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            count += chunk.count(b"\n")
    return count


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


def check(cond_key: str, seed_path: str, analyzer: str, source_code_dir: str,
          subject: str, args: Optional[str], rng: Optional[random.Random] = None) -> bool:
    """
    Method 3 check of one roadblock with one seed, done once per roadblock.
    Returns True if the roadblock was deferred now. Writes the defer record.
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
    key = norm_key(cond_key)
    if seed:
        base = run_input(analyzer, source_code_dir, subject, args, seed)
        seed_taken = base.get(key) if base else None
        if seed_taken:
            mutants = []
            for _ in range(globals.PROBE_MUTANTS):
                taken = run_input(analyzer, source_code_dir, subject, args, mutate(seed, rng))
                t = taken.get(key) if taken else None
                mutants.append(t)
                if t and t != seed_taken:
                    break  # input-dependent: no need to run the rest
            verdict = judge(cond_key, seed_taken, mutants)
    with _lock:
        _verdicts[cond_key] = bool(verdict)
    logging.info(f"Input-independence check of {cond_key}: "
                 f"{ {True: 'independent', False: 'dependent', None: 'undecided'}[verdict] }")
    if verdict:
        llm_log.write_record(llm_log.make_record(
            llm_log.roadblock_from_cond_key(cond_key), "defer", "input_independent"))
        return True
    return False
