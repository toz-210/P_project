"""B4: replay complete queues in an isolated GCC coverage build."""

import argparse
from contextlib import nullcontext
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.log_reader import unique_object
from eval.run_data import execution_status


class MeasurementError(Exception):
    """The inputs or measurement cannot establish a reliable P1 value."""


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            raise ValueError("expected an object")
        json.dumps(value, allow_nan=False)
        return value
    except (OSError, ValueError, UnicodeError) as exc:
        raise MeasurementError(f"{path}: invalid or missing JSON: {exc}") from exc


def epoch(value):
    if not isinstance(value, str):
        raise MeasurementError("run_meta.json: start/end timestamp must be ISO-8601 text")
    try:
        match = re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.(\d+))?(?:Z|[+-]\d\d:\d\d)", value)
        if match is None:
            raise ValueError("expected an ISO-8601 timestamp with timezone")
        date = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if date.tzinfo is None:
            raise ValueError("timezone required")
        delta = date.astimezone(timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
        fraction = Decimal("0." + match[1]) if match[1] else Decimal(0)
        return Decimal(delta.days * 86400 + delta.seconds) + fraction
    except (ValueError, OverflowError) as exc:
        raise MeasurementError(f"run_meta.json: invalid timestamp {value!r}: {exc}") from exc


def final_inventory(out, meta, files):
    """Cross-check the complete AFL inventory independently of its timestamps."""
    if not files:
        raise MeasurementError("empty final queue")
    stats = out / "master/fuzzer_stats"
    if stats.is_symlink() or not stats.is_file():
        raise MeasurementError("untimed final queue requires fuzzer_stats")
    fields = {}
    for line in stats.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(":")
        if key.strip() in ("paths_total", "start_time", "last_update"):
            if key.strip() in fields or not value.strip().isdigit():
                raise MeasurementError("ambiguous fuzzer_stats inventory")
            fields[key.strip()] = int(value)
    if fields.get("paths_total") != len(files):
        raise MeasurementError("paths_total does not match the final queue")
    if not epoch(meta["start_ts"]) <= fields.get("start_time", -1) <= fields.get("last_update", -1) <= epoch(meta["end_ts"]):
        raise MeasurementError("fuzzer_stats timestamps do not match the run")
    result = []
    for i, name in enumerate(sorted(files)):
        if not name.startswith(f"id:{i:06d},"):
            raise MeasurementError("expected contiguous unique AFL queue IDs")
        result.append((None, name, files[name]))
    return meta, result


def load_queue(out, final_only=False):
    """Never substitute the filesystem clock for an absent seed observation."""
    if (out / "run_meta.json").is_symlink():
        raise MeasurementError("unsafe run metadata")
    meta = read_json(out / "run_meta.json")
    start = epoch(meta.get("start_ts"))
    end = epoch(meta["end_ts"]) if meta.get("end_ts") is not None else None
    if end is not None and end < start:
        raise MeasurementError("run_meta.json: end_ts precedes start_ts")
    if final_only:
        if not all(isinstance(meta.get(k), str) and meta[k] for k in ("run_id", "target", "fuzzer")):
            raise MeasurementError("missing final run identity")
        if out.parent.name in ("smart", "afl", "hyllfuzz") and (
                out.parent.parent.name != meta["target"] or out.parent.name != meta["fuzzer"]
                or meta["run_id"] != f"{meta['target']}-{meta['fuzzer']}-{out.name}"):
            raise MeasurementError("final run identity does not match its directory")
        if out.name.isdigit() and "rep" in meta and (
                type(meta["rep"]) is not int or meta["rep"] != int(out.name)):
            raise MeasurementError("final run repetition mismatch")
        if execution_status(out, meta, [])[0] != "completed":
            raise MeasurementError("final coverage requires a completed run")
    queue = out / "master" / "queue"
    if queue.is_symlink() or queue.parent.is_symlink():
        raise MeasurementError("unsafe queue directory")
    if not queue.is_dir():
        raise MeasurementError(f"missing queue directory: {queue}")
    files = {}
    for path in queue.iterdir():
        if path.is_symlink():
            raise MeasurementError(f"queue symlink is not a regular input: {path.name}")
        if path.is_file():
            files[path.name] = path
        elif path.name != ".state" or not path.is_dir():
            raise MeasurementError(f"unexpected queue entry: {path.name}")
    snapshot = out / "queue_times.tsv"
    if snapshot.is_symlink() or (snapshot.exists() and not snapshot.is_file()):
        raise MeasurementError("unsafe queue timestamp snapshot")
    if final_only and not snapshot.exists():
        return final_inventory(out, meta, files)
    errors, seeds, names = [], [], set()
    untimed = False
    try:
        with (out / "queue_times.tsv").open(encoding="utf-8", newline="") as stream:
            rows = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
            if next(rows, None) != ["name", "mtime"]:
                raise MeasurementError("queue_times.tsv: expected header name<TAB>mtime")
            for line, row in enumerate(rows, 2):
                if len(row) != 2:
                    errors.append(f"queue_times.tsv:{line}: expected two columns")
                    continue
                name, stamp = row
                if not name or Path(name).name != name or name in (".", ".."):
                    errors.append(f"queue_times.tsv:{line}: invalid filename")
                    continue
                if name in names:
                    errors.append(f"queue_times.tsv:{line}: duplicate filename {name!r}")
                names.add(name)
                if name not in files:
                    errors.append(f"queue_times.tsv:{line}: missing queue file {name!r}")
                    continue
                try:
                    when = Decimal(stamp)
                    if not when.is_finite() or when < 0:
                        raise InvalidOperation
                    if when < start or (end is not None and when > end):
                        raise ValueError("mtime outside recorded run interval")
                except (InvalidOperation, ValueError) as exc:
                    if final_only:
                        untimed = True
                    else:
                        errors.append(f"queue_times.tsv:{line}: invalid timestamp {stamp!r} {exc}")
                    continue
                seeds.append((when - start, name, files[name]))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise MeasurementError(f"queue_times.tsv: {exc}") from exc
    for name in sorted(files.keys() - names):
        errors.append(f"queue file has no timestamp: {name!r}")
    if errors:
        raise MeasurementError("\n".join(errors))
    if untimed:
        return final_inventory(out, meta, files)
    if final_only and (out / "master/fuzzer_stats").exists():
        final_inventory(out, meta, files)
    if not seeds:
        raise MeasurementError("queue has no timestamped seeds; no coverage measurement is possible")
    return meta, sorted(seeds, key=lambda seed: (seed[0], seed[1]))


def summary_counts(path):
    report = read_json(path)
    covered, total = report.get("branch_covered"), report.get("branch_total")
    if (not isinstance(report.get("gcovr/summary_format_version"), str)
            or not report["gcovr/summary_format_version"]
            or type(covered) is not int or type(total) is not int
            or not 0 <= covered <= total or total <= 0):
        raise MeasurementError(f"{path.name}: invalid gcovr branch counts/summary version")
    percent = report.get("branch_percent")
    if (type(percent) not in (int, float) or not math.isfinite(percent)
            or abs(percent - 100 * covered / total) > 0.11):
        raise MeasurementError(f"{path.name}: invalid or inconsistent branch_percent")
    return covered, total


def executable(value):
    resolved = shutil.which(value)
    if resolved is None or not Path(resolved).is_file():
        raise MeasurementError(f"missing or non-executable program: {value}")
    return str(Path(resolved).absolute())


def run(command, cwd, env, log, timeout, discard_stdout=False, stdin_path=None):
    """The PID namespace kills detached children as well when bwrap exits."""
    proc = None
    source = stdin_path.open("rb") if stdin_path is not None else nullcontext(subprocess.DEVNULL)
    with source as input_stream, log.open("wb") as stream:
        try:
            proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=input_stream,
                                    stdout=subprocess.DEVNULL if discard_stdout else stream,
                                    stderr=stream, start_new_session=True)
            try:
                return proc.wait(timeout=timeout), False
            except subprocess.TimeoutExpired:
                return None, True
        finally:
            if proc is not None:
                # Also close a namespace on interruption or abnormal wrapper exit.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()


class Sandbox:
    """A private build at its original absolute path; originals stay read-only."""

    def __init__(self, build, work, bwrap):
        self.build, self.work, self.bwrap = build, work, bwrap
        self.clone = work / "build"
        # Internal libtool links are common. Dereference them into independent
        # files, but never silently import an external tree or follow a loop.
        for directory, dirs, files in os.walk(build, followlinks=False):
            for name in dirs + files:
                path = Path(directory) / name
                if path.is_symlink():
                    resolved = path.resolve(strict=True)
                    if not resolved.is_relative_to(build):
                        raise MeasurementError(f"build has an external symlink: {path}")
                    if resolved.is_dir():
                        raise MeasurementError(f"build directory symlinks are unsupported: {path}")
        shutil.copytree(build, self.clone, symlinks=False,
                        ignore=shutil.ignore_patterns("*.gcda", "*.gcov", "*.gcov.json.gz", ".git"))
        self.notes = {p.relative_to(self.clone).with_suffix(".gcda") for p in self.clone.rglob("*.gcno")}
        if not self.notes:
            raise MeasurementError("gcov build contains no .gcno files")
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GCOV_")}
        self.env.update(TMPDIR=str(work), PYTHONDONTWRITEBYTECODE="1", GCOV_EXIT_AT_ERROR="1")
        (work / "gcovr.cfg").write_text("", encoding="utf-8")

    def command(self, command):
        return [self.bwrap, "--ro-bind", "/", "/", "--bind", str(self.work), str(self.work),
                "--bind", str(self.clone), str(self.build), "--dev", "/dev", "--proc", "/proc",
                "--unshare-pid", "--unshare-net", "--die-with-parent", "--new-session",
                "--chdir", str(self.build), "--", *command]

    def check(self, log):
        # No unconfined fallback, even for a tool whose GCOV_PREFIX is ignored.
        code, timeout = run(self.command(["/bin/true"]), self.work, self.env, log, 10)
        if code != 0 or timeout:
            raise MeasurementError(f"cannot establish read-only build isolation; see {log}")

    def profiles(self):
        result = {}
        for path in self.clone.rglob("*.gcda"):
            relative = path.relative_to(self.clone)
            if relative not in self.notes or path.is_symlink() or not path.is_file():
                raise MeasurementError(f"unmatched or unsafe gcda file: {relative}")
            info = path.stat()
            result[str(relative)] = (info.st_mtime_ns, info.st_ctime_ns, info.st_size, digest(path))
        return result

    def report(self, args, destination, log):
        temporary = self.work / destination.name
        command = [args.gcovr, "--config", str(self.work / "gcovr.cfg"), "--root", str(self.build),
                   "--object-directory", str(self.build), "--gcov-executable", args.gcov,
                   "--json-summary", str(temporary), str(self.build)]
        code, timeout = run(self.command(command), self.work, self.env, log, args.gcovr_timeout_sec)
        if temporary.exists():
            shutil.copyfile(temporary, destination)
        if code != 0 or timeout:
            raise MeasurementError(f"gcovr failed (exit {code}, timeout {timeout}); see {log}")
        return summary_counts(destination)


def measure(args, out, build, destination, meta, seeds, manifest):
    temp_root = Path(tempfile.gettempdir()).resolve()
    if temp_root.is_relative_to(build) or temp_root.is_relative_to(out):
        raise MeasurementError("TMPDIR must be outside the experiment and original build")
    reports = destination / "reports"
    logs = destination / "logs"
    reports.mkdir()
    logs.mkdir()
    partial = destination / "coverage.partial.csv"
    with tempfile.TemporaryDirectory(prefix="b4-coverage-") as temporary:
        work = Path(temporary).resolve()
        if work.is_relative_to(build) or work.is_relative_to(out):
            raise MeasurementError("temporary workspace must be outside input directories; change TMPDIR")
        sandbox = Sandbox(build, work, args.bwrap)
        sandbox.check(logs / "isolation.log")
        manifest["tool_versions"] = {}
        for name, tool in (("gcovr", args.gcovr), ("gcov", args.gcov)):
            log = logs / f"{name}-version.log"
            code, timed_out = run(sandbox.command([tool, "--version"]), work, sandbox.env, log, 10)
            if code != 0 or timed_out:
                raise MeasurementError(f"cannot identify {name} version; see {log}")
            manifest["tool_versions"][name] = log.read_text(errors="replace").strip()
            if not manifest["tool_versions"][name]:
                raise MeasurementError(f"empty {name} version output")
        manifest["isolation"] = "read-only root, private build bind mount; no existing gcda copied"
        manifest["gcno_sha256"] = {str(p.relative_to(sandbox.clone)): digest(p)
                                     for p in sorted(sandbox.clone.rglob("*.gcno"))}
        if not manifest["gcno_sha256"]:
            raise MeasurementError("missing instrumented notes in isolated build")
        baseline = sandbox.report(args, reports / "baseline.json", logs / "baseline.log")
        if baseline[0] != 0 or sandbox.profiles():
            raise MeasurementError("isolated baseline is not empty; possible profile contamination")
        manifest["baseline_branch_total"] = baseline[1]
        previous = baseline
        last_sample = None
        reliable = True
        with partial.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["elapsed_sec", "branch_covered", "branch_total", "branch_percent",
                             "seeds_processed", "seeds_with_data", "reliable", "is_final"])
            measured = 0
            for index, (elapsed, name, source) in enumerate(seeds, 1):
                # Replay a private copy, never hand the target a writable original.
                seed = work / "seed"
                shutil.copyfile(source, seed)
                original_hash = digest(source)
                if digest(seed) != original_hash:
                    raise MeasurementError(f"queue file changed while copying: {name}")
                before = sandbox.profiles()
                error_file = work / f"gcov-error-{index}.log"
                env = dict(sandbox.env, GCOV_ERROR_FILE=str(error_file))
                command = [args.binary, *(arg.replace("@@", str(seed)) for arg in args.target_args)]
                code, timed_out = run(sandbox.command(command), work, env,
                                      logs / f"seed-{index:06d}.log", args.timeout_sec, True,
                                      stdin_path=seed if not args.target_args else None)
                try:
                    after = sandbox.profiles()
                except MeasurementError as exc:
                    manifest["seeds"].append({"name": name, "elapsed_sec": str(elapsed) if elapsed is not None else None,
                        "returncode": code, "timeout": timed_out, "accepted": False,
                        "warnings": [str(exc)]})
                    raise
                changed = [key for key in after if after[key] != before.get(key)]
                gcov_error = error_file.read_text(errors="replace") if error_file.exists() else ""
                warnings = []
                # bwrap translates target signal death into 128 + signal.
                accepted = bool(changed) and not timed_out and code is not None and 0 <= code < 128 and not gcov_error
                if not changed:
                    warnings.append("no updated gcda data; coverage contribution is unknown")
                if timed_out or code is None or code < 0 or code >= 128:
                    warnings.append("timeout or signal termination; gcov flush may be incomplete")
                elif code != 0:
                    warnings.append(f"target exited {code}; flushed data retained")
                if gcov_error:
                    warnings.append(f"gcov runtime error: {gcov_error.strip()}")
                if not accepted:
                    reliable = False
                else:
                    measured += 1
                manifest["seeds"].append({"name": name, "elapsed_sec": str(elapsed) if elapsed is not None else None, "sha256": original_hash,
                    "returncode": code, "timeout": timed_out, "updated_gcda": changed,
                    "accepted": accepted, "warnings": warnings})
                for warning in warnings:
                    print(f"[B4] warning: {name}: {warning}", file=sys.stderr)
                final = index == len(seeds)
                if args.final_only and not final:
                    continue
                if elapsed is None:
                    # The single CSV checkpoint denotes the recorded run end, never seed creation.
                    elapsed = epoch(meta["end_ts"]) - epoch(meta["start_ts"])
                group_done = final or seeds[index][0] != elapsed
                due = last_sample is None or elapsed - last_sample >= args.interval_sec
                if not group_done or not (final or (due and not args.final_only)):
                    continue
                report = reports / f"sample-{index:06d}.json"
                try:
                    covered, total = sandbox.report(args, report, logs / f"gcovr-{index:06d}.log")
                    if total != previous[1] or covered < previous[0]:
                        raise MeasurementError(f"coverage decreased or denominator changed: {previous} -> {(covered, total)}; possible build/profile/filter inconsistency")
                except MeasurementError as exc:
                    manifest["errors"].append(str(exc))
                    reliable = False
                    break
                if measured:
                    writer.writerow([str(elapsed), covered, total, f"{100 * covered / total:.9f}",
                                     index, measured, str(reliable).lower(), str(final).lower()])
                    stream.flush()
                previous, last_sample = (covered, total), elapsed
                if measured:
                    print(f"[B4] {elapsed}s: {covered}/{total} branches; {index} seeds; reliable={reliable}", flush=True)
                if final and reliable:
                    if args.final_only:
                        if digest(Path(args.binary)) != manifest["binary_sha256"] or any(
                                digest(sandbox.clone / name) != expected
                                for name, expected in manifest["gcno_sha256"].items()):
                            raise MeasurementError("instrumented binary or notes changed during measurement")
                        current, inventory = load_queue(out, final_only=True)
                        if current != meta or inventory != seeds or any(
                                digest(path) != item["sha256"]
                                for (_, _, path), item in zip(inventory, manifest["seeds"])):
                            raise MeasurementError("final inventory changed during measurement")
                    # Preserve gcovr's actual JSON, including its format/version.
                    shutil.copyfile(report, destination / "gcovr-summary.json")
        if reliable:
            partial.rename(destination / "coverage.csv")
            manifest["status"] = "complete"
        else:
            manifest["status"] = "incomplete"
            manifest["errors"].append("P1 is incomplete; inspect seed diagnostics and partial samples")


def positive(value):
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("must be a finite positive number")
    return parsed


def options(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("gcov_build_dir", type=Path)
    parser.add_argument("--binary", help="instrumented binary (jq default: /subjects/bins/gcovr/jq)")
    parser.add_argument("--args", default=None, help="quoted target arguments; @@ is a queue input")
    parser.add_argument("--output-dir", type=Path, help="new analysis directory; default: <out>-coverage")
    parser.add_argument("--final-only", action="store_true", help="Report only the final cumulative measurement")
    parser.add_argument("--source-revision", help="Operator-reported source revision of the instrumented build")
    parser.add_argument("--interval-sec", default="0", help="minimum elapsed seconds between samples; always sample final")
    parser.add_argument("--timeout-sec", type=positive, default=10.0)
    parser.add_argument("--gcovr-timeout-sec", type=positive, default=120.0)
    parser.add_argument("--gcovr", default="gcovr")
    parser.add_argument("--gcov", default="gcov", help="gcov executable matching the compiler")
    parser.add_argument("--target-config", type=Path, help="B4 JSON profile: target, binary, args; CLI overrides profile")
    args = parser.parse_args(argv)
    if args.target_config:
        try:
            profile = json.loads(args.target_config.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
            if not isinstance(profile, dict) or not isinstance(profile.get("target"), str):
                raise ValueError("profile requires target")
            if "binary" in profile and (not isinstance(profile["binary"], str) or not profile["binary"]):
                raise ValueError("profile binary must be a nonempty string")
            args.profile_target = profile["target"]
            if args.binary is None:
                args.binary = profile.get("binary")
            if args.args is None:
                args.args = profile.get("args")
            if args.args is not None and not isinstance(args.args, str):
                raise ValueError("profile args must be a string")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    try:
        args.interval_sec = Decimal(args.interval_sec)
        if not args.interval_sec.is_finite() or args.interval_sec < 0:
            raise ValueError
        args.target_args = shlex.split(args.args) if args.args is not None else None
        if args.target_args is not None and not any("@@" in arg for arg in args.target_args):
            raise ValueError
    except (InvalidOperation, ValueError):
        parser.error("interval must be finite/nonnegative; --args must be shell-quoted text containing @@")
    return args


def target_arguments(args, meta):
    """An empty argument vector selects stdin only for the calc profile."""
    target = meta.get("target")
    if getattr(args, "profile_target", target) != target:
        raise MeasurementError("Target profile does not match run metadata")
    if target == "calc":
        if args.target_args is not None:
            raise MeasurementError("calc uses standard input, not file arguments")
        return []
    if args.target_args is not None:
        return args.target_args
    defaults = {"jq": [".", "@@"], "mujs": ["@@"]}
    if target not in defaults:
        raise MeasurementError("--args is required for this target")
    return defaults[target]


def main(argv=None):
    args = options(argv)
    destination = None
    manifest = {"status": "failed", "errors": [], "seeds": []}
    interrupted = 0

    def stop(signum, _frame):
        nonlocal interrupted
        interrupted = signum
        raise KeyboardInterrupt

    try:
        out, build = args.out.resolve(strict=True), args.gcov_build_dir.resolve(strict=True)
        meta, seeds = load_queue(out, final_only=args.final_only)
        args.target_args = target_arguments(args, meta)
        if not build.is_dir() or not any(build.rglob("*.gcno")):
            raise MeasurementError("gcov build is missing or contains no .gcno files")
        if args.binary is None:
            if meta.get("target") != "jq":
                raise MeasurementError("--binary is required for targets other than jq")
            args.binary = "/subjects/bins/gcovr/jq"
        args.binary, args.gcovr, args.gcov = map(executable, (args.binary, args.gcovr, args.gcov))
        args.bwrap = executable("bwrap")
        if sys.platform != "linux":
            raise MeasurementError("read-only build isolation requires Linux and bubblewrap")
        candidate = (args.output_dir or out.with_name(out.name + "-coverage")).absolute()
        resolved = candidate.resolve()
        if resolved.is_relative_to(out) or resolved.is_relative_to(build):
            raise MeasurementError("output directory must be outside the experiment and original build")
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.mkdir()  # Refuse even existing empty directories/symlinks.
        destination = candidate.resolve()
        manifest.update({"run_id": meta.get("run_id"), "out": str(out), "build": str(build),
                         "final_only": args.final_only, "source_revision": args.source_revision,
                         "timeout_sec": args.timeout_sec, "gcovr_timeout_sec": args.gcovr_timeout_sec,
                         "binary": args.binary, "binary_sha256": digest(Path(args.binary)),
                         "target_args": args.target_args, "interval_sec": str(args.interval_sec),
                         "gcovr": args.gcovr, "gcov": args.gcov,
                         "original_gcda_ignored": len(list(build.rglob("*.gcda"))),
                         "start_ts": meta["start_ts"], "timestamp_source": ("B5 queue_times.tsv mtimes"
                         if seeds[0][0] is not None else "Final checkpoint at run end only, seed times unavailable"),
                         "queue_times_sha256": digest(out / "queue_times.tsv") if (out / "queue_times.tsv").exists() else None})
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, stop)
        measure(args, out, build, destination, meta, seeds, manifest)
    except KeyboardInterrupt:
        manifest["status"] = "interrupted"
        manifest["errors"].append("measurement interrupted; no reliable final result")
    except (MeasurementError, OSError, ValueError) as exc:
        manifest["errors"].append(str(exc))
    finally:
        if destination is not None:
            try:
                (destination / "measurement.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            except OSError as exc:
                manifest["status"] = "failed"
                manifest["errors"].append(f"cannot write diagnostics: {exc}")
        for error in manifest["errors"]:
            print(f"[B4] error: {error}", file=sys.stderr)
    if interrupted:
        return 128 + interrupted
    if manifest["status"] == "complete":
        print(f"[B4] complete: {destination / 'coverage.csv'}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
