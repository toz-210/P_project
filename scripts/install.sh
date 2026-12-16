#!/usr/bin/env bash
#
# One-command setup for the Smart Fuzzer artifact on a clean Ubuntu 22.04
# (x86-64) host, including Windows via WSL2 Ubuntu 22.04. It installs system
# packages, builds AFL + the AutoBug/AutoTrace engine, builds one subject (jq
# by default), runs the unit tests, and does a short smoke run. It is
# idempotent: re-running skips work that is already done.
#
# The fuzzer (afl/hyllfuzz/smart) is Linux x86-64 only, because AutoTrace
# relies on e9patch and readelf. It does NOT run natively on macOS or ARM.
# The evaluation/dashboard side is pure Python 3 (standard library only) and
# runs anywhere; see "eval" and "dashboard" below.
#
# Usage (from the repository root):
#   scripts/install.sh                 # full setup with jq, ~5-10 min + build
#   scripts/install.sh --skip-apt      # skip the apt step (no sudo)
#   scripts/install.sh --target mujs   # build MuJS instead of jq
#   scripts/install.sh --gcovr         # also build the gcov subject (for P1)
#   scripts/install.sh --smoke-seconds 60
#   scripts/install.sh --no-smoke      # stop after tests
#
set -euo pipefail

# ---- options ---------------------------------------------------------------
TARGET="jq"
DO_APT=1
DO_BUILD=1
DO_SUBJECT=1
DO_TESTS=1
DO_SMOKE=1
DO_GCOVR=0
SMOKE_SECONDS=300
SUBJECTS_DIR="${SUBJECTS_DIR:-/subjects}"

while [ $# -gt 0 ]; do
  case "$1" in
    --target) TARGET="$2"; shift 2 ;;
    --subjects-dir) SUBJECTS_DIR="$2"; shift 2 ;;
    --smoke-seconds) SMOKE_SECONDS="$2"; shift 2 ;;
    --skip-apt|--no-apt) DO_APT=0; shift ;;
    --skip-build) DO_BUILD=0; shift ;;
    --skip-subject) DO_SUBJECT=0; shift ;;
    --skip-tests|--no-tests) DO_TESTS=0; shift ;;
    --no-smoke|--skip-smoke) DO_SMOKE=0; shift ;;
    --gcovr) DO_GCOVR=1; shift ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m    ok: %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ---- 0. platform check -----------------------------------------------------
step "0. Checking platform (Linux x86-64 required for the fuzzer)"
OS="$(uname -s)"; ARCH="$(uname -m)"
echo "    OS=$OS ARCH=$ARCH"
[ "$OS" = "Linux" ] || die "The fuzzer needs Linux. On Windows use WSL2 Ubuntu 22.04. On macOS the fuzzer cannot run; use eval/dashboard only."
case "$ARCH" in x86_64|amd64) ;; *) die "AutoTrace/e9patch need x86-64. This host is $ARCH." ;; esac
case "$REPO_ROOT" in /mnt/[a-z]/*) echo "    WARNING: repo is under /mnt (Windows drive). AFL will be very slow; move it under ~/ in WSL." ;; esac
ok "platform looks good"

# ---- 1. system packages ----------------------------------------------------
if [ "$DO_APT" = 1 ]; then
  step "1. Installing system packages (sudo apt-get)"
  sudo apt-get update
  sudo apt-get install -y \
    build-essential wget curl git autoconf automake libtool pkg-config cmake \
    zlib1g-dev libssl-dev libreadline-dev python3 python3-pip ca-certificates \
    liblzma-dev libicu-dev bison flex texinfo libedit-dev gcovr \
    clang-12 llvm-12 llvm-12-dev xxd unzip bubblewrap
  sudo ln -sf /usr/bin/clang-12 /usr/bin/clang
  sudo ln -sf /usr/bin/clang++-12 /usr/bin/clang++
  ok "packages installed"
else
  step "1. Skipping apt (--skip-apt)"
fi
export LLVM_CONFIG="${LLVM_CONFIG:-/usr/bin/llvm-config-12}"
command -v "$LLVM_CONFIG" >/dev/null 2>&1 || LLVM_CONFIG="$(command -v llvm-config-12 || command -v llvm-config || true)"
[ -n "$LLVM_CONFIG" ] || die "llvm-config not found; run without --skip-apt or install llvm-12."
export LLVM_CONFIG
echo "    LLVM_CONFIG=$LLVM_CONFIG"

# ---- 2. build AFL + AutoBug ------------------------------------------------
if [ "$DO_BUILD" = 1 ]; then
  step "2. Building AFL, llvm_mode, and AutoBug/AutoTrace"
  cd "$REPO_ROOT/hyllfuzz"
  [ -x afl-fuzz ] || make
  [ -x afl-clang-fast ] || make -C llvm_mode
  if [ ! -x agent/AutoBug/autobug ] || [ ! -x agent/AutoBug/AutoTrace ]; then
    ( cd agent/AutoBug && ./build.sh )
  fi
  [ -x afl-fuzz ] && [ -x afl-clang-fast ] && [ -x agent/AutoBug/autobug ] && [ -x agent/AutoBug/AutoTrace ] \
    || die "build incomplete (missing one of afl-fuzz, afl-clang-fast, autobug, AutoTrace)"
  ok "fuzzer and engine built"
  cd "$REPO_ROOT"
else
  step "2. Skipping fuzzer build (--skip-build)"
fi

# ---- 3. build the subject (jq by default) ---------------------------------
AFLCC="$REPO_ROOT/hyllfuzz/afl-clang-fast"
AFLCXX="$REPO_ROOT/hyllfuzz/afl-clang-fast++"
ensure_subjects_dir() {
  [ -d "$SUBJECTS_DIR" ] && [ -w "$SUBJECTS_DIR" ] && return 0
  mkdir -p "$SUBJECTS_DIR" 2>/dev/null && return 0
  echo "    creating $SUBJECTS_DIR (needs sudo)"
  sudo mkdir -p "$SUBJECTS_DIR" && sudo chown "$USER" "$SUBJECTS_DIR"
}
build_jq() {
  ensure_subjects_dir
  cd "$SUBJECTS_DIR"
  if [ ! -d jq ]; then
    git clone https://github.com/jqlang/jq.git
    ( cd jq && git checkout a8f27cc && git submodule update --init )
    cp -r jq jq-ori
  fi
  # (1) AFL build
  if [ ! -x "$SUBJECTS_DIR/bins/afl/jq" ]; then
    cd "$SUBJECTS_DIR/jq" && autoreconf -fi
    CC="$AFLCC" CXX="$AFLCXX" ./configure --disable-shared --disable-maintainer-mode
    make -j"$(nproc)"
    mkdir -p "$SUBJECTS_DIR/bins/afl" && cp jq "$SUBJECTS_DIR/bins/afl/"
  fi
  # (2) -O0 -g build + AutoTrace
  if [ ! -f "$REPO_ROOT/hyllfuzz/agent/AutoBug/jq.autotrace" ]; then
    cd "$SUBJECTS_DIR/jq-ori" && autoreconf -fi
    CFLAGS="-O0 -g" CXXFLAGS="-O0 -g" ./configure --disable-shared --disable-maintainer-mode
    make -j"$(nproc)"
    cd "$REPO_ROOT/hyllfuzz/agent/AutoBug" && ./AutoTrace instrument "$SUBJECTS_DIR/jq-ori/jq"
  fi
  # (3) optional gcov build for P1
  if [ "$DO_GCOVR" = 1 ] && [ ! -x "$SUBJECTS_DIR/bins/gcovr/jq" ]; then
    cp -r "$SUBJECTS_DIR/jq" "$SUBJECTS_DIR/jq-gcovr"
    cd "$SUBJECTS_DIR/jq-gcovr" && autoreconf -fi
    CC="gcc -fprofile-arcs -ftest-coverage" CXX="g++ -fprofile-arcs -ftest-coverage" \
      ./configure --disable-shared --disable-maintainer-mode
    make -C vendor/oniguruma clean && make -j"$(nproc)"
    mkdir -p "$SUBJECTS_DIR/bins/gcovr" && cp jq "$SUBJECTS_DIR/bins/gcovr/"
    find . -name '*.gcda' -delete
  fi
  cd "$REPO_ROOT"
}

if [ "$DO_SUBJECT" = 1 ]; then
  step "3. Building subject: $TARGET (into $SUBJECTS_DIR)"
  case "$TARGET" in
    jq) build_jq ;;
    mujs|calc)
      echo "    For $TARGET, follow benchmark/$TARGET/Dockerfile (paths in scripts/targets/$TARGET.env)."
      echo "    This script automates jq only; $TARGET build is documented in project_docs/install.md section 8." ;;
    *) die "unknown target: $TARGET" ;;
  esac
  ok "subject ready"
else
  step "3. Skipping subject build (--skip-subject)"
fi

# ---- 4. unit tests ---------------------------------------------------------
if [ "$DO_TESTS" = 1 ]; then
  step "4. Running unit tests (fake LLM / fake afl-fuzz, no real calls)"
  python3 -m unittest discover hyllfuzz/agent/tests 2>&1 | tail -3
  python3 -m unittest discover scripts/tests 2>&1 | tail -3
  ok "tests passed"
else
  step "4. Skipping tests (--skip-tests)"
fi

# ---- 5. smoke run ----------------------------------------------------------
if [ "$DO_SMOKE" = 1 ] && [ "$TARGET" = "jq" ]; then
  step "5. Smoke run: afl on jq for ${SMOKE_SECONDS}s (no LLM needed)"
  OUT="results/jq/afl/install_smoke"
  rm -rf "$OUT"
  scripts/run_one.sh afl jq "$OUT" "$SMOKE_SECONDS"
  echo "    --- run_meta.json ---"; cat "$OUT/run_meta.json"
  echo "    --- fuzzer_stats ---"; grep -E "execs_per_sec|paths_total|unique_crashes" "$OUT/master/fuzzer_stats" || true
  ok "smoke run finished (reference laptop: execs_per_sec ~670, paths_total ~263 for 300s)"
else
  step "5. Skipping smoke run"
fi

# ---- done ------------------------------------------------------------------
step "Done. Next steps"
cat <<EOF
  Fuzzer (Linux x86-64 only):
    - afl baseline : scripts/run_one.sh afl $TARGET results/$TARGET/afl/t00 300
    - HyLLfuzz     : scripts/run_one.sh hyllfuzz $TARGET results/$TARGET/hyllfuzz/t00 300
    - Smart (M5)   : SAVE_LLM_IO=1 scripts/run_one.sh smart $TARGET results/$TARGET/smart/t00 300 --methods m5
      (hyllfuzz/smart need the Claude CLI logged in; see project_docs/install.md section 5)

  Evaluation + dashboard (pure Python 3, runs on Linux/macOS/Windows):
    - tests     : python3 -m unittest discover eval/tests
    - dashboard : python3 -m dashboard.server --help   (see dashboard/README.md)
    - metrics   : see eval/README.md

  Full guide: project_docs/install.md
EOF
