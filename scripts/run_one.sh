#!/bin/bash
# Run one fuzzing campaign and leave its results in <out_dir>
# (project_docs/evaluation_metrics.md 10.2-10.4). The experiment runner (B5)
# calls only this script.
#
#   scripts/run_one.sh <fuzzer> <target> <out_dir> <duration_sec> [--methods m1,m2,...]
#
#   <fuzzer>    afl       AFL++ with CmpLog, no LLM
#               hyllfuzz  AFL++ without CmpLog + the original agent (methods off)
#               smart     AFL++ + agent with the methods given by --methods
#                         (default: all four); CmpLog is on when m1 is on
#   <target>    a file scripts/targets/<target>.env with the target's paths
#   <out_dir>   must not exist or be empty; its last part is the repetition,
#               e.g. results/jq/smart/01 -> run_id jq-smart-01, rep 1
#
# Stops the fuzzer and the agent after <duration_sec> and writes
# <out_dir>/run_meta.json. Exits non-zero on failure and keeps the output.
#
# Environment: AFL_FUZZ (afl-fuzz to run), PYTHON (default python3), TARGETS_DIR
# (default scripts/targets) and the variables of the target file. AFL_SYNC_TIME, AFL_NO_UI, AFL_SKIP_CPUFREQ and
# AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES get defaults for unattended runs.
set -uo pipefail

usage() {
    awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0" >&2
    exit 2
}

[ $# -ge 4 ] || usage
FUZZER="$1"; TARGET="$2"; OUT_DIR="$3"; DURATION="$4"; shift 4
METHODS=""
while [ $# -gt 0 ]; do
    case "$1" in
        --methods) [ $# -ge 2 ] || usage; METHODS="$2"; shift 2 ;;
        --methods=*) METHODS="${1#--methods=}"; shift ;;
        *) echo "unknown option: $1" >&2; usage ;;
    esac
done

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"

case "$FUZZER" in
    afl|hyllfuzz|smart) ;;
    *) echo "fuzzer must be afl, hyllfuzz or smart: $FUZZER" >&2; exit 2 ;;
esac
case "$DURATION" in
    ''|*[!0-9]*) echo "duration_sec must be a positive integer: $DURATION" >&2; exit 2 ;;
esac
[ "$DURATION" -gt 0 ] || { echo "duration_sec must be positive" >&2; exit 2; }

TARGET_FILE="${TARGETS_DIR:-$REPO_ROOT/scripts/targets}/$TARGET.env"
[ -f "$TARGET_FILE" ] || { echo "no target file: $TARGET_FILE" >&2; exit 2; }
# shellcheck source=/dev/null
. "$TARGET_FILE"
AFL_FUZZ="${AFL_FUZZ:-$HYLLFUZZ_DIR/aflpp/AFLplusplus/afl-fuzz}"

# methods and CmpLog per group (evaluation_metrics.md section 2)
M1=false; M2=false; M3=false; M4=false
case "$FUZZER" in
    afl)      CMPLOG=true;  [ -z "$METHODS" ] || { echo "--methods is only for smart" >&2; exit 2; } ;;
    hyllfuzz) CMPLOG=false; [ -z "$METHODS" ] || { echo "--methods is only for smart" >&2; exit 2; } ;;
    smart)
        METHODS="${METHODS:-m1,m2,m3,m4}"
        IFS=',' read -r -a method_list <<< "$METHODS"
        for m in "${method_list[@]}"; do
            case "$m" in
                m1) M1=true ;; m2) M2=true ;; m3) M3=true ;; m4) M4=true ;;
                *) echo "unknown method: $m (use m1..m4)" >&2; exit 2 ;;
            esac
        done
        CMPLOG=$M1 ;;
esac

# every input must exist before anything starts
missing=0
need() { [ -e "$2" ] || { echo "missing $1: $2" >&2; missing=1; }; }
need "afl-fuzz" "$AFL_FUZZ"
need "AFL build" "$TARGET_AFL_BIN"
need "seed dir" "$TARGET_SEEDS"
[ "$CMPLOG" = true ] && need "CmpLog build" "$TARGET_CMPLOG_BIN"
if [ "$FUZZER" != afl ]; then
    need "AutoTrace build" "$TARGET_AUTOTRACE_BIN"
    need "source dir" "$TARGET_SRC_DIR"
    need "run.py" "$HYLLFUZZ_DIR/run.py"
fi
[ $missing -eq 0 ] || exit 2

if [ -e "$OUT_DIR" ] && [ -n "$(ls -A "$OUT_DIR" 2>/dev/null)" ]; then
    echo "out_dir is not empty: $OUT_DIR" >&2
    exit 2
fi
mkdir -p "$OUT_DIR" || exit 2
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

REP_NAME="$(basename "$OUT_DIR")"
RUN_ID="$TARGET-$FUZZER-$REP_NAME"

export AFL_SYNC_TIME="${AFL_SYNC_TIME:-1}"
export AFL_NO_UI="${AFL_NO_UI:-1}"
export AFL_SKIP_CPUFREQ="${AFL_SKIP_CPUFREQ:-1}"
export AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES="${AFL_I_DONT_CARE_ABOUT_MISSING_CRASHES:-1}"
# read by the agent once the methods are implemented
export SMART_METHODS="$( [ "$FUZZER" = smart ] && echo "$METHODS" || echo "" )"

cmd=("$PYTHON" "$HYLLFUZZ_DIR/run.py"
     -i "$TARGET_SEEDS" -o "$OUT_DIR" -n "$TARGET_NAME"
     -s "$TARGET_AFL_BIN" -f "$AFL_FUZZ" -a "$HYLLFUZZ_DIR/agent/"
     --run_id "$RUN_ID")
[ -n "$TARGET_ARGS" ] && cmd+=("--args=$TARGET_ARGS")
[ "$CMPLOG" = true ] && cmd+=(--cmplog_binary "$TARGET_CMPLOG_BIN")
if [ "$FUZZER" = afl ]; then
    cmd+=(--no_agent)
else
    cmd+=(-b "$TARGET_AUTOTRACE_BIN" -c "$TARGET_SRC_DIR")
fi

START_EPOCH=$(date +%s)
echo "[run_one] $RUN_ID: ${cmd[*]}" >&2
# own process group, so the fuzzer and the agent can be stopped together
set -m
"${cmd[@]}" > "$OUT_DIR/run_one.log" 2>&1 &
RUN_PID=$!
set +m

status=0
deadline=$((START_EPOCH + DURATION))
while kill -0 "$RUN_PID" 2>/dev/null; do
    [ "$(date +%s)" -ge "$deadline" ] && break
    sleep 1
done

if kill -0 "$RUN_PID" 2>/dev/null; then
    # time is up: run.py stops afl-fuzz and the agent on SIGTERM; the agent
    # records calls still waiting for a result as unsolved
    kill -TERM "$RUN_PID" 2>/dev/null
    for _ in $(seq 1 30); do
        kill -0 "$RUN_PID" 2>/dev/null || break
        sleep 1
    done
    if kill -0 "$RUN_PID" 2>/dev/null; then
        echo "[run_one] did not stop within 30 s, killing the process group" >&2
        kill -KILL -- "-$RUN_PID" 2>/dev/null
    fi
    wait "$RUN_PID" 2>/dev/null
else
    wait "$RUN_PID"
    code=$?
    echo "[run_one] stopped after $(( $(date +%s) - START_EPOCH )) s of $DURATION s (exit $code); see run_one.log" >&2
    status=1
fi
# stray children (e.g. the agent's AutoTrace runs) of the group
kill -TERM -- "-$RUN_PID" 2>/dev/null
END_EPOCH=$(date +%s)

if [ ! -f "$OUT_DIR/master/fuzzer_stats" ]; then
    echo "[run_one] no master/fuzzer_stats: the fuzzer did not start (see run_one.log)" >&2
    status=1
fi

"$PYTHON" - "$OUT_DIR" "$RUN_ID" "$TARGET" "$FUZZER" "$REP_NAME" "$REPO_ROOT" \
    "$CMPLOG" "$M1" "$M2" "$M3" "$M4" "$TARGET_SEEDS" "$TARGET_SEEDS_SOURCE" \
    "$DURATION" "$START_EPOCH" "$END_EPOCH" "$HYLLFUZZ_DIR" <<'PY' || status=1
import datetime, json, os, platform, subprocess, sys

(out_dir, run_id, target, fuzzer, rep_name, repo_root, cmplog, m1, m2, m3, m4,
 seeds, seeds_source, duration, start, end, hyllfuzz_dir) = sys.argv[1:]

def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""

commit = run("git", "-C", repo_root, "rev-parse", "HEAD") or None
if commit and run("git", "-C", repo_root, "status", "--porcelain", "--untracked-files=no"):
    commit += "-dirty"

stats = {}
try:
    with open(os.path.join(out_dir, "master", "fuzzer_stats"), errors="replace") as f:
        for line in f:
            k, sep, v = line.partition(":")
            if sep:
                stats[k.strip()] = v.strip()
except OSError:
    pass
version = stats.get("afl_version")
base = None if not version else (
    "AFL++ " + version.lstrip("+") if version.startswith("++") else "AFL " + version)

model = None
if fuzzer != "afl":
    try:
        with open(os.path.join(out_dir, "agent", "llm_calls.jsonl"), errors="replace") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("decision") == "call" and rec.get("model"):
                    model = rec["model"]
                    break
    except OSError:
        pass
    if model is None:  # no call was made: the configured model alias
        sys.path.insert(0, os.path.join(hyllfuzz_dir, "agent"))
        try:
            import globals as agent_globals
            model = getattr(agent_globals, "llm_model", None)
        except Exception:
            pass

def cpu():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return run("sysctl", "-n", "machdep.cpu.brand_string") or platform.processor()

def memory():
    try:
        with open("/proc/meminfo") as f:
            kb = int(f.readline().split()[1])
            return f"{kb // 1024 // 1024} GiB"
    except (OSError, ValueError, IndexError):
        b = run("sysctl", "-n", "hw.memsize")
        return f"{int(b) // 1024 ** 3} GiB" if b.isdigit() else "unknown"

def iso(ts):
    return datetime.datetime.fromtimestamp(int(ts)).astimezone().isoformat()

meta = {
    "run_id": run_id, "target": target, "fuzzer": fuzzer,
    "rep": int(rep_name) if rep_name.isdigit() else None,
    "commit": commit, "base_fuzzer": base, "cmplog": cmplog == "true", "model": model,
    "methods": {"m1": m1 == "true", "m2": m2 == "true", "m3": m3 == "true", "m4": m4 == "true"},
    "seed_dir": f"{seeds} ({seeds_source})", "duration_sec": int(duration), "cores": 1,
    "start_ts": iso(start), "end_ts": iso(end),
    "machine": f"{cpu()}, {memory()}, {platform.system()} {platform.release()} {platform.machine()}",
}
with open(os.path.join(out_dir, "run_meta.json"), "w") as f:
    json.dump(meta, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY

exit $status
