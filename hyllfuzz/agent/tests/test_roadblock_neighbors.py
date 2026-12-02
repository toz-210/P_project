"""
Unit tests for tools/roadblock_neighbors.py (method 4 measurement).

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(AGENT, "tools"))

import roadblock_neighbors as rn  # noqa: E402


def rec(t, roadblock, decision="call", result="unsolved"):
    return {"ts": "2026-12-03T10:%02d:%02d+09:00" % (t // 60, t % 60),
            "roadblock": roadblock, "decision": decision, "result": result}


class NeighborsTest(unittest.TestCase):
    def run_tool(self, records, *args):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "llm_calls.jsonl")
            with open(path, "w") as f:
                for r in records:
                    f.write(json.dumps(r) + "\n")
                f.write("{broken\n")
            return subprocess.run([sys.executable, os.path.join(AGENT, "tools", "roadblock_neighbors.py"),
                                   path, *args], capture_output=True, text=True)

    def test_chain_and_side_by_side(self):
        records = [
            rec(0, "p.c:10", result="solved"),     # A solved at 0
            rec(100, "p.c:20"),                    # B after A solved, near: chain
            rec(200, "p.c:20"),                    # second call on B
            rec(300, "q.c:5"),                     # C unsolved for now
            rec(310, "q.c:9"),                     # D while C unsolved, near: side by side
            rec(320, "q.c:500"),                   # far: neither
            rec(330, "p.c:12", decision="defer", result=None),
        ]
        res = rn.analyse([dict(r, _t=i) for i, r in
                          zip((0, 100, 200, 300, 310, 320, 330), records)], 50, 1800)
        self.assertEqual(res["chain"], {"p.c:20": "p.c:10"})
        self.assertEqual(res["chain_calls"], 2)
        self.assertEqual(res["side"], {"q.c:9": "q.c:5"})
        self.assertEqual(res["calls"], 6)

    def test_solved_by_dict_also_starts_a_chain_and_window_limits(self):
        records = [dict(rec(0, "p.c:10", decision="dict", result="solved"), _t=0),
                   dict(rec(0, "p.c:11"), _t=5000)]
        self.assertEqual(rn.analyse(records, 50, 1800)["chain"], {})
        self.assertEqual(rn.analyse(records, 50, 6000)["chain"], {})   # A was never called
        records.insert(0, dict(rec(0, "p.c:10"), _t=-1))
        self.assertEqual(rn.analyse(records, 50, 6000)["chain"], {"p.c:11": "p.c:10"})

    def test_cli_warns_on_broken_lines_and_prints_shares(self):
        proc = self.run_tool([rec(0, "p.c:10", result="solved"), rec(100, "p.c:20")])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("warning: line 3 skipped", proc.stderr)
        self.assertIn("chain (behind a solved roadblock): 1 roadblocks, 1 calls (50.0% of calls)",
                      proc.stdout)


if __name__ == "__main__":
    unittest.main()
