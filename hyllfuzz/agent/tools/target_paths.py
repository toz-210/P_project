"""
Read a target's paths from scripts/targets/<target>.env the way
scripts/run_one.sh does (the file is sourced by bash, so defaults and
environment overrides work the same), for the measurement tools in this folder.
"""
import os
import subprocess
from typing import Optional

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

KEYS = ("HYLLFUZZ_DIR", "TARGET_NAME", "TARGET_AFL_BIN", "TARGET_AUTOTRACE_BIN",
        "TARGET_SRC_DIR", "TARGET_ARGS", "TARGET_SEEDS")


def load(target: str, targets_dir: Optional[str] = None) -> dict:
    """
    {KEY: value} for KEYS plus ANALYZER (the autobug that run.py passes to the
    agent). Raises FileNotFoundError if there is no such target file.
    """
    targets_dir = targets_dir or os.environ.get("TARGETS_DIR") or os.path.join(
        REPO_ROOT, "scripts", "targets")
    path = os.path.join(targets_dir, f"{target}.env")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"no target file: {path}")
    script = 'REPO_ROOT="$1"; . "$2"; ' + "; ".join(
        f'printf "%s\\0" "${{{k}:-}}"' for k in KEYS)
    out = subprocess.run(["bash", "-c", script, "bash", REPO_ROOT, path],
                         capture_output=True, check=True).stdout
    values = dict(zip(KEYS, out.decode().split("\0")))
    values["ANALYZER"] = os.path.join(values["HYLLFUZZ_DIR"], "agent", "AutoBug", "autobug")
    return values


def args_or_none(args: str) -> Optional[str]:
    """
    run.py passes no --args when TARGET_ARGS is empty (input on stdin).
    """
    return args if args else None


def pick_seeds(path: str, limit: int) -> list:
    """
    `path` itself if it is a file; otherwise up to `limit` files of the folder,
    spread evenly over its sorted names (AFL queue entries grow larger and
    deeper over time, so the first ones alone are not typical).
    """
    if os.path.isfile(path):
        return [path]
    names = sorted(n for n in os.listdir(path)
                   if not n.startswith(".") and os.path.isfile(os.path.join(path, n)))
    if limit > 0 and len(names) > limit:
        step = len(names) / limit
        names = [names[int(i * step)] for i in range(limit)]
    return [os.path.join(path, n) for n in names]
