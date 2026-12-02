#!/bin/bash
# Fetch and build the pinned AFL++ release that every experiment group runs on
# (project_docs/decisions.md: base fuzzer = AFL++). The source is not vendored:
# it is cloned into ./AFLplusplus (git-ignored) at a fixed commit so every
# machine builds the same fuzzer.
#
# Needs Linux/x86-64 with clang/LLVM 14 or newer (AFL++ refuses older LLVM).
#   cd hyllfuzz/aflpp && ./build.sh            # uses llvm-config on PATH
#   LLVM_CONFIG=llvm-config-14 ./build.sh
set -euo pipefail

AFLPP_TAG="v4.40c"
AFLPP_COMMIT="e5a8ba39ecf97d05e286fdd4e01da96554dbf64f"
AFLPP_REPO="https://github.com/AFLplusplus/AFLplusplus"

cd "$(dirname "$0")"

if [ ! -d AFLplusplus/.git ]; then
    git clone --depth 1 --branch "$AFLPP_TAG" "$AFLPP_REPO" AFLplusplus
fi

actual=$(git -C AFLplusplus rev-parse HEAD)
if [ "$actual" != "$AFLPP_COMMIT" ]; then
    echo "AFLplusplus is at $actual, expected $AFLPP_TAG ($AFLPP_COMMIT)." >&2
    echo "Remove hyllfuzz/aflpp/AFLplusplus and run this script again." >&2
    exit 1
fi

# afl-fuzz, afl-showmap, afl-cc/afl-clang-fast (LLVM mode, with CmpLog support)
make -C AFLplusplus all NO_NYX=1 -j"$(nproc)"

for tool in afl-fuzz afl-clang-fast afl-clang-fast++ afl-showmap; do
    if [ ! -x "AFLplusplus/$tool" ]; then
        echo "Build finished but AFLplusplus/$tool is missing (is LLVM >= 14 installed?)." >&2
        exit 1
    fi
done
echo "AFL++ $AFLPP_TAG built in $(pwd)/AFLplusplus"
