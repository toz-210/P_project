"""
A quick side-by-side of finished runs, for A to look at results as soon as a
batch ends (e.g. MuJS smart 5 runs against the baseline 5). It only reads the
interface files of each run folder:

  master/fuzzer_stats   start_time, paths_total, unique_crashes, unique_hangs
  master/plot_data      paths_total and map_size (bitmap) at given minutes
  master/queue/         sync:agent entries and those with +cov
  agent/llm_calls.jsonl calls, errors and tokens (`call` lines, failed ones too)

C1 follows the formula of evaluation_metrics.md 3 (uncached input 2.00, cache
write 2.50, cache read 0.10, output 10.00 dollars per million tokens). C1' is
the same with cache writes at the plain input price (how to count them is
still to be agreed with Jeongwoo). **These are A's quick numbers, not the
official ones**: C1 and P1 for the report come from Jeongwoo's tools (B2, B4,
B6). P1 (gcovr branch coverage) is not here; bitmap is AFL's edge map.

Runs are grouped by their parent folder (results/mujs/smart/m5_01 ->
results/mujs/smart). With two groups it also prints, for each measure, the
change of the second group's mean against the first, the exact two-sided
Mann-Whitney U p value and Vargha-Delaney A12 (second over first).

    python3 hyllfuzz/agent/tools/run_summary.py results/mujs/hyllfuzz/0? results/mujs/smart/m5_0?
    python3 hyllfuzz/agent/tools/run_summary.py --at 60,120,240 results/jq/*/0? results/jq/smart/m5_0?

Missing or broken files give a warning and the run goes on with what is there.
"""
import argparse
import itertools
import json
import os
import statistics
import sys

PRICE = {"input": 2.00, "cache_write": 2.50, "cache_read": 0.10, "output": 10.00}


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)


def read_stats(path: str) -> dict:
    stats = {}
    try:
        with open(path) as f:
            for line in f:
                if ":" in line:
                    k, v = line.split(":", 1)
                    stats[k.strip()] = v.strip()
    except OSError as e:
        warn(f"cannot read {path}: {e}")
    return stats


def read_plot(path: str) -> list:
    """(unix_time, paths_total, map_size %) rows."""
    rows = []
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                parts = [p.strip() for p in line.split(",")]
                try:
                    rows.append((int(parts[0]), int(parts[3]), float(parts[6].rstrip("%"))))
                except (IndexError, ValueError):
                    warn(f"skipping a broken line in {path}")
    except OSError as e:
        warn(f"cannot read {path}: {e}")
    return rows


def final_bitmap(stats: dict, plot: list):
    """bitmap_cvg of fuzzer_stats (as the records in incidents.md), else plot_data's last."""
    try:
        return float(stats["bitmap_cvg"].rstrip("%"))
    except (KeyError, ValueError):
        return plot[-1][2] if plot else None


def at_minute(rows: list, start: int, minute: float):
    """The last plot_data row at or before start + minute; None if none."""
    best = None
    for row in rows:
        if row[0] <= start + minute * 60:
            best = row
    return best


def read_calls(path) -> dict:
    """Totals of the `call` lines; zeros if path is None (an afl run has no log)."""
    out = {"calls": 0, "errors": 0, "input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
    if path is None:
        return out
    try:
        with open(path) as f:
            for n, line in enumerate(f, 1):
                try:
                    rec = json.loads(line)
                except ValueError:
                    warn(f"{path}:{n} is not JSON, skipped")
                    continue
                if rec.get("decision") != "call":
                    continue
                out["calls"] += 1
                out["errors"] += rec.get("result") == "error"
                out["input"] += int(rec.get("input_tokens") or 0)
                out["cache_write"] += int(rec.get("cache_write_tokens") or 0)
                out["cache_read"] += int(rec.get("cache_read_tokens") or 0)
                out["output"] += int(rec.get("output_tokens") or 0)
    except OSError as e:
        warn(f"cannot read {path}: {e}")
    return out


def cost(t: dict, cache_write_price: float) -> float:
    uncached = t["input"] - t["cache_write"] - t["cache_read"]
    return (PRICE["input"] * uncached + cache_write_price * t["cache_write"]
            + PRICE["cache_read"] * t["cache_read"] + PRICE["output"] * t["output"]) / 1e6


def summarize(run: str, minutes: list) -> dict:
    master = os.path.join(run, "master")
    stats = read_stats(os.path.join(master, "fuzzer_stats"))
    plot = read_plot(os.path.join(master, "plot_data"))
    log = os.path.join(run, "agent", "llm_calls.jsonl")
    calls = read_calls(log) if os.path.exists(log) else read_calls(None)
    queue = os.path.join(master, "queue")
    names = os.listdir(queue) if os.path.isdir(queue) else []
    if not names:
        warn(f"no queue in {run}")
    r = {"run": run,
         "paths": int(stats.get("paths_total", 0) or 0),
         "bitmap": final_bitmap(stats, plot),
         "crashes": int(stats.get("unique_crashes", 0) or 0),
         "hangs": int(stats.get("unique_hangs", 0) or 0),
         "sync_agent": sum("sync:agent" in n for n in names),
         "agent_cov": sum("sync:agent" in n and "+cov" in n for n in names),
         **calls}
    r["C1"] = cost(calls, PRICE["cache_write"])
    r["C1'"] = cost(calls, PRICE["input"])
    start = int(stats.get("start_time", 0) or (plot[0][0] if plot else 0))
    for m in minutes:
        row = at_minute(plot, start, m)
        r[f"paths@{m:g}m"] = row[1] if row else None
        r[f"bitmap@{m:g}m"] = row[2] if row else None
    return r


def mann_whitney_p(a: list, b: list) -> float:
    """Exact two-sided p of the Mann-Whitney U test (ties get half), by enumeration."""
    pooled = a + b
    n = len(a)

    def u(xs, ys):
        return sum((x > y) + 0.5 * (x == y) for x in xs for y in ys)
    observed = abs(u(a, b) - n * len(b) / 2)
    hits = total = 0
    for idx in itertools.combinations(range(len(pooled)), n):
        chosen = set(idx)
        xs = [pooled[i] for i in idx]
        ys = [pooled[i] for i in range(len(pooled)) if i not in chosen]
        total += 1
        hits += abs(u(xs, ys) - n * len(ys) / 2) >= observed - 1e-9
    return hits / total


def a12(first: list, second: list) -> float:
    """Probability that a run of the second group beats one of the first."""
    return sum((y > x) + 0.5 * (y == x) for x in first for y in second) / (len(first) * len(second))


COLUMNS = ["paths", "bitmap", "calls", "errors", "input", "output", "C1", "C1'",
           "sync_agent", "agent_cov", "crashes", "hangs"]


def fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.4f}" if v < 10 else f"{v:,.1f}"
    return f"{v:,}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+", help="run folders (results/<target>/<fuzzer>/<rep>)")
    ap.add_argument("--at", default="60,240", help="minutes for paths/bitmap (default 60,240)")
    args = ap.parse_args(argv)
    minutes = [float(m) for m in args.at.split(",") if m.strip()]

    groups = {}
    for run in args.runs:
        run = run.rstrip("/")
        if not os.path.isdir(run):
            warn(f"not a folder: {run}")
            continue
        groups.setdefault(os.path.dirname(run) or ".", []).append(summarize(run, minutes))
    if not groups:
        warn("no runs")
        return 0
    cols = COLUMNS + [f"{k}@{m:g}m" for m in minutes for k in ("paths", "bitmap")]

    print("\t".join(["run"] + cols))
    for rows in groups.values():
        for r in rows:
            print("\t".join([r["run"]] + [fmt(r.get(c)) for c in cols]))
    print()
    print("\t".join(["group", "n"] + [f"{c} mean" for c in cols]))
    means = {}
    for g, rows in groups.items():
        means[g] = {}
        for c in cols:
            vals = [r[c] for r in rows if r.get(c) is not None]
            means[g][c] = statistics.mean(vals) if vals else None
        print("\t".join([g, str(len(rows))] + [fmt(means[g][c]) for c in cols]))

    if len(groups) == 2:
        (g1, r1), (g2, r2) = groups.items()
        print()
        print(f"{g2} against {g1} (A's quick check; official values: Jeongwoo's B2/B4/B6)")
        print("measure\tchange of mean\tMann-Whitney p\tA12")
        for c in cols:
            a = [r[c] for r in r1 if r.get(c) is not None]
            b = [r[c] for r in r2 if r.get(c) is not None]
            if not a or not b:
                continue
            change = (statistics.mean(b) / statistics.mean(a) - 1) * 100 \
                if statistics.mean(a) else None
            p = mann_whitney_p(a, b) if len(a) + len(b) <= 20 else None
            print(f"{c}\t{'-' if change is None else f'{change:+.1f}%'}\t"
                  f"{'-' if p is None else f'{p:.3f}'}\t{a12(a, b):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
