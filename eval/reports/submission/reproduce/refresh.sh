#!/usr/bin/env bash
# Offline handoff only. Run from the reviewed P_project checkout.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath -e "$1")
out=$(realpath -m "$2")
ref=$(realpath -e "$3")
log=$(realpath -e "$4")
[[ -f eval/final_commits.json && ! -e "$out" && "$out/" != "$root/"* ]]
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir "$out"
export MPLCONFIGDIR="$out/.mpl"
arms=("$root"/{jq,mujs}/{afl,hyllfuzz}/0{1..5} "$root"/{jq,mujs}/smart/m5_0{1..5})
for run in "${arms[@]}" "$root"/calc/{afl,hyllfuzz,smart}/01; do
  for path in "$run/run_meta.json" "$run-coverage/"{coverage.csv,gcovr-summary.json,measurement.json}; do
    [[ -f "$path" ]] || { echo "Missing $path" >&2; exit 1; }
  done
done
python3 -m eval.stats "${arms[@]}" --final-study --submission --reviewed-commits eval/final_commits.json --output-dir "$out/b6"
python3 "$here/audit_exports.py" "$root" "$out/b6" "$out/tables" "$log" "$5"
python3 "$here/check_p1.py" "$root" "$ref" "$out/tables/p1_independent.csv"
python3 "$here/cross.py" "$root" "$out/tables"
