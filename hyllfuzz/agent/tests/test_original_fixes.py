"""
Tests for the three fixes to original HyLLfuzz behavior, applied to both the
hyllfuzz and smart groups (project_docs/decisions.md, 2026-12-03):
  1. no false plateau while AFL reports last_path 0;
  2. the monitor loops pause instead of keeping a core busy;
  3. a JSON answer is queued as the LLM wrote it, not as str(dict).
The LLM and autobug are faked.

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
import llm_log  # noqa: E402
import main  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402


def make_agent(stats_path):
    agent = main.Agent.__new__(main.Agent)
    agent.fuzzer_stats = stats_path
    agent.stop_event = threading.Event()
    agent.last_solving_time = time.time()
    agent.last_analysing_time = time.time()
    return agent


class PlateauTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stats = os.path.join(self.tmp.name, "fuzzer_stats")
        self.agent = make_agent(self.stats)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, start, last):
        with open(self.stats, "w") as f:
            f.write(f"start_time        : {start}\nlast_update       : {start}\n"
                    f"last_path         : {last}\nafl_version       : 2.57b\n")

    def test_last_path_0_counts_from_the_start(self):
        now = int(time.time())
        self.write(now - 30, 0)
        self.assertFalse(self.agent.if_fuzzer_stuck(now))      # original: True
        self.write(now - 200, 0)
        self.assertTrue(self.agent.if_fuzzer_stuck(now))       # no path for 200 s

    def test_recent_and_old_last_path(self):
        now = int(time.time())
        self.write(now - 1000, now - 10)
        self.assertFalse(self.agent.if_fuzzer_stuck(now))
        self.write(now - 1000, now - 100)
        self.assertTrue(self.agent.if_fuzzer_stuck(now))

    def test_missing_or_partial_stats_is_not_stuck(self):
        self.assertFalse(self.agent.if_fuzzer_stuck(time.time()))
        with open(self.stats, "w") as f:
            f.write("start_time        : 12")
        self.assertFalse(self.agent.if_fuzzer_stuck(time.time()))


class MonitorLoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = globals.agent_solver_stats
        globals.agent_solver_stats = os.path.join(self.tmp.name, "solver_stats")

    def tearDown(self):
        globals.agent_solver_stats = self.saved
        self.tmp.cleanup()

    def test_plateau_monitor_pauses(self):
        # the original checked fuzzer_stats hundreds of thousands of times a second
        agent = make_agent(os.path.join(self.tmp.name, "missing"))
        agent.last_solving_time = 0
        calls = []
        agent.if_fuzzer_stuck = lambda t: calls.append(t) or False
        thread = threading.Thread(target=agent.monitor_coverage_plateau)
        thread.start()
        time.sleep(1.5)
        agent.stop_event.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertLessEqual(len(calls), 3)

    def test_seed_monitor_pauses(self):
        agent = make_agent(os.path.join(self.tmp.name, "missing"))
        waits = []
        real_wait = agent.stop_event.wait
        agent.stop_event.wait = lambda s=None: waits.append(s) or real_wait(s)
        thread = threading.Thread(target=agent.monitor_seed_queue)
        thread.start()
        time.sleep(1.5)
        agent.stop_event.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(waits)
        self.assertLessEqual(len(waits), 3)


def fake_response(answer):
    return {"type": "result", "subtype": "success", "is_error": False,
            "result": "```my_answer: " + answer + "```", "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5}}


class AnswerTest(unittest.TestCase):
    def setUp(self):
        roadblock_state.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        self.cond = os.path.join(self.src_dir, "parse.c") + ":4"
        self.queue = os.path.join(root, "agent_queue")
        os.makedirs(self.queue)
        self.seed = os.path.join(root, "seed")
        with open(self.seed, "wb") as f:
            f.write(b'{"b": 2}')
        names = ("lookahead", "context_escalation", "dictionary_stage", "input_independence_check",
                 "generator_mode", "agent_seed_queue", "current_agent_input_id", "agent_mode",
                 "llm_io_dir", "agent_solver_stats")
        self.saved = {n: getattr(globals, n) for n in names}
        for n in ("lookahead", "context_escalation", "dictionary_stage",
                  "input_independence_check", "generator_mode"):
            setattr(globals, n, False)
        globals.agent_seed_queue = self.queue
        globals.current_agent_input_id = 0
        globals.agent_mode = "running"
        globals.llm_io_dir = ""
        globals.agent_solver_stats = os.path.join(root, "solver_stats")
        llm_log.init(os.path.join(root, "llm_calls.jsonl"), run_id="t", source_code_dir=self.src_dir)
        self.solver = task.Cond_Solver("autobug", self.src_dir, "subj", "@@")
        self.cwd = os.getcwd()
        os.chdir(root)

    def tearDown(self):
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        roadblock_state.reset()
        self.tmp.cleanup()

    def queued_for(self, answer):
        def fake_run(command, **kwargs):
            if command[0] == "autobug":
                out = command[command.index("--output") + 1]
                with open(out, "w") as f:
                    f.write("assert(x);    /* BRANCH LOCATION */\n")
                return subprocess.CompletedProcess(command, 0, b"", b"")
            return subprocess.CompletedProcess(command, 0, json.dumps(fake_response(answer)), "")
        before = set(os.listdir(self.queue))
        with mock.patch.object(self.solver, "collect_trace", return_value=("trace", self.seed)), \
                mock.patch.object(subprocess, "run", side_effect=fake_run):
            self.assertTrue(self.solver.solve_cond(self.cond, [1], 0))
        (name,) = set(os.listdir(self.queue)) - before
        with open(os.path.join(self.queue, name), "rb") as f:
            return f.read()

    def test_json_object_answer_is_kept_as_written(self):
        self.assertEqual(self.queued_for('{"a": 1, "ok": true}'), b'{"a": 1, "ok": true}')
        self.assertEqual(self.queued_for('{"a": 1}'), b'{"a": 1}')     # original: {'a': 1}
        self.assertEqual(self.queued_for('[1, 2]'), b'[1, 2]')

    def test_bytes_and_str_literals_behave_as_before(self):
        self.assertEqual(self.queued_for("b'\\x00ab'"), b"\x00ab")
        self.assertEqual(self.queued_for("'text'"), b"text")
        self.assertEqual(self.queued_for("not a literal"), b"not a literal")


if __name__ == "__main__":
    unittest.main()
