"""
Unit tests for reading AFL++ (and AFL 2.57b) output, and for the fuzzer
command that run.py builds.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import importlib.util
import os
import sys
import tempfile
import unittest

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AGENT_DIR)

import afl_stats  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "hyllfuzz_run", os.path.join(os.path.dirname(AGENT_DIR), "run.py"))
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)

AFLPP_STATS = """start_time        : 1796180400
last_update       : 1796187600
run_time          : 7200
corpus_count      : 10
last_find         : 1796185600
afl_version       : ++4.40c
command_line      : afl-fuzz -M master -i in -o out -- ./jq . @@
"""

AFL257_STATS = """start_time        : 1000
last_update       : 2000
paths_total       : 10
last_path         : 1500
afl_version       : 2.57b
"""


class FuzzerStatsTest(unittest.TestCase):

    def read(self, text):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(text)
        try:
            return afl_stats.read_fuzzer_stats(f.name)
        finally:
            os.remove(f.name)

    def test_aflpp_last_find(self):
        stats = self.read(AFLPP_STATS)
        self.assertEqual(afl_stats.last_find_time(stats), 1796185600)
        self.assertEqual(afl_stats.start_time(stats), 1796180400)
        self.assertEqual(stats["afl_version"], "++4.40c")
        # values that contain ':' are kept whole
        self.assertEqual(stats["command_line"], "afl-fuzz -M master -i in -o out -- ./jq . @@")

    def test_afl257_last_path(self):
        stats = self.read(AFL257_STATS)
        self.assertEqual(afl_stats.last_find_time(stats), 1500)
        self.assertEqual(afl_stats.start_time(stats), 1000)

    def test_missing_or_partial_file(self):
        self.assertEqual(afl_stats.read_fuzzer_stats("/nonexistent/fuzzer_stats"), {})
        self.assertIsNone(afl_stats.last_find_time({}))
        self.assertIsNone(afl_stats.last_find_time({"last_find": "n/a"}))


class SyncSourceTest(unittest.TestCase):

    def test_agent_imports(self):
        self.assertEqual(afl_stats.sync_source("id:000136,sync:agent,src:000013"), 13)
        self.assertEqual(afl_stats.sync_source("id:000006,sync:agent,src:000000,+cov"), 0)

    def test_other_entries(self):
        for name in ("id:000000,time:0,execs:0,orig:seed1.json",
                     "id:000002,src:000000,time:41234,execs:30812,op:havoc,rep:2,+cov",
                     "id:000009,sync:slave1,src:000004",
                     "id:000003,src:000001+000002,time:9,execs:9,op:splice,rep:4"):
            with self.subTest(name):
                self.assertIsNone(afl_stats.sync_source(name))


class FuzzerCommandTest(unittest.TestCase):

    def test_without_cmplog(self):
        self.assertEqual(
            run.fuzzer_command("afl-fuzz", "in", "out", "./jq", ". @@"),
            ["afl-fuzz", "-M", "master", "-m", "none", "-i", "in", "-o", "out",
             "--", "./jq", ".", "@@"])

    def test_with_cmplog_and_no_args(self):
        self.assertEqual(
            run.fuzzer_command("afl-fuzz", "in", "out", "./jq", None, "./jq.cmplog"),
            ["afl-fuzz", "-M", "master", "-m", "none", "-c", "./jq.cmplog",
             "-i", "in", "-o", "out", "--", "./jq"])

    def test_sync_time_default_and_override(self):
        self.assertEqual(run.fuzzer_env({})["AFL_SYNC_TIME"], "1")
        self.assertEqual(run.fuzzer_env({"AFL_SYNC_TIME": "5"})["AFL_SYNC_TIME"], "5")


if __name__ == "__main__":
    unittest.main()
