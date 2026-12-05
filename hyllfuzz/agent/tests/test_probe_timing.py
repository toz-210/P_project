"""
Tests for tools/probe_timing.py and tools/target_paths.py with a fake AutoTrace
build and a fake autobug (the ones of test_input_probe). No LLM is called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AGENT)
sys.path.insert(0, os.path.join(AGENT, "tools"))

import input_probe  # noqa: E402
import probe_timing  # noqa: E402
import target_paths  # noqa: E402
from test_input_probe import FAKE_AUTOBUG, FAKE_SUBJECT, write_script  # noqa: E402


class ProbeTimingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        hyll = os.path.join(root, "hyllfuzz")
        os.makedirs(os.path.join(hyll, "agent", "AutoBug"))
        self.src = os.path.join(root, "src")
        os.makedirs(self.src)
        self.subject = os.path.join(root, "jq.autotrace")
        write_script(self.subject, FAKE_SUBJECT)
        self.autobug = os.path.join(hyll, "agent", "AutoBug", "autobug")
        write_script(self.autobug, FAKE_AUTOBUG)
        self.seeds = os.path.join(root, "queue")
        os.makedirs(self.seeds)
        for i in range(5):
            with open(os.path.join(self.seeds, f"id:{i:06d}"), "wb") as f:
                f.write(b"xy\n" * (i + 1))
        targets = os.path.join(root, "targets")
        os.makedirs(targets)
        with open(os.path.join(targets, "fake.env"), "w") as f:
            f.write(textwrap.dedent(f"""\
                HYLLFUZZ_DIR="${{HYLLFUZZ_DIR:-{hyll}}}"
                TARGET_NAME=fake
                TARGET_AUTOTRACE_BIN={self.subject}
                TARGET_SRC_DIR={self.src}
                TARGET_ARGS="${{TARGET_ARGS:-. @@}}"
                TARGET_SEEDS={self.seeds}
                """))
        self.env = mock.patch.dict(os.environ, {"TARGETS_DIR": targets,
                                                "FAKE_MODE": "dependent"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_target_paths_follow_the_env_file_and_overrides(self):
        paths = target_paths.load("fake")
        self.assertEqual(paths["TARGET_ARGS"], ". @@")
        self.assertEqual(paths["ANALYZER"], self.autobug)
        with mock.patch.dict(os.environ, {"TARGET_ARGS": "-r @@"}):
            self.assertEqual(target_paths.load("fake")["TARGET_ARGS"], "-r @@")
        with self.assertRaises(FileNotFoundError):
            target_paths.load("nope")

    def test_pick_seeds_spreads_over_the_folder(self):
        picked = [os.path.basename(p) for p in target_paths.pick_seeds(self.seeds, 2)]
        self.assertEqual(picked, ["id:000000", "id:000002"])
        self.assertEqual(len(target_paths.pick_seeds(self.seeds, 0)), 5)
        one = os.path.join(self.seeds, "id:000003")
        self.assertEqual(target_paths.pick_seeds(one, 10), [one])

    def test_run_input_fills_timings_only_when_asked(self):
        t = {}
        result = input_probe.run_input(self.autobug, self.src, self.subject, ". @@",
                                       b"xy\nxy\n", timings=t)
        self.assertIsNotNone(result)
        for key in ("exec_sec", "get_branch_sec"):
            self.assertGreaterEqual(t[key], 0)
        self.assertEqual(t["trace_bytes"], 6)
        self.assertEqual(t["trace_lines"], 2)
        self.assertEqual(t["branch_lines"], 2)
        self.assertEqual(input_probe.run_input(self.autobug, self.src, self.subject, ". @@",
                                               b"xy\nxy\n"), result)

    def test_command_prints_each_step_and_writes_json(self):
        out_json = os.path.join(self.tmp.name, "t.json")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = probe_timing.main(["--target", "fake", "--limit", "3", "--json", out_json])
        self.assertEqual(code, 0)
        text = buf.getvalue()
        self.assertIn("autobug get-branch", text)
        self.assertIn("TRACE_DUMP=/dev/null", text)
        self.assertNotIn("FAILED", text)
        with open(out_json) as f:
            rows = json.load(f)["rows"]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertTrue(row["ok"])
            for key in ("exec_sec", "get_branch_sec", "total_sec", "devnull_exec_sec",
                        "trace_lines"):
                self.assertIn(key, row)

    def test_missing_build_exits_2(self):
        os.remove(self.subject)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(probe_timing.main(["--target", "fake"]), 2)


if __name__ == "__main__":
    unittest.main()
