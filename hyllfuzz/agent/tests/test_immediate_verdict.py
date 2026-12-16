"""
Unit tests for method 2's immediate verdict (roadblock_state.Attempt.verify /
on_verified, prompt.py, task.Cond_Solver.make_verifier and run_escalating).
The CLI is faked; autobug and the program under test are fakes too.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import os
import random
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globals  # noqa: E402
import input_probe  # noqa: E402
import llm_log  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402
import test_fast_check  # noqa: E402
import test_roadblock_state  # noqa: E402
from test_roadblock_state import GOOD, NO_ANSWER  # noqa: E402


class ImmediateBase(test_roadblock_state.SolverBase):
    """The solver of test_roadblock_state with the immediate verdict on and a
    scripted verifier: `self.verdicts` is popped per generated input."""

    def setUp(self):
        super().setUp()
        globals.M2_IMMEDIATE_VERDICT = True
        self.verdicts = []
        self.verified = []

        def make_verifier(cond_key, seed_id):
            def verify(path):
                with open(path, "rb") as f:
                    self.verified.append(f.read())
                v = self.verdicts.pop(0)
                if isinstance(v, Exception):
                    raise v
                return v
            return verify
        self.patch = mock.patch.object(self.solver, "make_verifier", side_effect=make_verifier)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        super().tearDown()

    def levels(self):
        """Context level of each slice command (from its --context/--window)."""
        out = []
        for c in self.commands:
            window = c[c.index("--window") + 1]
            out.append({"3": 0, "10": 1, "20": 2}[window])
        return out

    def calls(self):
        return [r for r in self.records() if r["decision"] == "call"]


class RetryTest(ImmediateBase):
    def test_not_flipped_five_times_climbs_levels_in_one_round_then_skips(self):
        self.verdicts = [False] * 5
        self.run_solver(GOOD)
        self.assertEqual(self.levels(), [0, 1, 2, 2, 2])
        self.assertEqual(len(self.verified), 5)
        self.assertEqual(self.verified[0], b"ABC")          # the saved input itself
        self.assertTrue(roadblock_state.is_skipped(self.cond))
        skips = [r for r in self.records() if r["decision"] == "skip"]
        self.assertEqual(len(skips), 1)
        self.assertEqual(skips[0]["reason"], "repeated_fail")
        self.assertEqual(globals.interesting_conds[self.cond], 0)   # no -1 for a skip
        self.assertIn(self.cond, roadblock_state.excluded())
        # every call stays in the log, waiting for AFL's verdict as before
        self.assertEqual(llm_log.pending_count(), 5)
        self.assertEqual(len(os.listdir(self.queue)), 5)

    def test_flip_on_the_third_call_ends_the_round_and_resets(self):
        self.verdicts = [False, False, True]
        self.run_solver(GOOD)
        self.assertEqual(self.levels(), [0, 1, 2])
        self.assertEqual(roadblock_state.attempts_of(self.cond), 0)
        self.assertEqual(roadblock_state.level_of(self.cond), 0)
        self.assertFalse(roadblock_state.is_skipped(self.cond))
        self.assertEqual(globals.interesting_conds[self.cond], -1)  # as the original
        self.assertNotIn(self.cond, roadblock_state.excluded())     # nothing waits
        self.assertEqual([r for r in self.records() if r["decision"] == "skip"], [])

    def test_flip_at_once_is_one_call(self):
        self.verdicts = [True]
        self.run_solver(GOOD)
        self.assertEqual(len(self.commands), 1)

    def test_same_seed_for_every_retry(self):
        seeds = []
        real = self.solver.solve_cond

        def spy(cond, branch, seed_id, attempt=None):
            seeds.append(seed_id)
            return real(cond, branch, seed_id, attempt)
        self.verdicts = [False, False, True]
        with mock.patch.object(self.solver, "solve_cond", side_effect=spy):
            self.run_solver(GOOD)
        self.assertEqual(len(set(seeds)), 1)

    def test_context_level_is_logged_per_call(self):
        self.verdicts = [False, True]
        self.run_solver(GOOD)
        llm_log.flush_pending()      # call records are written when AFL's verdict is known
        self.assertEqual([r["context_level"] for r in self.calls()], [0, 1])

    def test_bad_answer_still_moves_to_the_next_seed(self):
        self.run_solver(NO_ANSWER)
        self.assertEqual(len(self.commands), 2)              # two seeds, no retry loop
        self.assertEqual(self.verified, [])
        self.assertEqual(roadblock_state.attempts_of(self.cond), 2)

    def test_environment_error_ends_the_round(self):
        self.run_solver(side_effect=subprocess.TimeoutExpired("claude", 1))
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(roadblock_state.attempts_of(self.cond), 0)

    def test_failed_verifier_falls_back_to_waiting_for_afl(self):
        self.verdicts = [RuntimeError("boom")]
        self.run_solver(GOOD)
        self.assertEqual(len(self.commands), 1)
        self.assertIn(self.cond, roadblock_state.excluded())     # pending, as before
        self.assertEqual(roadblock_state.attempts_of(self.cond), 0)

    def test_switch_off_waits_for_afl(self):
        globals.M2_IMMEDIATE_VERDICT = False
        self.patch.stop()
        self.run_solver(GOOD)
        self.patch.start()
        self.assertEqual(len(self.commands), 1)
        self.assertIn(self.cond, roadblock_state.excluded())
        self.assertEqual(self.verified, [])

    def test_method_2_off_is_the_original(self):
        globals.context_escalation = False
        self.run_solver(GOOD)
        self.assertEqual(self.verified, [])
        self.solver.make_verifier.assert_not_called()
        self.assertEqual(self.commands[0][-2:], ["--window", "10"])
        self.assertTrue(all(r["context_level"] is None for r in self.records()))
        self.assertEqual(roadblock_state.excluded(), set())


class MakeVerifierTest(test_fast_check.Base):
    """make_verifier with input_probe.Prober on the fake AutoTrace build: parse.c:42
    takes branch 1 for inputs starting with "x", else branch 2."""

    def setUp(self):
        super().setUp()
        self.saved_m2 = {n: getattr(globals, n)
                         for n in ("M2_IMMEDIATE_VERDICT", "fuzzer_seed_queue", "cond_status")}
        globals.M2_IMMEDIATE_VERDICT = True
        self.queue = os.path.join(self.tmp.name, "queue")
        os.makedirs(self.queue)
        with open(os.path.join(self.queue, "id:000003,orig:s"), "wb") as f:
            f.write(b"ya0")                                   # takes branch 2
        globals.fuzzer_seed_queue = self.queue
        globals.cond_status = {self.cond: {"2": {3}}}
        self.solver = task.Cond_Solver(self.autobug, self.src_dir, self.subject, "@@")

    def tearDown(self):
        for n, v in self.saved_m2.items():
            setattr(globals, n, v)
        super().tearDown()

    def write(self, data):
        path = os.path.join(self.tmp.name, "cand")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_flip_and_no_flip(self):
        verify = self.solver.make_verifier(self.cond, 3)
        self.assertFalse(verify(self.write(b"yb1")))          # seed's path, fast check
        self.assertTrue(verify(self.write(b"xb1")))           # branch 1: not covered yet
        self.assertFalse(verify(self.write(b"nb1")))          # does not reach it

    def test_off_gives_none(self):
        globals.M2_IMMEDIATE_VERDICT = False
        self.assertIsNone(self.solver.make_verifier(self.cond, 3))


if __name__ == "__main__":
    unittest.main()
