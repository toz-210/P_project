"""
Unit tests for method 4 (lookahead.py and its use in task.py and prompt.py).
autobug and the LLM are never run.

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

import globals  # noqa: E402
import llm_client  # noqa: E402
import llm_log  # noqa: E402
import lookahead  # noqa: E402
import roadblock_state  # noqa: E402
import task  # noqa: E402

SOURCE = """#include <stdio.h>
/* a { brace in a comment */
int parse(const char *p) {
    if (p[0] != 'M')            /* line 4: the roadblock */
        return -1;
    const char *s = "}}}";
    if (p[1] != 1) {            // { in a comment
        return -2;
    }
    if (p[2] + p[3] != 9)
        return -3;
    return 0;
}

int other(void) {
    return 42;
}
"""


class CodeAfterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "parse.c")
        with open(self.src, "w") as f:
            f.write(SOURCE)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stops_at_the_end_of_the_function_despite_braces_in_strings_and_comments(self):
        code = lookahead.code_after(self.src, 4, 100)
        self.assertTrue(code.startswith("        return -1;"))
        self.assertIn("p[2] + p[3] != 9", code)
        self.assertTrue(code.endswith("}"))
        self.assertNotIn("other", code)

    def test_limit_and_bad_input(self):
        self.assertEqual(len(lookahead.code_after(self.src, 4, 3).split("\n")), 3)
        self.assertIsNone(lookahead.code_after(self.src, 999, 10))
        self.assertIsNone(lookahead.code_after(self.src + ".missing", 4, 10))

    def test_lines_per_level(self):
        self.assertEqual(lookahead.max_lines(None), globals.LOOKAHEAD_LINES[1])
        self.assertEqual(lookahead.max_lines(0), globals.LOOKAHEAD_LINES[0])
        self.assertEqual(lookahead.max_lines(9), globals.LOOKAHEAD_LINES[-1])

    def test_append_marks_the_added_code(self):
        sliced = os.path.join(self.tmp.name, "SLICED_CODE.c")
        with open(sliced, "w") as f:
            f.write("assert(p[0] == 'M');\n")
        self.assertTrue(lookahead.append_to_slice(sliced, self.src + ":4"))
        with open(sliced) as f:
            text = f.read()
        self.assertTrue(text.startswith("assert(p[0] == 'M');\n"))
        self.assertIn(lookahead.MARKER, text)
        self.assertIn("return -3;", text)


GOOD = {"type": "result", "subtype": "success", "is_error": False,
        "result": "```my_answer: b'M'```", "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 5}}


class SolverTest(unittest.TestCase):
    def setUp(self):
        roadblock_state.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        with open(os.path.join(self.src_dir, "parse.c"), "w") as f:
            f.write(SOURCE)
        self.cond = os.path.join(self.src_dir, "parse.c") + ":4"
        queue = os.path.join(root, "agent_queue")
        os.makedirs(queue)
        seed = os.path.join(root, "seed")
        with open(seed, "wb") as f:
            f.write(b"xx")
        self.seed = seed
        names = ("lookahead", "context_escalation", "dictionary_stage", "input_independence_check",
                 "agent_seed_queue", "current_agent_input_id", "agent_mode", "llm_io_dir",
                 "agent_solver_stats")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.lookahead = True
        globals.context_escalation = False
        globals.dictionary_stage = False
        globals.input_independence_check = False
        globals.agent_seed_queue = queue
        globals.current_agent_input_id = 0
        globals.agent_mode = "running"
        globals.llm_io_dir = ""
        globals.agent_solver_stats = os.path.join(root, "solver_stats")
        llm_log.init(os.path.join(root, "llm_calls.jsonl"), run_id="t", source_code_dir=self.src_dir)
        self.solver = task.Cond_Solver("autobug", self.src_dir, "subj", "@@")
        self.prompts = []
        self.cwd = os.getcwd()
        os.chdir(root)

    def tearDown(self):
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        roadblock_state.reset()
        self.tmp.cleanup()

    def solve(self, attempt=None):
        def fake_run(command, **kwargs):
            if command[0] == "autobug":
                out = command[command.index("--output") + 1]
                with open(out, "w") as f:
                    f.write("assert(p[0] == 'M');    /* BRANCH LOCATION */\n")
                return subprocess.CompletedProcess(command, 0, b"", b"")
            self.prompts.append(kwargs.get("input") or " ".join(command))
            return subprocess.CompletedProcess(command, 0, json.dumps(GOOD), "")
        with mock.patch.object(self.solver, "collect_trace", return_value=("trace", self.seed)), \
                mock.patch.object(subprocess, "run", side_effect=fake_run):
            return self.solver.solve_cond(self.cond, [1], 0, attempt)

    def test_on_appends_the_code_after_and_the_sentence(self):
        self.assertTrue(self.solve())
        sent = self.prompts[0]
        self.assertIn(lookahead.MARKER, sent)
        self.assertIn("p[2] + p[3] != 9", sent)
        self.assertIn(lookahead.PROMPT_SENTENCE.strip(), sent)

    def test_level_0_shows_fewer_lines(self):
        globals.context_escalation = True
        with mock.patch.object(globals, "LOOKAHEAD_LINES", [2, 60, 120]):
            self.solve(roadblock_state.Attempt(self.cond))
        self.assertIn("return -1;", self.prompts[0])
        self.assertNotIn("p[2] + p[3] != 9", self.prompts[0])

    def test_off_is_the_original_prompt(self):
        globals.lookahead = False
        self.solve()
        self.assertNotIn(lookahead.MARKER, self.prompts[0])
        self.assertNotIn(lookahead.PROMPT_SENTENCE.strip(), self.prompts[0])


if __name__ == "__main__":
    unittest.main()
