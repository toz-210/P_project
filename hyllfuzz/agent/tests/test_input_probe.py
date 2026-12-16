"""
Unit tests for method 3 (input_probe.py and its use in task.py).
The program under test and autobug are small fake scripts; the LLM is never called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import random
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import input_probe  # noqa: E402
import llm_log  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402

# The fake AutoTrace build copies its input into the trace file.
FAKE_SUBJECT = """#!/usr/bin/env python3
import os, sys
last = sys.argv[-1] if len(sys.argv) > 1 else ""
data = open(last, "rb").read() if os.path.isfile(last) else sys.stdin.buffer.read()
open(os.environ["TRACE_DUMP"], "wb").write(data)
"""

# The fake autobug reads the trace (= the input) and writes BRANCH.dump to its CWD.
# parse.c:42 takes branch 1 if the input starts with "x", else branch 2 ("dependent"),
# or always branch 1 ("independent"); main.c:7 always depends on the second byte.
FAKE_AUTOBUG = """#!/usr/bin/env python3
import os, sys
cmd, src, trace = sys.argv[1], sys.argv[2], sys.argv[3]
assert cmd == "get-branch"
data = open(trace, "rb").read()
mode = os.environ.get("FAKE_MODE", "dependent")
lines = []
if mode != "unreached":
    branch = 1 if (mode == "independent" or data[:1] == b"x") else 2
    lines.append(f"{src}/parse.c:42 [{branch}]/2")
lines.append(f"{src}/main.c:7 [{1 if data[1:2] == b'y' else 2}]/2")
open("BRANCH.dump", "w").write("\\n".join(lines) + "\\n")
"""


def write_script(path, body):
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


class Base(unittest.TestCase):
    def setUp(self):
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
            f.write(b"xyzw1234")
        self.log_path = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="t", source_code_dir=self.src_dir)
        names = ("input_independence_check", "context_escalation", "interesting_conds",
                 "cond_status", "fuzzer_seed_queue", "agent_solver_stats", "PROBE_MUTANTS",
                 "TRIM_TRACE", "PROBE_RULE")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.TRIM_TRACE = False   # the fake trace is the input, not AutoTrace lines
        globals.PROBE_RULE = "mutants"   # the queue rule is tested in test_queue_rule.py
        globals.input_independence_check = True
        globals.context_escalation = False
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"
        self.cwd = os.getcwd()
        self.run_dir = os.path.join(root, "run")
        os.makedirs(self.run_dir)
        os.chdir(self.run_dir)
        self.env = mock.patch.dict(os.environ, {"FAKE_MODE": "dependent"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        input_probe.reset()
        roadblock_state.reset()
        self.tmp.cleanup()

    def mode(self, mode):
        os.environ["FAKE_MODE"] = mode

    def check(self, args="@@"):
        return input_probe.check(self.cond, self.seed, self.autobug, self.src_dir,
                                 self.subject, args, rng=random.Random(1))

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f]


class JudgeTest(unittest.TestCase):
    def test_rules(self):
        a, b = frozenset({1}), frozenset({2})
        self.assertTrue(input_probe.judge("c", a, [a, a, None]))
        self.assertFalse(input_probe.judge("c", a, [a, b]))
        self.assertIsNone(input_probe.judge("c", a, [a, None, None]))   # too few reached
        self.assertIsNone(input_probe.judge("c", None, [a, a]))         # seed does not reach

    def test_mutate_changes_at_most_max_bytes_and_keeps_length(self):
        rng = random.Random(0)
        for _ in range(50):
            out = input_probe.mutate(b"abcdefghijklmnop", rng)
            self.assertEqual(len(out), 16)
            self.assertLessEqual(sum(x != y for x, y in zip(out, b"abcdefghijklmnop")),
                                 globals.PROBE_MAX_BYTES)

    def test_norm_key(self):
        self.assertEqual(input_probe.norm_key("a/../b/f.c:3", "/nonexistent"),
                         "/nonexistent/b/f.c:3")
        self.assertEqual(input_probe.norm_key("/nonexistent/f.c:3"), "/nonexistent/f.c:3")


class RunInputTest(Base):
    def test_reads_branches_for_each_argument_form_and_keeps_the_cwd_clean(self):
        for args in ("@@", "-q @@", None, "-q"):
            taken = input_probe.run_input(self.autobug, self.src_dir, self.subject, args, b"xa")
            self.assertEqual(taken[input_probe.norm_key(self.cond)], frozenset({1}), args)
        self.assertEqual(os.listdir(self.run_dir), [])   # no BRANCH.dump / trace left here

    def test_relative_source_dir_gives_the_same_keys(self):
        rel = os.path.relpath(self.src_dir, self.run_dir)
        taken = input_probe.run_input(self.autobug, rel, self.subject, "@@", b"xa")
        self.assertIn(input_probe.norm_key(self.cond), taken)

    def test_failing_autobug_returns_none(self):
        write_script(self.autobug, "#!/bin/sh\nexit 1\n")
        self.assertIsNone(input_probe.run_input(self.autobug, self.src_dir, self.subject, "@@", b"x"))


class CheckTest(Base):
    def test_input_independent_is_deferred_once_with_a_record(self):
        self.mode("independent")
        self.assertTrue(self.check())
        self.assertIn(self.cond, input_probe.deferred())
        self.assertFalse(self.check())                   # checked once only
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["decision"], "defer")
        self.assertEqual(records[0]["reason"], "input_independent")
        self.assertEqual(records[0]["roadblock"], "parse.c:42")
        self.assertIsNone(records[0]["result"])
        self.assertIsNone(records[0]["model"])

    def test_input_dependent_is_not_deferred(self):
        self.assertFalse(self.check())
        self.assertTrue(input_probe.is_checked(self.cond))
        self.assertEqual(input_probe.deferred(), set())
        self.assertEqual(self.records(), [])

    def test_unreached_or_empty_seed_is_undecided_and_not_deferred(self):
        self.mode("unreached")
        self.assertFalse(self.check())
        input_probe.reset()
        with open(self.seed, "wb"):
            pass
        self.assertFalse(self.check())
        self.assertEqual(input_probe.deferred(), set())
        self.assertEqual(self.records(), [])


class SolverTest(Base):
    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.src_dir, "main.c") + ":7"
        globals.interesting_conds = {self.cond: 3, self.other: 0}
        globals.cond_status = {self.cond: {"1": {0}}, self.other: {"1": {0}}}
        queue = os.path.join(self.tmp.name, "queue")
        os.makedirs(queue)
        with open(self.seed, "rb") as f, open(os.path.join(queue, "id:000000,orig:seed"), "wb") as g:
            g.write(f.read())
        globals.fuzzer_seed_queue = queue
        globals.agent_solver_stats = os.path.join(self.tmp.name, "solver_stats")
        self.solver = task.Cond_Solver(self.autobug, self.src_dir, self.subject, "@@")
        self.solved = []

    def run_solver(self):
        def fake_solve(cond, branch, seed_id, attempt=None):
            self.solved.append(cond)
            return True
        with mock.patch.object(self.solver, "solve_cond", side_effect=fake_solve):
            self.solver.run()

    def test_deferred_roadblock_gets_no_call_and_others_go_first(self):
        self.mode("independent")
        self.run_solver()                     # parse.c:42 has the top score: checked, deferred
        self.assertEqual(self.solved, [])
        self.run_solver()                     # main.c:7 goes first now
        self.assertEqual(self.solved, [self.other])

    def test_deferred_roadblock_is_still_selected_when_nothing_else_is_left(self):
        self.mode("independent")
        self.run_solver()
        del globals.interesting_conds[self.other]
        self.run_solver()
        self.assertEqual(self.solved, [self.cond])

    def test_dependent_roadblock_is_called(self):
        self.run_solver()
        self.assertEqual(self.solved, [self.cond])

    def test_works_with_method_2(self):
        globals.context_escalation = True
        self.mode("independent")
        self.run_solver()
        self.assertEqual(self.solved, [])
        self.run_solver()
        self.assertEqual(self.solved, [self.other])

    def test_off_runs_no_probe(self):
        globals.input_independence_check = False
        self.mode("independent")
        with mock.patch.object(input_probe, "run_input") as probe:
            self.run_solver()
        probe.assert_not_called()
        self.assertEqual(self.solved, [self.cond])
        self.assertEqual(self.records(), [])


if __name__ == "__main__":
    unittest.main()
