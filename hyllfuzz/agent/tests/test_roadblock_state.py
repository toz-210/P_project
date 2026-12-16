"""
Unit tests for method 2 (roadblock_state.py and its use in prompt.py, llm_log.py
and task.py). The CLI and autobug are never run.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import llm_client  # noqa: E402
import llm_log  # noqa: E402
import prompt  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402

GOOD = {"type": "result", "subtype": "success", "is_error": False,
        "result": "```my_answer: b'ABC'```", "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 5}}
NO_ANSWER = dict(GOOD, result="I cannot do this.")


def cli(payload):
    return subprocess.CompletedProcess(args=["claude"], returncode=0,
                                       stdout=json.dumps(payload), stderr="")


class Base(unittest.TestCase):
    def setUp(self):
        roadblock_state.reset()
        llm_client._cooldown_until = 0.0
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        self.queue = os.path.join(root, "queue")
        os.makedirs(self.src_dir)
        os.makedirs(self.queue)
        self.log_path = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="t", source_code_dir=self.src_dir)
        self.slice = os.path.join(root, "SLICED_CODE.c")
        with open(self.slice, "w") as f:
            f.write("assert(x);\n")
        self.seed = os.path.join(root, "seed")
        with open(self.seed, "wb") as f:
            f.write(b"x")
        names = ("agent_seed_queue", "current_agent_input_id", "llm_io_dir", "agent_mode",
                 "context_escalation", "llm_rate_limit_cooldown_sec", "interesting_conds",
                 "cond_status", "M2_IMMEDIATE_VERDICT")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.agent_seed_queue = self.queue
        globals.current_agent_input_id = 0
        globals.llm_io_dir = ""
        globals.agent_mode = "running"
        globals.context_escalation = True
        globals.llm_rate_limit_cooldown_sec = 60
        # these tests are about waiting for AFL's verdict (test_immediate_verdict.py)
        globals.M2_IMMEDIATE_VERDICT = False
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(globals, n, v)
        roadblock_state.reset()
        self.tmp.cleanup()

    def call(self, payload=None, side_effect=None):
        """One LLM call on self.cond through prompt.py; returns the Attempt."""
        attempt = roadblock_state.Attempt(self.cond)
        with mock.patch.object(llm_client.subprocess, "run", return_value=cli(payload) if payload else None,
                               side_effect=side_effect):
            prompt.generate_input_to_cond(self.slice, self.seed, "t,1", 1, self.cond, attempt=attempt)
        return attempt

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f]


class LevelTest(Base):
    def test_slice_args_per_level_and_level_1_is_the_original(self):
        self.assertEqual(roadblock_state.slice_args(0),
                         ["--window", "3", "--context=false", "--tokens", "300"])
        self.assertEqual(roadblock_state.slice_args(1),
                         ["--window", "10", "--context=true", "--tokens", "1000"])
        self.assertEqual(roadblock_state.slice_args(2),
                         ["--window", "20", "--context=true", "--tokens", "3000"])

    def test_starts_at_0_rises_per_counted_failure_and_stops_at_2(self):
        levels = []
        for _ in range(4):
            levels.append(self.call(NO_ANSWER).level)
        self.assertEqual(levels, [0, 1, 2, 2])
        self.assertEqual([r["context_level"] for r in self.records() if r["decision"] == "call"],
                         [0, 1, 2, 2])


class CountingTest(Base):
    def test_bad_answer_is_counted(self):
        a = self.call(NO_ANSWER)
        self.assertEqual(a.outcome, "bad_answer")
        self.assertEqual(roadblock_state.attempts_of(self.cond), 1)

    def test_environment_errors_are_not_counted(self):
        for side_effect in (subprocess.TimeoutExpired("claude", 1), FileNotFoundError("claude"),
                            None):
            roadblock_state.reset()
            payload = None if side_effect else dict(GOOD, result="")  # empty response
            a = self.call(payload, side_effect=side_effect)
            self.assertEqual(a.outcome, "env_error")
            self.assertEqual(roadblock_state.attempts_of(self.cond), 0)
            self.assertEqual(roadblock_state.level_of(self.cond), 0)
            self.assertTrue(roadblock_state.in_cooldown())

    def test_cooldown_ends(self):
        self.call(side_effect=subprocess.TimeoutExpired("claude", 1))
        self.assertFalse(roadblock_state.in_cooldown(now=time.time() + 61))

    def test_unsolved_is_counted_and_solved_resets(self):
        self.call(NO_ANSWER)                       # attempts 1, level 1
        a = self.call(GOOD)                        # pending seed 0
        self.assertEqual(a.outcome, "generated")
        self.assertIn(self.cond, roadblock_state.excluded())
        llm_log.expire_pending(600, now=time.time() + 601)
        self.assertEqual(roadblock_state.attempts_of(self.cond), 2)
        self.assertEqual(roadblock_state.level_of(self.cond), 2)
        self.assertNotIn(self.cond, roadblock_state.excluded())

        self.call(GOOD)                            # pending seed 1
        llm_log.resolve_imported(1, time.time(), 600)
        self.assertEqual(roadblock_state.attempts_of(self.cond), 0)
        self.assertEqual(roadblock_state.level_of(self.cond), 0)
        self.assertEqual([r["result"] for r in self.records()], ["error", "unsolved", "solved"])

    def test_late_import_counts_as_unsolved(self):
        self.call(GOOD)
        llm_log.resolve_imported(0, time.time() + 700, 600)
        self.assertEqual(roadblock_state.attempts_of(self.cond), 1)


class SkipTest(Base):
    def test_fifth_failure_writes_one_skip_and_excludes_the_roadblock(self):
        for _ in range(4):
            self.call(NO_ANSWER)
        self.call(GOOD)
        llm_log.expire_pending(600, now=time.time() + 601)   # 5th counted failure
        self.assertTrue(roadblock_state.is_skipped(self.cond))
        self.assertIn(self.cond, roadblock_state.excluded())
        skips = [r for r in self.records() if r["decision"] == "skip"]
        self.assertEqual(len(skips), 1)
        self.assertEqual(skips[0]["reason"], "repeated_fail")
        self.assertEqual(skips[0]["roadblock"], "parse.c:42")
        self.assertIsNone(skips[0]["context_level"])
        self.assertIsNone(skips[0]["result"])
        # nothing more is counted or written
        roadblock_state.Attempt(self.cond).on_bad_answer()
        self.assertEqual(len([r for r in self.records() if r["decision"] == "skip"]), 1)

    def test_flush_at_the_end_does_not_count(self):
        self.call(GOOD)
        llm_log.flush_pending()
        self.assertEqual(roadblock_state.attempts_of(self.cond), 0)


class SelectionTest(Base):
    def test_excluded_conditions_are_not_selected(self):
        globals.interesting_conds = {"a:1": 5, "b:2": 0}
        self.assertEqual(globals.select_interesting_cond(globals.COND_SELECTION_ALGO.FAVOR,
                                                         excluded={"a:1"}), "b:2")
        self.assertIsNone(globals.select_interesting_cond(globals.COND_SELECTION_ALGO.FAVOR,
                                                          excluded={"a:1", "b:2"}))
        self.assertEqual(globals.select_interesting_cond(globals.COND_SELECTION_ALGO.FAVOR), "a:1")


class SolverBase(Base):
    """task.Cond_Solver with autobug, tracing and the LLM replaced."""

    def setUp(self):
        super().setUp()
        globals.interesting_conds = {self.cond: 0}
        globals.cond_status = {self.cond: {"1": {7, 8}}}
        self.saved_stats = globals.agent_solver_stats
        globals.agent_solver_stats = os.path.join(self.tmp.name, "solver_stats")
        self.solver = task.Cond_Solver("autobug", self.src_dir, "subj", "")
        self.commands = []

        def fake_autobug(command, **kwargs):
            self.commands.append(command)
            out = command[command.index("--output") + 1]
            with open(out, "w") as f:
                f.write("assert(x);\n")
            return subprocess.CompletedProcess(command, 0, b"", b"")
        self.autobug = fake_autobug

    def tearDown(self):
        globals.agent_solver_stats = self.saved_stats
        super().tearDown()

    def run_solver(self, payload=None, side_effect=None, autobug=None):
        cwd = os.getcwd()
        os.chdir(self.tmp.name)
        try:
            autobug = autobug or self.autobug

            # task.py and llm_client.py share the subprocess module: dispatch by command
            def fake_run(command, **kwargs):
                if command[0] == "autobug":
                    return autobug(command, **kwargs)
                if side_effect is not None:
                    raise side_effect
                return cli(payload)
            with mock.patch.object(self.solver, "collect_trace", return_value=("trace", self.seed)), \
                    mock.patch.object(subprocess, "run", side_effect=fake_run):
                self.solver.run()
        finally:
            os.chdir(cwd)


class SolverTest(SolverBase):
    def test_on_uses_level_options_and_keeps_the_condition_after_bad_answers(self):
        self.run_solver(NO_ANSWER)
        self.assertEqual(len(self.commands), 2)           # two seeds, as in the original
        self.assertIn("--context=false", self.commands[0])
        self.assertEqual(self.commands[1][self.commands[1].index("--window") + 1], "10")
        self.assertIn(self.cond, globals.interesting_conds)   # original would remove it
        self.assertEqual(roadblock_state.attempts_of(self.cond), 2)

    def test_on_pending_condition_is_not_selected_again(self):
        self.run_solver(GOOD)
        self.assertEqual(len(self.commands), 1)
        self.run_solver(GOOD)
        self.assertEqual(len(self.commands), 1)

    def test_on_environment_error_ends_the_round_and_pauses(self):
        self.run_solver(side_effect=subprocess.TimeoutExpired("claude", 1))
        self.assertEqual(len(self.commands), 1)
        self.run_solver(GOOD)
        self.assertEqual(len(self.commands), 1)           # cooldown

    def test_on_condition_removed_when_no_seed_can_be_sliced(self):
        def failing(command, **kwargs):
            self.commands.append(command)
            return subprocess.CompletedProcess(command, 1, b"", b"")
        self.run_solver(GOOD, autobug=failing)
        self.assertNotIn(self.cond, globals.interesting_conds)
        self.assertEqual(self.records(), [])

    def test_off_is_the_original(self):
        globals.context_escalation = False
        self.run_solver(NO_ANSWER)
        self.assertEqual(self.commands[0][-2:], ["--window", "10"])
        self.assertNotIn("--tokens", self.commands[0])
        self.assertNotIn(self.cond, globals.interesting_conds)   # original removal
        self.assertTrue(all(r["context_level"] is None for r in self.records()))
        self.assertEqual(roadblock_state.excluded(), set())


class ThreadTest(Base):
    def test_concurrent_results_and_selection_keep_counts(self):
        conds = [f"{self.src_dir}/f.c:{i}" for i in range(50)]
        attempts = [roadblock_state.Attempt(c) for c in conds]

        def report():
            for a in attempts:
                a.on_bad_answer()

        def read():
            for _ in range(200):
                roadblock_state.excluded()

        threads = [threading.Thread(target=report) for _ in range(3)] + \
                  [threading.Thread(target=read) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertTrue(all(roadblock_state.attempts_of(c) == 3 for c in conds))


if __name__ == "__main__":
    unittest.main()
