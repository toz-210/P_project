"""B5 orchestration only; never import fuzzer code or rewrite its metadata."""

import argparse
import ctypes
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
STOP_SIGNAL = 0
METHODS = ("m1", "m2", "m3", "m4", "m5")

# Resolve the same trusted target configuration as run_one.sh. These checks
# supplement its existence-only checks without changing the execution settings.
PREFLIGHT = r'''
set -eu
REPO_ROOT="$1"
. "$2"
fuzzer="$3"
executable() { [ -f "$2" ] && [ -x "$2" ] || { echo "missing executable $1: $2" >&2; exit 2; }; }
directory() { [ -d "$2" ] && [ -r "$2" ] || { echo "missing directory $1: $2" >&2; exit 2; }; }
command -v "${PYTHON:-python3}" >/dev/null || { echo "missing Python executable" >&2; exit 2; }
executable afl-fuzz "${AFL_FUZZ:-$HYLLFUZZ_DIR/afl-fuzz}"
executable 'AFL build' "$TARGET_AFL_BIN"
directory seeds "$TARGET_SEEDS"
[ -r "$HYLLFUZZ_DIR/run.py" ] || { echo 'missing run.py' >&2; exit 2; }
if [ "$fuzzer" != afl ]; then
    executable 'AutoTrace build' "$TARGET_AUTOTRACE_BIN"
    executable autobug "$HYLLFUZZ_DIR/agent/AutoBug/autobug"
    directory source "$TARGET_SRC_DIR"
    [ -r "$HYLLFUZZ_DIR/agent/main.py" ] || { echo 'missing agent/main.py' >&2; exit 2; }
    command -v claude >/dev/null || { echo 'missing claude executable' >&2; exit 2; }
fi
'''


def now():
    return datetime.now(timezone.utc).isoformat()


def positive(value):
    if not re.fullmatch(r"[0-9]+", value) or not 0 < int(value) <= 2147483647:
        raise argparse.ArgumentTypeError("must be an integer from 1 to 2147483647")
    return int(value)


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fuzzer", choices=("afl", "hyllfuzz", "smart"))
    parser.add_argument("target")
    parser.add_argument("repeats", type=positive)
    parser.add_argument("duration_sec", type=positive)
    parser.add_argument("--methods")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.target):
        parser.error("target must be a name, not a path")
    if args.methods is not None:
        methods = args.methods.split(",")
        if args.fuzzer != "smart" or any(m not in METHODS for m in methods):
            parser.error("--methods is only for smart; use a comma-separated list of m1..m5")
        if len(set(methods)) != len(methods):
            parser.error("--methods must not contain duplicates")
    return args


def check_method_support(launcher, args):
    """Recognize the reviewed launcher's m5 parser without executing a campaign.

    No capability-query interface exists. Fail closed for unknown implementations;
    do not probe the launcher by running it with real target settings.
    """
    if args.methods is None or "m5" not in args.methods.split(","):
        return
    source = launcher.read_text(encoding="utf-8")
    source = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    if not re.search(r'case\s+"\$m"\s+in\s+.*?\bm5\)\s*M5=true\s*;;', source, re.S):
        raise RuntimeError("m5 requested but this run_one.sh has no recognized m5 support; "
                           "use an approved m5-capable launcher (PR #24). No experiment started")


def interrupted(signum, _frame):
    global STOP_SIGNAL
    if not STOP_SIGNAL:
        STOP_SIGNAL = signum


def subreaper():
    # run_one.sh uses job control, so killing its process group alone misses
    # run.py's group. Adopt orphan descendants even if they create new sessions.
    if sys.platform != "linux" or not Path("/proc/self/task").exists():
        raise RuntimeError("B5 requires Linux with /proc for descendant cleanup")
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "cannot enable child subreaper")


def descendants(pid):
    # /proc/PID/task/PID/children is absent on some Linux kernels. The stat
    # parent field also finds adopted children and works without that option.
    by_parent = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_text().rpartition(")")[2].split()
            by_parent.setdefault(int(fields[1]), []).append(int(entry.name))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    found = set()
    pending = [pid]
    while pending:
        parent = pending.pop()
        for child in by_parent.get(parent, []):
            if child not in found:
                found.add(child)
                pending.append(child)
    return found


def cleanup(proc):
    """TERM, then KILL and reap all owned descendants, including other groups."""
    signalled = set()
    deadline = time.monotonic() + 5
    while True:
        if proc is not None:
            proc.poll()  # Let Popen collect its own status before reaping orphans.
        if proc is None or proc.returncode is not None:
            while True:
                try:
                    if os.waitpid(-1, os.WNOHANG)[0] == 0:
                        break
                except ChildProcessError:
                    break
        children = descendants(os.getpid())
        if not children:
            return
        force = time.monotonic() >= deadline
        for pid in children:
            if force or pid not in signalled:
                try:
                    os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
                except ProcessLookupError:
                    pass
                signalled.add(pid)
        # Keep the lock until children really exit; uninterruptible kernel I/O
        # cannot be safely abandoned in favor of starting another experiment.
        time.sleep(0.05)


def acquire_lock():
    # Stable across working directories and repository clones for this OS user.
    path = Path(f"/tmp/p-project-b5-llm-{os.getuid()}.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    handle = os.fdopen(fd, "r+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise RuntimeError("another B5 LLM experiment is running for this OS user") from None
    return handle  # Never unlink a lock file: waiters must share the same inode.


def queue_times(out):
    """Preserve existing snapshots; record actual regular-file mtimes in seconds."""
    destination = out / "queue_times.tsv"
    if os.path.lexists(destination):
        print("[B5] keeping existing queue_times.tsv", flush=True)
        return []
    queue = out / "master" / "queue"
    if not queue.is_dir():
        return ["master/queue is missing; queue_times.tsv was not fabricated"]
    warnings = []
    rows = []
    for entry in sorted(queue.iterdir()):
        try:
            info = entry.lstat()
            if not stat.S_ISREG(info.st_mode):
                continue
            if any(c in entry.name for c in "\t\r\n"):
                warnings.append(f"queue filename cannot be represented as TSV: {entry.name!r}")
                continue
            seconds, nanos = divmod(abs(info.st_mtime_ns), 1_000_000_000)
            timestamp = f"{seconds}.{nanos:09d}".rstrip("0").rstrip(".")
            if info.st_mtime_ns < 0:
                timestamp = "-" + timestamp
            rows.append(f"{entry.name}\t{timestamp}\n")
        except OSError as exc:
            warnings.append(f"cannot stat queue entry {entry.name!r}: {exc}")
    with destination.open("x", encoding="utf-8") as stream:
        stream.write("name\tmtime\n")
        stream.writelines(rows)
    return warnings


def metadata_warnings(out, args, rep):
    try:
        meta = json.loads((out / "run_meta.json").read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            raise ValueError("expected an object")
    except (OSError, UnicodeError, ValueError) as exc:
        return [f"run_meta.json is unavailable or invalid: {exc}"]
    required = ("run_id", "fuzzer", "target", "rep", "commit", "base_fuzzer", "model",
                "methods", "seed_dir", "cores", "duration_sec", "machine", "start_ts", "end_ts")
    warnings = [f"run_meta.json missing field: {key}" for key in required if key not in meta]
    expected = {"run_id": f"{args.target}-{args.fuzzer}-{rep:02d}", "fuzzer": args.fuzzer,
                "target": args.target, "rep": rep, "duration_sec": args.duration_sec}
    for key, value in expected.items():
        if meta.get(key) != value or type(meta.get(key)) is not type(value):
            warnings.append(f"run_meta.json {key} does not match the requested run")
    active = set((args.methods or "m1,m2,m3,m4").split(",")) if args.fuzzer == "smart" else set()
    methods = meta.get("methods")
    if not isinstance(methods, dict) or set(methods) - set(METHODS) or any(
            type(methods.get(m, False) if m == "m5" else methods.get(m)) is not bool
            or methods.get(m, False) != (m in active) for m in METHODS):
        warnings.append("run_meta.json methods do not match the requested configuration (missing m5 means false)")
    try:
        start, end = (datetime.fromisoformat(meta[k].replace('Z', '+00:00')) for k in ('start_ts', 'end_ts'))
        if start.tzinfo is None or end.tzinfo is None or (end - start).total_seconds() < args.duration_sec:
            raise ValueError('incomplete duration')
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        warnings.append('run_meta.json lacks valid completed timestamps spanning the requested duration')
    return warnings


def save_status(path, record):
    # Only called on a sidecar exclusively reserved by this invocation.
    with path.open("w", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def reproducibility(target=None):
    """Record only allowlisted overrides; absence is not a known effective default."""
    keys = ('PROBE_RULE', 'PROBE_QUEUE_SEEDS', 'M2_IMMEDIATE_VERDICT', 'TRIM_TRACE', 'MIN_CALL_INTERVAL_SEC')
    def git(*args):
        result = subprocess.run(['git', *args], cwd=REPO, capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else None
    files = [REPO / 'scripts/run_one.sh']
    if target:
        files.append(REPO / 'scripts/targets' / (target + '.env'))
    digests = {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}
    dirty = git('status', '--porcelain', '--untracked-files=no')
    return {'source_sha256': digests, 'commit': git('rev-parse', 'HEAD'),
            'tracked_worktree_dirty': None if dirty is None else bool(dirty),
            'explicit_parameters': {k: os.environ.get(k) for k in keys},
            'effective_defaults': None,
            'note': 'Environment presence does not prove the producer consumes an override. No inferred defaults.'}


def campaign(args, rep, out, sidecars, launcher):
    out.mkdir()  # Even an existing empty directory belongs to somebody else.
    status_path = sidecars / f"{rep:02d}.json"
    with status_path.open("x", encoding="utf-8"):
        pass
    command = ["bash", str(launcher), args.fuzzer, args.target, str(out), str(args.duration_sec)]
    if args.methods is not None:
        command += ["--methods", args.methods]
    record = {"rep": rep, "status": "running", "command": command,
              "started_at": now(), "ended_at": None, "launcher_exit_code": None,
              "exit_code": None, "warnings": [], "reproducibility": reproducibility(args.target)}
    save_status(status_path, record)
    print(f"[B5] starting {out}", flush=True)
    proc = None
    try:
        with (sidecars / f"{rep:02d}.log").open("x", encoding="utf-8") as log:
            if not STOP_SIGNAL:
                proc = subprocess.Popen(command, cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
                                        start_new_session=True)
                while proc.poll() is None and not STOP_SIGNAL:
                    time.sleep(0.05)
    except OSError as exc:
        record["warnings"].append(f"launcher failed: {exc}")
    finally:
        if proc is not None:
            cleanup(proc)
            record["launcher_exit_code"] = proc.wait()
        for collect in (lambda: queue_times(out), lambda: metadata_warnings(out, args, rep)):
            try:
                record["warnings"].extend(collect())
            except OSError as exc:
                record["warnings"].append(str(exc))
        code = record["launcher_exit_code"]
        record["exit_code"] = 128 + STOP_SIGNAL if STOP_SIGNAL else (code if code is not None and code >= 0 else 1)
        # Missing metadata/queue is not a valid completed evaluation run even
        # when the launcher reports success. Preserve its raw exit code too.
        if not record["exit_code"] and record["warnings"]:
            record["exit_code"] = 1
        record["status"] = "interrupted" if STOP_SIGNAL else ("succeeded" if not record["exit_code"] else "failed")
        record["ended_at"] = now()
        save_status(status_path, record)
    print(f"[B5] {out.name}: {record['status']} (exit {record['exit_code']}, launcher {code})", flush=True)
    for warning in record["warnings"]:
        print(f"[B5] warning: {warning}", file=sys.stderr)
    return record["exit_code"]


def main(argv=None):
    args = arguments(argv)
    lock = None
    supervised = False
    try:
        subreaper()
        supervised = True
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, interrupted)
        launcher = REPO / "scripts" / "run_one.sh"
        if not launcher.is_file():
            raise RuntimeError(f"missing launcher: {launcher}")
        check_method_support(launcher, args)
        target = Path(os.environ.get("TARGETS_DIR", str(REPO / "scripts" / "targets")))
        if not target.is_absolute():
            target = REPO / target
        target = target / f"{args.target}.env"
        if not target.is_file():
            raise RuntimeError(f"missing target configuration: {target}")
        check = subprocess.run(["bash", "-c", PREFLIGHT, "b5-preflight", str(REPO), str(target), args.fuzzer],
                               cwd=REPO, capture_output=True, text=True, timeout=10)
        if check.returncode:
            raise RuntimeError(check.stderr.strip() or "target preflight failed")
        if STOP_SIGNAL:
            return 128 + STOP_SIGNAL
        if args.fuzzer != "afl":
            lock = acquire_lock()
        group = REPO / "results" / args.target / args.fuzzer
        sidecars = group / ".runner"
        # Check the whole batch before running anything, and reserve again
        # atomically per repetition to reject concurrent writers.
        for rep in range(1, args.repeats + 1):
            for path in (group / f"{rep:02d}", sidecars / f"{rep:02d}.json", sidecars / f"{rep:02d}.log"):
                if os.path.lexists(path):
                    raise RuntimeError(f"refusing to overwrite existing output: {path}")
        sidecars.mkdir(parents=True, exist_ok=True)
        failed = False
        for rep in range(1, args.repeats + 1):
            if STOP_SIGNAL:
                break
            code = campaign(args, rep, group / f"{rep:02d}", sidecars, launcher)
            failed = failed or code != 0
            if code == 2:  # Launcher usage/preflight error: later repeats cannot repair it.
                print("[B5] stopping after launcher configuration failure", file=sys.stderr)
                break
        return 128 + STOP_SIGNAL if STOP_SIGNAL else int(failed)
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"[B5] error: {exc}", file=sys.stderr)
        return 128 + STOP_SIGNAL if STOP_SIGNAL else 2
    finally:
        if supervised:
            cleanup(None)
        if lock is not None:
            lock.close()


if __name__ == "__main__":
    sys.exit(main())
