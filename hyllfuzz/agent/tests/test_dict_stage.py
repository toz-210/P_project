"""
Unit tests for method 1 (dict_stage.py, its use in task.py, and
tools/dict_upper_bound.py). The program and autobug are small fake scripts;
the LLM is never called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AGENT)

import dict_stage  # noqa: E402
import globals  # noqa: E402
import input_probe  # noqa: E402
import llm_log  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_input_probe import FAKE_SUBJECT, write_script  # noqa: E402

# parse.c:42 takes branch 2 only if the input holds "MAGIC" or 0xdeadbeef (little-endian)
FAKE_AUTOBUG = """#!/usr/bin/env python3
import sys
src, trace = sys.argv[2], sys.argv[3]
data = open(trace, "rb").read()
flip = b"MAGIC" in data or b"\\xef\\xbe\\xad\\xde" in data
open("BRANCH.dump", "w").write(f"{src}/parse.c:42 [{2 if flip else 1}]/2\\n")
"""

SLICE = """int parse(char *s, unsigned v) {
    // a comment with "NOT_A_CONSTANT" and 777
    int n = 12;
    char c = '\\n';
    assert(!(strcmp(s, "MAGIC") == 0));    /* BRANCH LOCATION */
    if (v == 0xdeadbeef) return 1;
    return n + 0 + 1;
}
"""


class ConstantsTest(unittest.TestCase):
    def test_branch_line_first_comments_out_and_no_trivial_numbers(self):
        consts = dict_stage.extract_constants(SLICE)
        self.assertEqual(consts[0], ("str", b"MAGIC"))
        self.assertIn(("int", 0xdeadbeef), consts)
        self.assertIn(("int", 12), consts)
        self.assertIn(("str", b"\n"), consts)
        self.assertNotIn(("str", b"NOT_A_CONSTANT"), consts)
        self.assertNotIn(("int", 777), consts)
        self.assertNotIn(("int", 0), consts)
        self.assertNotIn(("int", 1), consts)
        self.assertEqual(len(consts), len(set(consts)))
        self.assertEqual(len(dict_stage.extract_constants(SLICE, limit=2)), 2)

    def test_escapes(self):
        consts = dict_stage.extract_constants(r'x = "a\x41\101\t\"";')
        self.assertEqual(consts, [("str", b'aAA\t"')])

    def test_int_encodings(self):
        forms = dict_stage.encodings("int", 0x1234)
        self.assertEqual(forms[0], b"4660")
        self.assertIn(struct.pack("<H", 0x1234), forms)
        self.assertIn(struct.pack(">I", 0x1234), forms)
        self.assertNotIn(b"\x34", forms)        # does not fit in one byte


class CandidatesTest(unittest.TestCase):
    def test_text_seed_replaces_tokens_of_the_same_kind(self):
        seed = b'{"key": 5, "name": "abc"}'
        nums = dict_stage.placements(seed, "int", 4660, 20)
        self.assertEqual(nums[0], b'{"key": 4660, "name": "abc"}')
        strs = dict_stage.placements(seed, "str", b"MAGIC", 20)
        self.assertIn(b'{"MAGIC": 5, "name": "abc"}', strs)
        self.assertIn(b"MAGIC", strs)            # the constant alone
        self.assertNotIn(seed, strs)

    def test_binary_seed_overwrites_and_inserts(self):
        seed = b"\x00\x01\x02\xef\x03\x04"
        cands = dict_stage.placements(seed, "int", 0xdeadbeef, 50)
        self.assertIn(b"\x00\x01\x02\xef\xbe\xad\xde", cands)   # at the first byte's match
        self.assertIn(struct.pack("<I", 0xdeadbeef) + seed, cands)

    def test_candidates_take_constants_in_turn_and_respect_the_limit(self):
        consts = [("str", b"AAA"), ("str", b"BBB")]
        cands = dict_stage.candidates(b"x y", consts, limit=4)
        self.assertEqual(len(cands), 4)
        self.assertIn(b"AAA", cands[0])
        self.assertIn(b"BBB", cands[1])


class Base(unittest.TestCase):
    def setUp(self):
        dict_stage.reset()
        input_probe.reset()
        roadblock_state.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        self.subject = os.path.join(root, "subject")
        self.autobug = os.path.join(root, "autobug")
        write_script(self.subject, FAKE_SUBJECT)
        write_script(self.autobug, FAKE_AUTOBUG)
        self.seed = os.path.join(root, "seed")
        with open(self.seed, "wb") as f:
            f.write(b"hello world")
        self.agent_queue = os.path.join(root, "agent_queue")
        os.makedirs(self.agent_queue)
        self.log_path = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="t", source_code_dir=self.src_dir)
        names = ("dictionary_stage", "input_independence_check", "context_escalation",
                 "interesting_conds", "cond_status", "fuzzer_seed_queue", "agent_solver_stats",
                 "agent_seed_queue", "current_agent_input_id", "agent_mode", "llm_io_dir",
                 "TRIM_TRACE")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.TRIM_TRACE = False   # the fake trace is the input, not AutoTrace lines
        globals.dictionary_stage = True
        globals.input_independence_check = False
        globals.context_escalation = False
        globals.agent_seed_queue = self.agent_queue
        globals.current_agent_input_id = 0
        globals.agent_mode = "running"
        globals.llm_io_dir = ""
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"
        self.cwd = os.getcwd()
        os.chdir(root)

    def tearDown(self):
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        dict_stage.reset()
        self.tmp.cleanup()

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f]

    def save_seed(self, data):
        sid = globals.current_agent_input_id
        with open(os.path.join(self.agent_queue, "id:%06d,x" % sid), "wb") as f:
            f.write(data)
        globals.current_agent_input_id += 1
        return sid

    def stage(self, slice_text=SLICE):
        return dict_stage.run_stage(self.cond, self.seed, slice_text, {1}, self.autobug,
                                    self.src_dir, self.subject, "@@", self.save_seed)


class StageTest(Base):
    def test_flip_is_queued_and_logged_as_dict_when_afl_imports_it(self):
        self.assertTrue(self.stage())
        with open(os.path.join(self.agent_queue, "id:000000,x"), "rb") as f:
            self.assertIn(b"MAGIC", f.read())
        self.assertIn(self.cond, dict_stage.excluded())
        self.assertEqual(self.records(), [])          # pending until AFL's verdict
        llm_log.resolve_imported(0)
        rec = self.records()[0]
        self.assertEqual((rec["decision"], rec["reason"], rec["result"]), ("dict", "stalled", "solved"))
        self.assertIsNone(rec["model"])
        self.assertEqual(rec["input_tokens"] + rec["output_tokens"], 0)
        self.assertEqual(dict_stage.excluded(), set())

    def test_no_flip_writes_unsolved_at_once_and_runs_once(self):
        self.assertFalse(self.stage("int f() { return x == 12; }"))
        rec = self.records()
        self.assertEqual([(r["decision"], r["result"]) for r in rec], [("dict", "unsolved")])
        self.assertFalse(self.stage())                # tried already
        self.assertEqual(len(self.records()), 1)

    def test_already_covered_branch_is_not_a_flip(self):
        found, _ = dict_stage.find_flip(self.cond, b"hello", SLICE, {1, 2}, self.autobug,
                                        self.src_dir, self.subject, "@@")
        self.assertIsNone(found)


class SolverTest(Base):
    def setUp(self):
        super().setUp()
        globals.interesting_conds = {self.cond: 0}
        # two seeds: with one seed the original loop retries the condition until it
        # succeeds (original behaviour, kept for the baseline)
        globals.cond_status = {self.cond: {"1": {0, 1}}}
        queue = os.path.join(self.tmp.name, "queue")
        os.makedirs(queue)
        for name in ("id:000000,orig:seed", "id:000001,orig:seed2"):
            with open(os.path.join(queue, name), "wb") as f:
                f.write(b"hello world")
        globals.fuzzer_seed_queue = queue
        globals.agent_solver_stats = os.path.join(self.tmp.name, "solver_stats")
        self.solver = task.Cond_Solver(self.autobug, self.src_dir, self.subject, "@@")
        self.slice_text = SLICE
        self.calls = []

    def run_solver(self):
        def fake_slice(trace, cond, branch, context_level=None):
            path = os.path.join(self.tmp.name, "SLICED_CODE.c")
            with open(path, "w") as f:
                f.write(self.slice_text)
            return path

        def fake_solve(cond, branch, seed_id, attempt=None):
            self.calls.append(cond)
            return False
        with mock.patch.object(self.solver, "collect_trace",
                               return_value=("trace", os.path.join(globals.fuzzer_seed_queue,
                                                                   "id:000000,orig:seed"))), \
                mock.patch.object(self.solver, "slice_code", side_effect=fake_slice), \
                mock.patch.object(self.solver, "solve_cond", side_effect=fake_solve):
            self.solver.run()

    def test_flip_means_no_llm_call_and_the_seed_name_carries_the_condition(self):
        self.run_solver()
        self.assertEqual(self.calls, [])
        names = os.listdir(self.agent_queue)
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("id:000000," + self.cond.replace("/", "+") + ",1"))
        self.assertEqual(globals.interesting_conds[self.cond], -1)
        self.run_solver()                              # waiting for AFL: not selected
        self.assertEqual(self.calls, [])

    def test_no_flip_calls_the_llm_in_the_same_round(self):
        self.slice_text = "return x == 12;"
        self.run_solver()
        self.assertEqual(self.calls, [self.cond, self.cond])   # two seeds, as in the original
        self.assertEqual([r["decision"] for r in self.records()], ["dict"])

    def test_works_with_method_2(self):
        globals.context_escalation = True
        self.slice_text = "return x == 12;"
        self.run_solver()
        self.assertEqual(self.calls, [self.cond, self.cond])

    def test_off_runs_no_stage(self):
        globals.dictionary_stage = False
        with mock.patch.object(input_probe, "run_input") as probe:
            self.run_solver()
        probe.assert_not_called()
        self.assertEqual(self.records(), [])
        self.assertEqual(self.calls[0], self.cond)


class ToolsTest(unittest.TestCase):
    def test_upper_bound_counts_solved_answers_with_new_slice_constants(self):
        with tempfile.TemporaryDirectory() as out:
            io_dir = os.path.join(out, "agent", "llm_io")
            os.makedirs(io_dir)
            os.makedirs(os.path.join(out, "master", "queue"))
            open(os.path.join(out, "master", "queue", "id:000005,sync:agent,src:000000"), "w").close()

            def call(n, seed_id, answer, seed=b"hello"):
                prompt_text = ("===== user =====\nThe sliced code is as follows:\n```" + SLICE +
                               "```\n\nThe provided input is as follows:\n```" + repr(seed) +
                               "```\n\n")
                with open(os.path.join(io_dir, "call_%06d_prompt.txt" % n), "w") as f:
                    f.write(prompt_text)
                with open(os.path.join(io_dir, "call_%06d_response.txt" % n), "w") as f:
                    f.write("```my_answer: " + repr(answer) + "```")
                meta = {"call_id": n, "solving_target": "t"}
                if seed_id is not None:
                    meta["agent_seed_id"] = seed_id
                with open(os.path.join(io_dir, "call_%06d_meta.json" % n), "w") as f:
                    json.dump(meta, f)
            call(1, 0, b"MAGIC hello")       # solved, uses a new constant
            call(2, 1, b"MAGIC")             # unsolved, uses a new constant
            call(3, None, b"")               # no input
            proc = subprocess.run([sys.executable, os.path.join(AGENT, "tools", "dict_upper_bound.py"),
                                   out], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("saved calls: 3, with an input: 2, solved: 1", proc.stdout)
            self.assertIn("solved calls using a new slice constant: 1 (100.0% of solved)", proc.stdout)

    def test_stage_can_be_tried_alone_without_binaries(self):
        with tempfile.TemporaryDirectory() as d:
            s, seed = os.path.join(d, "s.c"), os.path.join(d, "seed")
            with open(s, "w") as f:
                f.write(SLICE)
            with open(seed, "wb") as f:
                f.write(b'{"a": 1}')
            proc = subprocess.run([sys.executable, os.path.join(AGENT, "dict_stage.py"),
                                   "--slice", s, "--seed", seed], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("str: b'MAGIC'", proc.stdout)
            self.assertIn("text seed", proc.stdout)


if __name__ == "__main__":
    unittest.main()
