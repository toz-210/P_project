"""
Unit tests for tools/llm_input_outcome.py. The program under test and autobug
are the fake scripts of test_input_probe.py; no LLM is called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import globals  # noqa: E402
import llm_input_outcome as tool  # noqa: E402
from test_input_probe import FAKE_AUTOBUG, FAKE_SUBJECT, write_script  # noqa: E402


def call_line(result, inp, out):
    return json.dumps({"decision": "call", "result": result, "input_tokens": inp,
                       "output_tokens": out}) + "\n"


class ParseTest(unittest.TestCase):
    def test_agent_name(self):
        self.assertEqual(tool.parse_agent_name("id:000008,+subjects+m+jsparse.c:147,1-2"),
                         (8, "/subjects/m/jsparse.c:147", frozenset({1, 2})))

    def test_bad_names(self):
        for name in ("README", "id:xx,+a.c:1,1", "id:000001", ".state"):
            self.assertIsNone(tool.parse_agent_name(name))


class MeasureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src = os.path.join(root, "src")
        os.makedirs(self.src)
        self.subject = os.path.join(root, "subject")
        self.autobug = os.path.join(root, "autobug")
        write_script(self.subject, FAKE_SUBJECT)
        write_script(self.autobug, FAKE_AUTOBUG)
        self.out = os.path.join(root, "out")
        self.agent_q = os.path.join(self.out, "agent", "queue")
        self.master_q = os.path.join(self.out, "master", "queue")
        os.makedirs(self.agent_q)
        os.makedirs(self.master_q)
        self.cond = (os.path.join(self.src, "parse.c") + ":42").replace("/", "+")
        self.saved = globals.TRIM_TRACE
        globals.TRIM_TRACE = False   # the fake trace is the input, not AutoTrace lines
        self.cwd = os.getcwd()
        os.chdir(root)
        self.env = mock.patch.dict(os.environ, {"FAKE_MODE": "dependent"})
        self.env.start()
        # parse.c:42 takes branch 1 if the input starts with "x", else branch 2
        self.add(0, b"abc", "1")             # takes 2: exact
        self.add(1, b"xyz", "1")             # takes 1, imported +cov: incidental
        self.add(2, b"xq", "1")              # takes 1, imported without +cov: failed
        self.add(3, b"xx", "1")              # takes 1, not imported: failed
        self.add(4, b"abc", "2")             # takes 2, covered already: failed
        self.touch(self.master_q, "id:000010,sync:agent,src:000001,+cov")
        self.touch(self.master_q, "id:000011,sync:agent,src:000002")
        self.touch(self.master_q, "id:000012,sync:agent,src:000000,+cov")
        with open(os.path.join(self.out, "agent", "llm_calls.jsonl"), "w") as f:
            f.write(call_line("solved", 1000, 100))
            f.write(call_line("unsolved", 2000, 200))
            f.write(call_line("error", 500, 0))
            f.write('{"decision": "defer", "result": null}\n')
            f.write('{"decision": "call", "trunc')   # cut line: skipped

    def tearDown(self):
        self.env.stop()
        os.chdir(self.cwd)
        globals.TRIM_TRACE = self.saved
        self.tmp.cleanup()

    def touch(self, d, name, data=b"x"):
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)

    def add(self, sid, data, covered):
        self.touch(self.agent_q, "id:%06d,%s,%s" % (sid, self.cond, covered), data)

    def run_tool(self, **kw):
        out = io.StringIO()
        with mock.patch("sys.stderr", io.StringIO()):
            res = tool.measure(self.out, self.subject, self.src, self.autobug, "@@",
                               jobs=2, stream=out, **kw)
        return res, out.getvalue()

    def test_three_groups_and_tokens(self):
        res, text = self.run_tool()
        c = res["counts"]
        self.assertEqual((c.get("exact", 0), c.get("incidental", 0), c.get("failed", 0)), (1, 1, 3))
        self.assertEqual(c.get("failed_imported_no_cov"), 1)
        self.assertEqual(res["calls"], 3)
        self.assertEqual(res["tokens"], 3800)
        self.assertEqual(res["tokens_per_exact"], 3800)
        self.assertIn("tokens per exact success: 3800", text)

    def test_exact_counts_even_when_afl_imported_it(self):
        res, _ = self.run_tool()
        groups = {row[0]: row[-1] for row in res["rows"]}
        self.assertEqual(groups[0], "exact")
        self.assertEqual(groups[1], "incidental")

    def test_unreached_is_failed(self):
        with mock.patch.dict(os.environ, {"FAKE_MODE": "unreached"}):
            res, _ = self.run_tool()
        c = res["counts"]
        self.assertEqual(c.get("exact", 0), 0)
        self.assertEqual(c.get("incidental"), 2)   # ids 0 and 1 were imported with +cov
        self.assertEqual(c.get("unreached"), 5)

    def test_llm_io_keeps_only_llm_inputs(self):
        io_dir = os.path.join(self.out, "agent", "llm_io")
        os.makedirs(io_dir)
        for call_id, sid, flipped in ((1, 0, True), (2, 1, True)):
            with open(os.path.join(io_dir, "call_%06d_meta.json" % call_id), "w") as f:
                json.dump({"agent_seed_id": sid, "immediate_flipped": flipped}, f)
        res, text = self.run_tool()
        self.assertEqual(len(res["rows"]), 2)
        self.assertIn("not counted: 3", text)
        self.assertIn("1 same, 1 differ", text)

    def test_llm_io_plural_seed_ids(self):
        # Method 5 records several inputs per call under "agent_seed_ids"; all of
        # them must be measured, not only the first.
        io_dir = os.path.join(self.out, "agent", "llm_io")
        os.makedirs(io_dir)
        with open(os.path.join(io_dir, "call_000001_meta.json"), "w") as f:
            json.dump({"agent_seed_ids": [0, 1, 2, 3, 4]}, f)
        res, text = self.run_tool()
        self.assertEqual(len(res["rows"]), 5)
        self.assertNotIn("not counted", text)

    def test_no_exact_success(self):
        os.remove(os.path.join(self.agent_q, "id:000000,%s,1" % self.cond))
        res, text = self.run_tool()
        self.assertIsNone(res["tokens_per_exact"])
        self.assertIn("no exact success", text)

    def test_tsv(self):
        path = os.path.join(self.tmp.name, "rows.tsv")
        self.run_tool(tsv=path)
        with open(path) as f:
            lines = f.read().splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(lines[0].startswith("agent_seed_id\t"))

    def test_missing_folders_do_not_stop_it(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        with mock.patch("sys.stderr", io.StringIO()):
            res = tool.measure(empty, self.subject, self.src, self.autobug, "@@",
                               stream=io.StringIO())
        self.assertEqual(res["calls"], 0)
        self.assertEqual(res["rows"], [])


if __name__ == "__main__":
    unittest.main()
