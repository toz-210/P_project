"""
Measure how often stuck roadblocks come in chains or side by side, from the
llm_calls.jsonl of a run (project_docs/design_lookahead.md). This decides
how much method 4 can save.

  chain:  roadblock A is solved, and soon after a new roadblock B close to A
          (same file, within --lines lines) gets its first call. B is a check
          behind A that AFL could not pass by itself: method 4 tries to pass
          it in A's call, saving B's calls.
  side by side: B's first call comes while A is called but not yet solved,
          close to A. Only bundling A and B into one call would save these.

Line distance in the same file stands in for "the same function".

    python3 hyllfuzz/agent/tools/roadblock_neighbors.py <out_dir or llm_calls.jsonl>
        [--lines 50] [--window-sec 1800] [--verbose]
"""
import argparse
import datetime
import json
import os
import sys


def load(path: str) -> list:
    if os.path.isdir(path):
        path = os.path.join(path, "agent", "llm_calls.jsonl")
    records = []
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            try:
                r = json.loads(line)
                r["_t"] = datetime.datetime.fromisoformat(r["ts"]).timestamp()
                records.append(r)
            except (ValueError, KeyError, TypeError):
                print(f"warning: line {n} skipped", file=sys.stderr)
    return sorted(records, key=lambda r: r["_t"])


def split(roadblock):
    path, _, line = (roadblock or "").rpartition(":")
    return (path, int(line)) if line.isdigit() else (roadblock, None)


def near(a, b, lines: int) -> bool:
    (fa, la), (fb, lb) = split(a), split(b)
    return fa == fb and la is not None and lb is not None and a != b and abs(la - lb) <= lines


def analyse(records: list, lines: int, window: float) -> dict:
    calls = [r for r in records if r.get("decision") == "call"]
    first_call, calls_per, solved_at = {}, {}, {}
    for r in calls:
        rb = r.get("roadblock")
        first_call.setdefault(rb, r["_t"])
        calls_per[rb] = calls_per.get(rb, 0) + 1
    for r in records:
        if r.get("result") == "solved" and r.get("decision") in ("call", "dict"):
            solved_at.setdefault(r.get("roadblock"), r["_t"])

    chain, side = {}, {}
    for b, tb in first_call.items():
        for a, ta in first_call.items():
            if not near(a, b, lines) or ta >= tb:
                continue
            sa = solved_at.get(a)
            if sa is not None and sa <= tb <= sa + window:
                chain.setdefault(b, a)
            elif (sa is None or tb < sa) and tb - ta <= window:
                side.setdefault(b, a)
        if b in chain:
            side.pop(b, None)
    total_calls = len(calls)
    return {
        "roadblocks_called": len(first_call),
        "calls": total_calls,
        "chain_roadblocks": len(chain),
        "chain_calls": sum(calls_per[b] for b in chain),
        "side_roadblocks": len(side),
        "side_calls": sum(calls_per[b] for b in side),
        "chain": chain,
        "side": side,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("path")
    p.add_argument("--lines", type=int, default=50)
    p.add_argument("--window-sec", type=float, default=1800)
    p.add_argument("--verbose", action="store_true")
    a = p.parse_args()
    res = analyse(load(a.path), a.lines, a.window_sec)

    def pct(x, n):
        return f"{100.0 * x / n:.1f}%" if n else "n/a"
    print(f"roadblocks called: {res['roadblocks_called']}, calls: {res['calls']}")
    print(f"chain (behind a solved roadblock): {res['chain_roadblocks']} roadblocks, "
          f"{res['chain_calls']} calls ({pct(res['chain_calls'], res['calls'])} of calls) "
          f"<- what method 4 (lookahead) can save at most")
    print(f"side by side: {res['side_roadblocks']} roadblocks, {res['side_calls']} calls "
          f"({pct(res['side_calls'], res['calls'])} of calls) <- what bundling could save")
    if a.verbose:
        for b, x in sorted(res["chain"].items()):
            print(f"  chain: {x} -> {b}")
        for b, x in sorted(res["side"].items()):
            print(f"  side:  {x} | {b}")


if __name__ == "__main__":
    main()
