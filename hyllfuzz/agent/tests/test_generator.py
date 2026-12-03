"""
Unit tests for method 5 (generator.py and its use in prompt.py and task.py).
Generator programs really run in the sandboxed subprocess; autobug, the
program under test and the LLM are faked.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import generator  # noqa: E402
import globals  # noqa: E402
import llm_log  # noqa: E402
import prompt  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_input_probe import FAKE_SUBJECT, write_script  # noqa: E402

PROGRAM = """
def generate(rng):
    return b"MAGIC" if rng.random() < 0.3 else bytes([rng.randrange(97, 123)]) * 3
"""

# parse.c:42 takes branch 2 only if the input contains "MAGIC"
FAKE_AUTOBUG = """#!/usr/bin/env python3
import sys
src, trace = sys.argv[2], sys.argv[3]
flip = b"MAGIC" in open(trace, "rb").read()
open("BRANCH.dump", "w").write(f"{src}/parse.c:42 [{2 if flip else 1}]/2\\n")
"""


def response(code):
    return "Here it is:\n```python\n" + code + "\n```\nDone."


class ProgramTest(unittest.TestCase):
    def test_extract_takes_the_block_that_defines_generate(self):
        text = "```\nprint(1)\n```\n```python\nimport os\ndef generate(rng):\n    return b'x'\n```"
        self.assertIn("def generate", generator.extract_program(text))
        self.assertIsNone(generator.extract_program("```my_answer: b'x'```"))
        self.assertIsNone(generator.extract_program(""))

    def test_run_gives_distinct_varied_inputs(self):
        inputs = generator.run_program(PROGRAM, count=32, seed=1)
        self.assertIn(b"MAGIC", inputs)
        self.assertGreater(len(inputs), 3)
        self.assertEqual(len(inputs), len(set(inputs)))

    def test_bad_programs_never_raise(self):
        self.assertEqual(generator.run_program("def generate(rng):\n    raise ValueError()"), [])
        self.assertEqual(generator.run_program("syntax error here"), [])
        self.assertEqual(generator.run_program("def generate(rng):\n    return 42"), [])
        self.assertEqual(generator.run_program("def generate(rng):\n    return 'ab'", count=2), [b"ab"])
        with mock.patch.object(globals, "GEN_MAX_INPUT_BYTES", 4):
            self.assertEqual(generator.run_program("def generate(rng):\n    return b'x' * 10"), [])

    def test_infinite_loop_is_stopped_and_keeps_earlier_inputs(self):
        code = ("import time\n"
                "def generate(rng):\n"
                "    if rng.random() < 2 and getattr(generate, 'n', 0) >= 2:\n"
                "        while True: pass\n"
                "    generate.n = getattr(generate, 'n', 0) + 1\n"
                "    return bytes([generate.n])\n")
        with mock.patch.object(globals, "GEN_TIMEOUT_SEC", 2):
            self.assertEqual(generator.run_program(code), [b"\x01", b"\x02"])

    def test_program_runs_in_its_own_directory_without_the_agent_env(self):
        code = ("import os\n"
                "def generate(rng):\n"
                "    return (os.getcwd() + '|' + os.environ.get('SECRET', '-')).encode()\n")
        with mock.patch.dict(os.environ, {"SECRET": "token"}):
            out = generator.run_program(code, count=1)[0].decode()
        self.assertNotIn(os.getcwd(), out)
        self.assertTrue(out.endswith("|-"))

    def test_choose_prefers_a_new_branch_input(self):
        self.assertEqual(generator.choose([b"a", b"MAGIC"], lambda d: d == b"MAGIC"), b"MAGIC")
        self.assertEqual(generator.choose([b"a", b"b"], lambda d: False), b"a")
        self.assertIsNone(generator.choose([], lambda d: True))
        with mock.patch.object(globals, "GEN_CHECK_MAX", 1):
            self.assertEqual(generator.choose([b"a", b"MAGIC"], lambda d: d == b"MAGIC"), b"a")


class PromptTest(unittest.TestCase):
    def test_generator_prompt_replaces_only_the_answer_instruction(self):
        with tempfile.TemporaryDirectory() as d:
            s, seed = os.path.join(d, "s.c"), os.path.join(d, "seed")
            with open(s, "w") as f:
                f.write("assert(x);")
            with open(seed, "wb") as f:
                f.write(b"x")
            original = prompt.prepare_prompt(s, seed)
        changed = generator.generator_prompt(original)
        self.assertIn(generator.ORIGINAL_INSTRUCTION, original)
        self.assertNotIn("my_answer", changed)
        self.assertIn("generate(rng)", changed)
        self.assertEqual(changed.replace(generator.INSTRUCTION, generator.ORIGINAL_INSTRUCTION),
                         original)


class SolverTest(unittest.TestCase):
    def setUp(self):
        roadblock_state.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        self.subject = os.path.join(root, "subject")
        self.autobug = os.path.join(root, "autobug")
        write_script(self.subject, FAKE_SUBJECT)
        write_script(self.autobug, FAKE_AUTOBUG)
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"
        self.queue = os.path.join(root, "agent_queue")
        os.makedirs(self.queue)
        self.seed = os.path.join(root, "seed")
        with open(self.seed, "wb") as f:
            f.write(b"abc")
        names = ("generator_mode", "lookahead", "context_escalation", "dictionary_stage",
                 "input_independence_check", "agent_seed_queue", "current_agent_input_id",
                 "agent_mode", "llm_io_dir", "agent_solver_stats", "agent_output_dir", "cond_status")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.generator_mode = True
        for n in ("lookahead", "context_escalation", "dictionary_stage", "input_independence_check"):
            setattr(globals, n, False)
        globals.agent_seed_queue = self.queue
        globals.current_agent_input_id = 0
        globals.agent_mode = "running"
        globals.llm_io_dir = ""
        globals.agent_output_dir = os.path.join(root, "agent")
        globals.agent_solver_stats = os.path.join(root, "solver_stats")
        globals.cond_status = {self.cond: {"1": {0}}}
        self.log = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log, run_id="t", source_code_dir=self.src_dir)
        self.solver = task.Cond_Solver(self.autobug, self.src_dir, self.subject, "@@")
        self.cwd = os.getcwd()
        os.chdir(root)

    def tearDown(self):
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        roadblock_state.reset()
        self.tmp.cleanup()

    def solve(self, text, attempt=None):
        self.prompts = []
        real_run = subprocess.run

        def fake_run(command, **kwargs):
            if command[0] == self.autobug and command[1] == "flip-branch":
                out = command[command.index("--output") + 1]
                with open(out, "w") as f:
                    f.write('assert(strstr(s, "MAGIC"));    /* BRANCH LOCATION */\n')
                return subprocess.CompletedProcess(command, 0, b"", b"")
            if command[0] == "claude":
                self.prompts.append(kwargs.get("input"))
                payload = {"type": "result", "subtype": "success", "is_error": False,
                           "result": text, "usage": {"input_tokens": 10, "output_tokens": 50}}
                return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")
            return real_run(command, **kwargs)
        with mock.patch.object(self.solver, "collect_trace", return_value=("trace", self.seed)), \
                mock.patch.object(subprocess, "run", side_effect=fake_run):
            return self.solver.solve_cond(self.cond, [1], 0, attempt)

    def queued(self):
        names = os.listdir(self.queue)
        if not names:
            return None
        with open(os.path.join(self.queue, names[0]), "rb") as f:
            return f.read()

    def test_queues_the_generated_input_that_flips_the_branch(self):
        self.assertTrue(self.solve(response(PROGRAM)))
        self.assertIn("generate(rng)", self.prompts[0])
        self.assertEqual(self.queued(), b"MAGIC")
        self.assertEqual(len(os.listdir(self.queue)), 1)        # one seed per call
        saved = os.listdir(os.path.join(globals.agent_output_dir, "generators"))
        self.assertEqual(saved, ["call_%06d.py" % globals.llm_call_id])

    def test_without_a_flip_the_first_input_is_queued_like_the_original(self):
        self.assertTrue(self.solve(response("def generate(rng):\n    return b'zz'")))
        self.assertEqual(self.queued(), b"zz")

    def test_missing_or_broken_program_is_a_counted_bad_answer(self):
        globals.context_escalation = True
        attempt = roadblock_state.Attempt(self.cond)
        self.assertFalse(self.solve("```my_answer: b'MAGIC'```", attempt))
        self.assertEqual(attempt.outcome, "bad_answer")
        self.assertFalse(self.solve(response("def generate(rng):\n    raise KeyError()"),
                                    roadblock_state.Attempt(self.cond)))
        self.assertEqual(roadblock_state.attempts_of(self.cond), 2)
        with open(self.log) as f:
            self.assertEqual([json.loads(l)["result"] for l in f], ["error", "error"])

    def test_off_uses_the_original_prompt_and_answer(self):
        globals.generator_mode = False
        self.assertTrue(self.solve("```my_answer: b'MAGIC'```"))
        self.assertIn("my_answer", self.prompts[0])
        self.assertNotIn("generate(rng)", self.prompts[0])
        self.assertEqual(self.queued(), b"MAGIC")


if __name__ == "__main__":
    unittest.main()
