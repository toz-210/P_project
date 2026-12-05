#!/usr/bin/env bash
# Run sequential campaigns through the existing one-run launcher.
set -eu
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON:-python3}" "$SCRIPT_DIR/run_experiment.py" "$@"
