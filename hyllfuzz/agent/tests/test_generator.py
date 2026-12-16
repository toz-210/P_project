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


# Generator programs run under bubblewrap where it works (Linux with bwrap),
# else as a plain subprocess, so the same tests cover both modes.
BWRAP_WORKS = generator.sandbox_problem("bwrap") is None
_saved_sandbox = globals.GEN_SANDBOX


def setUpModule():
    globals.GEN_SANDBOX = "bwrap" if BWRAP_WORKS else "none"


def tearDownModule():
    globals.GEN_SANDBOX = _saved_sandbox


def gone(pid, wait=3.0):
    """True once no process `pid` exists (a killed one is reaped by init)."""
    import time
    end = time.time() + wait
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        time.sleep(0.05)
    return False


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
        with mock.patch.object(globals, "MAX_GEN_INPUT_BYTES", 4):
            out = generator.run_program("def generate(rng):\n    return b'x' * 10", count=1)
        self.assertEqual([type(x) for x in out], [generator.Oversize])   # kept as its size only
        self.assertEqual(len(out[0]), 10)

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


class SandboxTest(unittest.TestCase):
    """The isolation added after the self security review (security_review.md)."""

    def setUp(self):
        self.saved = list(generator._bwrap_problem)

    def tearDown(self):
        generator._bwrap_problem[:] = self.saved

    def test_default_is_bwrap(self):
        code = "import globals; print(globals.GEN_SANDBOX)"
        agent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = {k: v for k, v in os.environ.items() if k != "GEN_SANDBOX"}
        out = subprocess.run([sys.executable, "-c", code], cwd=agent_dir, env=env,
                             capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "bwrap")

    def test_without_bubblewrap_nothing_runs_and_an_error_is_logged(self):
        generator._bwrap_problem.clear()
        with mock.patch.object(generator.shutil, "which", return_value=None), \
                self.assertLogs(level="ERROR") as logs:
            self.assertEqual(generator.run_program("def generate(rng):\n    return b'x'",
                                                   count=1, sandbox="bwrap"), [])
        self.assertIn("Generator not run", "\n".join(logs.output))
        self.assertIsNotNone(generator.sandbox_problem("bwrap"))

    def test_unknown_mode_runs_nothing(self):
        with self.assertLogs(level="ERROR"):
            self.assertEqual(generator.run_program("def generate(rng):\n    return b'x'",
                                                   count=1, sandbox="off"), [])
        self.assertIsNone(generator.sandbox_problem("none"))

    def test_bwrap_command_hides_home_and_tmp_and_unshares_everything(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch("os.path.expanduser", return_value=home), \
                    mock.patch.object(generator.sys, "prefix", os.path.join(home, "venv")):
                cmd = generator.bwrap_command("/tmp/gen_x", "bwrap")
            home = os.path.realpath(home)
        self.assertEqual(cmd[:4], ["bwrap", "--ro-bind", "/", "/"])
        pairs = list(zip(cmd, cmd[1:]))
        for hidden in (home, "/tmp"):
            self.assertIn(("--tmpfs", hidden), pairs)
        venv = os.path.realpath(os.path.join(home, "venv"))
        self.assertIn(("--ro-bind", venv), pairs)                 # the interpreter stays visible
        bind = cmd.index("--bind")
        self.assertEqual(cmd[bind + 1:bind + 3], ["/tmp/gen_x", "/tmp/gen_x"])
        self.assertGreater(bind, cmd.index("/tmp", cmd.index("--tmpfs")))  # after hiding /tmp
        for flag in ("--unshare-all", "--die-with-parent", "--new-session"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[-1], "--")

    def test_a_grandchild_is_killed_when_the_time_is_up(self):
        code = ("import subprocess\n"
                "def generate(rng):\n"
                "    if getattr(generate, 'pid', 0):\n"
                "        while True: pass\n"
                "    generate.pid = subprocess.Popen(['/bin/sleep', '60'],\n"
                "        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid\n"
                "    return str(generate.pid).encode()\n")
        with mock.patch.object(globals, "GEN_TIMEOUT_SEC", 2):
            out = generator.run_program(code, count=2, sandbox="none")
        self.assertEqual(len(out), 1)
        self.assertTrue(gone(int(out[0])))

    def test_a_background_child_is_killed_after_a_normal_exit(self):
        code = ("import subprocess\n"
                "def generate(rng):\n"
                "    return str(subprocess.Popen(['/bin/sleep', '60'],\n"
                "        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid).encode()\n")
        out = generator.run_program(code, count=1, sandbox="none")
        self.assertTrue(gone(int(out[0])))


@unittest.skipUnless(BWRAP_WORKS, "needs Linux with a working bubblewrap")
class BwrapTest(unittest.TestCase):
    """What a generator program cannot do under bubblewrap."""

    def run_one(self, body):
        code = "import os, socket\ndef generate(rng):\n" + body
        out = generator.run_program(code, count=1, sandbox="bwrap")
        self.assertEqual(len(out), 1, "the program did not run")
        return out[0]

    def test_no_network(self):
        self.assertEqual(self.run_one(
            "    try:\n"
            "        socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
            "        return b'open'\n"
            "    except OSError:\n"
            "        return b'blocked'\n"), b"blocked")

    def test_home_and_tmp_files_are_not_visible(self):
        with tempfile.NamedTemporaryFile(dir=os.path.expanduser("~"), prefix=".gen_test_") as h, \
                tempfile.NamedTemporaryFile(dir="/tmp", prefix="gen_test_") as t:
            self.assertEqual(self.run_one(
                f"    return bytes([os.path.exists({h.name!r}), os.path.exists({t.name!r})])\n"),
                b"\x00\x00")

    def test_writes_outside_the_work_dir_do_not_reach_the_disk(self):
        target = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen_escape_marker")
        self.run_one(f"    try:\n        open({target!r}, 'w').write('x')\n"
                     "    except OSError:\n        pass\n    return b'done'\n")
        exists = os.path.exists(target)
        if exists:
            os.remove(target)
        self.assertFalse(exists)

    def test_same_inputs_as_without_the_sandbox(self):
        self.assertEqual(generator.run_program(PROGRAM, sandbox="bwrap"),
                         generator.run_program(PROGRAM, sandbox="none"))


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
                 "agent_mode", "llm_io_dir", "agent_solver_stats", "agent_output_dir", "cond_status",
                 "GEN_QUEUE_ALL")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.generator_mode = True
        globals.GEN_QUEUE_ALL = False   # the first version; QueueAllTest covers queue all
        globals.reset_seed_groups()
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
        globals.reset_seed_groups()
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



class QueueAllTest(SolverTest):
    """Method 5 as used now: every generated input is queued (GEN_QUEUE_ALL)."""

    def setUp(self):
        super().setUp()
        globals.GEN_QUEUE_ALL = True

    def seeds(self):
        names = sorted(os.listdir(self.queue))
        data = []
        for n in names:
            with open(os.path.join(self.queue, n), "rb") as f:
                data.append(f.read())
        return names, data

    def records(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(l) for l in f]

    def test_every_distinct_input_is_queued_for_the_same_roadblock(self):
        self.assertTrue(self.solve(response(PROGRAM)))
        names, data = self.seeds()
        expected = generator.run_program(PROGRAM)
        self.assertEqual(data, expected)
        self.assertGreater(len(names), 3)
        self.assertEqual(len(set(data)), len(data))
        target = names[0].split(",", 1)[1]
        self.assertTrue(all(n.split(",", 1)[1] == target for n in names))
        self.assertEqual(names[0].split(",")[0], "id:000000")
        self.assertEqual(globals.current_agent_input_id, len(names))

    def test_no_autotrace_run_picks_among_the_inputs(self):
        with mock.patch.object(generator.Answerer, "takes_new_branch") as check:
            self.solve(response(PROGRAM))
        check.assert_not_called()

    def test_one_log_line_settled_by_the_first_import_of_any_seed(self):
        self.solve(response(PROGRAM))
        n = len(os.listdir(self.queue))
        self.assertEqual(llm_log.pending_count(), 1)
        self.assertEqual(self.records(), [])
        self.assertTrue(llm_log.resolve_imported(n - 1))    # a later seed of the call
        self.assertFalse(llm_log.resolve_imported(0))       # the call is already settled
        self.assertEqual([r["result"] for r in self.records()], ["solved"])
        self.assertEqual(llm_log.pending_count(), 0)

    def test_expired_call_is_unsolved_once(self):
        self.solve(response(PROGRAM))
        self.assertEqual(llm_log.expire_pending(0, now=10 ** 12), 1)
        self.assertFalse(llm_log.resolve_imported(1))
        self.assertEqual([r["result"] for r in self.records()], ["unsolved"])

    def test_condition_is_rewarded_once_per_call(self):
        self.solve(response(PROGRAM))
        n = len(os.listdir(self.queue))
        claims = [globals.claim_group_reward(i) for i in range(n)]
        self.assertEqual(claims, [True] + [False] * (n - 1))
        self.assertTrue(globals.claim_group_reward(10 ** 6))   # a seed outside any group
        self.assertTrue(globals.claim_group_reward(10 ** 6))

    def test_single_input_makes_no_group(self):
        self.assertTrue(self.solve(response("def generate(rng):\n    return b'zz'")))
        self.assertEqual(self.seeds()[1], [b"zz"])
        self.assertTrue(globals.claim_group_reward(0))
        self.assertTrue(globals.claim_group_reward(0))

    def test_missing_program_queues_nothing_and_logs_an_error(self):
        self.assertFalse(self.solve("```my_answer: b'MAGIC'```"))
        self.assertEqual(os.listdir(self.queue), [])
        self.assertEqual([r["result"] for r in self.records()], ["error"])

    def test_method_2_still_queues_one_judged_input(self):
        globals.context_escalation = True
        self.solve(response(PROGRAM), roadblock_state.Attempt(self.cond))
        self.assertEqual(self.seeds()[1], [b"MAGIC"])

    def test_tools_can_find_every_seed_of_the_call(self):
        globals.llm_io_dir = os.path.join(self.tmp.name, "llm_io")
        self.solve(response(PROGRAM))
        metas = [f for f in os.listdir(globals.llm_io_dir) if f.endswith("_meta.json")]
        with open(os.path.join(globals.llm_io_dir, metas[0])) as f:
            meta = json.load(f)
        self.assertEqual(meta["agent_seed_id"], 0)
        self.assertEqual(meta["agent_seed_ids"], list(range(len(os.listdir(self.queue)))))

    # the first-version tests above do not apply here
    test_queues_the_generated_input_that_flips_the_branch = None
    test_without_a_flip_the_first_input_is_queued_like_the_original = None
    test_missing_or_broken_program_is_a_counted_bad_answer = None
    test_off_uses_the_original_prompt_and_answer = None


class SizeCapTest(unittest.TestCase):
    """MAX_GEN_INPUT_BYTES: oversize generated inputs are dropped whole and logged."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = globals.agent_output_dir
        globals.agent_output_dir = self.tmp.name
        self.log = os.path.join(self.tmp.name, generator.OVERSIZE_LOG)

    def tearDown(self):
        globals.agent_output_dir = self.saved
        self.tmp.cleanup()

    def dropped(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(l) for l in f]

    def test_the_limit_is_2048_bytes(self):
        self.assertEqual(globals.MAX_GEN_INPUT_BYTES, 2048)

    def test_larger_input_is_dropped_and_logged(self):
        cap = globals.MAX_GEN_INPUT_BYTES
        self.assertFalse(generator.admit(b"x" * (cap + 1), "/src/jsparse.c:408", 7))
        self.assertFalse(generator.admit(generator.Oversize(65645), "/src/jsparse.c:408", 7))
        rows = self.dropped()
        self.assertEqual([r["size"] for r in rows], [cap + 1, 65645])
        self.assertEqual(set(rows[0]), {"ts", "roadblock", "generator", "size"})
        self.assertEqual(rows[0]["generator"], "call_000007.py")

    def test_smaller_and_exact_size_inputs_pass(self):
        cap = globals.MAX_GEN_INPUT_BYTES
        self.assertTrue(generator.admit(b"x" * (cap - 1), "/src/a.c:1", 1))
        self.assertTrue(generator.admit(b"x" * cap, "/src/a.c:1", 1))
        self.assertTrue(generator.admit(b"", "/src/a.c:1", 1))
        self.assertEqual(self.dropped(), [])

    def test_no_log_file_without_an_agent_folder(self):
        globals.agent_output_dir = ""
        self.assertFalse(generator.admit(b"x" * 5000, "/src/a.c:1", 1))
        self.assertFalse(os.path.exists(self.log))


SIZES = """
SIZES = [2049, 2048, 2047, 10, 70000]
def generate(rng):
    n = SIZES[getattr(generate, 'i', 0) % len(SIZES)]
    generate.i = getattr(generate, 'i', 0) + 1
    return bytes([97 + n % 26]) * n
"""


class SizeCapQueueTest(QueueAllTest):
    """The size check in the queue-all path of prompt.py."""

    def dropped(self):
        path = os.path.join(globals.agent_output_dir, generator.OVERSIZE_LOG)
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(l) for l in f]

    def test_only_inputs_within_the_limit_reach_the_queue(self):
        os.makedirs(globals.agent_output_dir, exist_ok=True)
        self.assertTrue(self.solve(response(SIZES)))
        names, data = self.seeds()
        self.assertEqual(sorted(len(d) for d in data), [10, 2047, 2048])
        self.assertEqual(names[0].split(",")[0], "id:000000")     # ids stay contiguous
        self.assertEqual(globals.current_agent_input_id, 3)
        rows = self.dropped()
        self.assertEqual(sorted(r["size"] for r in rows), [2049, 70000])
        self.assertEqual({r["generator"] for r in rows}, {"call_%06d.py" % globals.llm_call_id})
        self.assertEqual({r["roadblock"] for r in rows}, {"parse.c:42"})

    def test_call_log_line_is_unchanged(self):
        os.makedirs(globals.agent_output_dir, exist_ok=True)
        self.solve(response(SIZES))
        llm_log.resolve_imported(0)
        rec = self.records()
        self.assertEqual(len(rec), 1)
        self.assertEqual(tuple(rec[0]), llm_log.FIELDS)
        self.assertEqual(rec[0]["result"], "solved")

    def test_all_inputs_too_large_is_the_existing_error(self):
        os.makedirs(globals.agent_output_dir, exist_ok=True)
        self.assertFalse(self.solve(response("def generate(rng):\n    return b'y' * 5000")))
        self.assertEqual(os.listdir(self.queue), [])
        self.assertEqual([r["result"] for r in self.records()], ["error"])
        self.assertEqual(len(self.dropped()), 1)

    def test_first_version_also_drops_oversize(self):
        os.makedirs(globals.agent_output_dir, exist_ok=True)
        globals.GEN_QUEUE_ALL = False
        self.assertTrue(self.solve(response("def generate(rng):\n    return b'y' * 5000 if rng.random() < 0.5 else b'zz'")))
        self.assertEqual(self.seeds()[1], [b"zz"])
        self.assertTrue(len(self.dropped()) >= 1)

    def test_baseline_path_has_no_size_check(self):
        globals.generator_mode = False
        big = "x" * 5000
        self.assertTrue(self.solve("```my_answer: b'" + big + "'```"))
        self.assertEqual(self.seeds()[1], [big.encode()])
        self.assertEqual(self.dropped(), [])

    # the queue-all tests are inherited and run once in QueueAllTest
    test_every_distinct_input_is_queued_for_the_same_roadblock = None
    test_no_autotrace_run_picks_among_the_inputs = None
    test_one_log_line_settled_by_the_first_import_of_any_seed = None
    test_expired_call_is_unsolved_once = None
    test_condition_is_rewarded_once_per_call = None
    test_single_input_makes_no_group = None
    test_missing_program_queues_nothing_and_logs_an_error = None
    test_method_2_still_queues_one_judged_input = None
    test_tools_can_find_every_seed_of_the_call = None


class PaceTest(unittest.TestCase):
    """The minimum interval between solver rounds (main.may_solve)."""

    def test_zero_interval_is_the_original_rule(self):
        import main
        for now in (100.0, 105.0, 106.5, 200.0):
            self.assertEqual(main.may_solve(now, 100.0, 104.0, 6, 0), now - 100.0 > 6)

    def test_interval_counts_from_the_end_of_the_last_round(self):
        import main
        self.assertFalse(main.may_solve(130.0, 100.0, 110.0, 6, 30))
        self.assertTrue(main.may_solve(140.0, 100.0, 110.0, 6, 30))
        self.assertTrue(main.may_solve(10.0, 0.0, 0.0, 6, 0))

    def test_default_interval_follows_method_5(self):
        code = ("import globals; print(globals.MIN_CALL_INTERVAL_SEC, globals.GEN_QUEUE_ALL)")
        agent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = {k: v for k, v in os.environ.items()
               if k not in ("SMART_METHODS", "MIN_CALL_INTERVAL_SEC", "GEN_QUEUE_ALL")}

        def run(**extra):
            out = subprocess.run([sys.executable, "-c", code], cwd=agent_dir, env={**env, **extra},
                                 capture_output=True, text=True, check=True)
            return out.stdout.split()
        self.assertEqual(run(), ["0.0", "True"])
        self.assertEqual(run(SMART_METHODS="m5"), ["30.0", "True"])
        self.assertEqual(run(SMART_METHODS="m5", MIN_CALL_INTERVAL_SEC="45", GEN_QUEUE_ALL="0"),
                         ["45.0", "False"])


if __name__ == "__main__":
    unittest.main()
