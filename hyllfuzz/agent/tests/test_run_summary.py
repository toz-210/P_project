"""
Unit tests for tools/run_summary.py, on the example run in eval/fixtures and
small made-up runs.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(AGENT))
sys.path.insert(0, os.path.join(AGENT, "tools"))

import run_summary  # noqa: E402

FIXTURE = os.path.join(REPO, "eval", "fixtures", "results", "jq", "smart", "01")


def make_run(root, name, paths, start=1000, calls=()):
    run = os.path.join(root, name)
    os.makedirs(os.path.join(run, "master", "queue"))
    with open(os.path.join(run, "master", "fuzzer_stats"), "w") as f:
        f.write(f"start_time        : {start}\npaths_total       : {paths}\n")
    with open(os.path.join(run, "master", "plot_data"), "w") as f:
        f.write("# unix_time, cycles_done, cur_path, paths_total, pending_total, "
                "pending_favs, map_size, unique_crashes, unique_hangs, max_depth, execs_per_sec\n")
        f.write(f"{start + 30}, 0, 0, {paths // 2}, 0, 0, 1.00%, 0, 0, 1, 1.0\n")
        f.write(f"{start + 7200}, 0, 0, {paths}, 0, 0, 2.00%, 0, 0, 1, 1.0\n")
    for n in ("id:000000,orig:s", "id:000001,sync:agent,src:000000,+cov",
              "id:000002,sync:agent,src:000001"):
        open(os.path.join(run, "master", "queue", n), "w").close()
    if calls:
        os.makedirs(os.path.join(run, "agent"))
        with open(os.path.join(run, "agent", "llm_calls.jsonl"), "w") as f:
            for c in calls:
                f.write(c + "\n")
    return run


class RunSummaryTest(unittest.TestCase):
    def test_cost_formula(self):
        t = {"input": 1_000_000, "cache_write": 400_000, "cache_read": 100_000, "output": 100_000}
        # 2.00*0.5 + 2.50*0.4 + 0.10*0.1 + 10.00*0.1
        self.assertAlmostEqual(run_summary.cost(t, 2.50), 3.01)
        self.assertAlmostEqual(run_summary.cost(t, 2.00), 2.81)

    def test_exact_mann_whitney_and_a12(self):
        self.assertAlmostEqual(run_summary.mann_whitney_p([1, 2, 3, 4, 5], [6, 7, 8, 9, 10]),
                               2 / 252)
        self.assertEqual(run_summary.mann_whitney_p([1, 2], [1, 2]), 1.0)
        self.assertEqual(run_summary.a12([1, 2], [3, 4]), 1.0)
        self.assertEqual(run_summary.a12([1, 2], [1, 2]), 0.5)

    def test_fixture_run(self):
        r = run_summary.summarize(FIXTURE, [60])
        self.assertEqual(r["paths"], 10)
        self.assertEqual(r["sync_agent"], 2)
        self.assertGreater(r["calls"], 0)
        self.assertGreater(r["C1"], r["C1'"] - 1e-12)

    def test_two_groups_and_broken_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            call = ('{"decision": "call", "result": "%s", "input_tokens": 1000, '
                    '"cache_write_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 100}')
            a = [make_run(tmp, f"base/0{i}", 100 + i, calls=[call % "solved", call % "error"])
                 for i in range(3)]
            b = [make_run(tmp, f"smart/0{i}", 200 + i, calls=[call % "solved", "not json"])
                 for i in range(3)]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(run_summary.main(["--at", "1"] + a + b), 0)
        text = out.getvalue()
        self.assertIn("against", text)
        self.assertIn("paths\t+99.0%\t0.100\t1.00", text)     # mean 101 -> 201, 3 vs 3
        self.assertIn("calls\t-50.0%", text)
        self.assertIn("not JSON", err.getvalue())

    def test_missing_folders_warn_and_go_on(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(run_summary.main(["/nonexistent/run"]), 0)
        self.assertIn("warning", err.getvalue())


if __name__ == "__main__":
    unittest.main()
