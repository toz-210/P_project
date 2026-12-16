"""
Tests for scripts/run_one.sh with a fake afl-fuzz and a fake agent: argument
checks, the command each group runs, stopping on time, run_meta.json and exit
codes. No real fuzzer or LLM is run. The groups with the agent take ~15 s
because run.py waits 10 s before starting the agent.

Run from the repository root:
    python3 -m unittest discover scripts/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN_ONE = os.path.join(REPO, "scripts", "run_one.sh")

FAKE_AFL = textwrap.dedent("""\
    #!/usr/bin/env python3
    # fake afl-fuzz: records its argv/env, writes AFL 2.57b-style stats, runs until SIGTERM
    import json, os, signal, sys, time
    argv = sys.argv[1:]
    out = argv[argv.index("-o") + 1]
    os.makedirs(os.path.join(out, "master", "queue"), exist_ok=True)
    with open(os.path.join(out, "fake_afl_args.json"), "w") as f:
        json.dump({"argv": argv, "SMART_METHODS": os.environ.get("SMART_METHODS")}, f)
    now = int(time.time())
    with open(os.path.join(out, "master", "fuzzer_stats"), "w") as f:
        f.write(f"start_time        : {now}\\nlast_path         : {now}\\n"
                "afl_version       : 2.57b\\n")
    open(os.path.join(out, "master", "queue", "id:000000,orig:seed"), "w").close()
    if os.environ.get("FAKE_AFL_EXIT"):
        time.sleep(1)
        sys.exit(int(os.environ["FAKE_AFL_EXIT"]))
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    while True:
        time.sleep(0.2)
    """)

FAKE_AGENT = textwrap.dedent("""\
    # fake agent main.py: one call record, then wait for SIGTERM
    import argparse, json, os, signal, sys, time
    p = argparse.ArgumentParser()
    p.add_argument("--agent_out_dir"); p.add_argument("--run_id"); p.add_argument("--llm_io_dir")
    a, _ = p.parse_known_args()
    if a.llm_io_dir:
        os.makedirs(a.llm_io_dir)
    with open(os.path.join(a.agent_out_dir, "llm_calls.jsonl"), "w") as f:
        f.write(json.dumps({"run_id": a.run_id, "decision": "call",
                            "model": "claude-sonnet-5-5"}) + "\\n")
    signal.signal(signal.SIGTERM, lambda *x: sys.exit(0))
    while True:
        time.sleep(0.2)
    """)


# stands in for python3: runs the metadata script ("-") with the real
# interpreter; as run.py, writes the stats and then, on SIGTERM, exits with
# FAKE_RUN_TERM_EXIT, or ignores it when that is "ignore"
FAKE_RUNNER = textwrap.dedent(f"""\
    #!{sys.executable}
    import os, signal, sys, time
    if sys.argv[1] == "-":
        os.execv({sys.executable!r}, [{sys.executable!r}] + sys.argv[1:])
    argv = sys.argv[2:]
    out = argv[argv.index("-o") + 1]
    os.makedirs(os.path.join(out, "master", "queue"), exist_ok=True)
    now = int(time.time())
    with open(os.path.join(out, "master", "fuzzer_stats"), "w") as f:
        f.write(f"start_time        : {{now}}\\nlast_path         : {{now}}\\n")
    mode = os.environ["FAKE_RUN_TERM_EXIT"]
    if mode == "ignore":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    else:
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(int(mode)))
    while True:
        time.sleep(0.2)
    """)


class RunOneTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        hyll = os.path.join(root, "hyllfuzz")
        os.makedirs(os.path.join(hyll, "agent"))
        os.symlink(os.path.join(REPO, "hyllfuzz", "run.py"), os.path.join(hyll, "run.py"))
        os.symlink(os.path.join(REPO, "hyllfuzz", "agent", "globals.py"),
                   os.path.join(hyll, "agent", "globals.py"))
        with open(os.path.join(hyll, "agent", "main.py"), "w") as f:
            f.write(FAKE_AGENT)
        self.afl = os.path.join(root, "afl-fuzz")
        with open(self.afl, "w") as f:
            f.write(FAKE_AFL)
        os.chmod(self.afl, 0o755)
        for name in ("jq.afl", "jq.autotrace"):
            open(os.path.join(root, name), "w").close()
        os.makedirs(os.path.join(root, "seeds"))
        os.makedirs(os.path.join(root, "src"))
        targets = os.path.join(root, "targets")
        os.makedirs(targets)
        with open(os.path.join(targets, "fake.env"), "w") as f:
            f.write(textwrap.dedent(f"""\
                HYLLFUZZ_DIR={hyll}
                TARGET_NAME=fake
                TARGET_AFL_BIN={root}/jq.afl
                TARGET_AUTOTRACE_BIN={root}/jq.autotrace
                TARGET_SRC_DIR={root}/src
                TARGET_ARGS=". @@"
                TARGET_SEEDS={root}/seeds
                TARGET_SEEDS_SOURCE=test
                """))
        self.env = dict(os.environ, TARGETS_DIR=targets, AFL_FUZZ=self.afl,
                        PYTHON=sys.executable)
        self.results = os.path.join(root, "results")

    def tearDown(self):
        self.tmp.cleanup()

    def run_one(self, *args, env=None, timeout=60):
        return subprocess.run(["bash", RUN_ONE, *args], capture_output=True, text=True,
                              env=env or self.env, timeout=timeout)

    def out(self, fuzzer, rep="01"):
        return os.path.join(self.results, "fake", fuzzer, rep)

    def load(self, out, name):
        with open(os.path.join(out, name)) as f:
            return json.load(f)

    def test_afl_runs_the_fuzzer_alone(self):
        out = self.out("afl")
        start = time.time()
        proc = self.run_one("afl", "fake", out, "3")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(time.time() - start, 20)
        argv = self.load(out, "fake_afl_args.json")["argv"]
        self.assertEqual(argv[:4], ["-M", "master", "-m", "none"])
        self.assertNotIn("-c", argv)
        self.assertEqual(argv[-3:], [os.path.join(self.tmp.name, "jq.afl"), ".", "@@"])
        self.assertFalse(os.path.exists(os.path.join(out, "agent")))
        meta = self.load(out, "run_meta.json")
        self.assertEqual(meta["run_id"], "fake-afl-01")
        self.assertEqual(meta["rep"], 1)
        self.assertEqual(meta["base_fuzzer"], "AFL 2.57b")
        self.assertNotIn("cmplog", meta)
        self.assertIsNone(meta["model"])
        self.assertEqual(meta["methods"],
                         {"m1": False, "m2": False, "m3": False, "m4": False, "m5": False})
        self.assertEqual(meta["duration_sec"], 3)
        for key in ("commit", "seed_dir", "cores", "start_ts", "end_ts", "machine"):
            self.assertIn(key, meta)

    def test_hyllfuzz_runs_the_agent_with_the_run_id(self):
        out = self.out("hyllfuzz")
        proc = self.run_one("hyllfuzz", "fake", out, "13")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        fake = self.load(out, "fake_afl_args.json")
        self.assertEqual(fake["SMART_METHODS"], "")
        with open(os.path.join(out, "agent", "llm_calls.jsonl")) as f:
            record = json.loads(f.readline())
        self.assertEqual(record["run_id"], "fake-hyllfuzz-01")
        meta = self.load(out, "run_meta.json")
        self.assertEqual(meta["model"], "claude-sonnet-5-5")

    def test_save_llm_io_is_off_by_default_and_on_with_the_variable(self):
        out = self.out("hyllfuzz")
        self.assertEqual(self.run_one("hyllfuzz", "fake", out, "12").returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(out, "agent", "llm_io")))
        out = self.out("hyllfuzz", "02")
        proc = self.run_one("hyllfuzz", "fake", out, "12", env=dict(self.env, SAVE_LLM_IO="1"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.isdir(os.path.join(out, "agent", "llm_io")))

    def test_smart_m5_only_when_given(self):
        out = self.out("smart")
        self.assertEqual(self.run_one("smart", "fake", out, "12").returncode, 0)
        self.assertFalse(self.load(out, "run_meta.json")["methods"]["m5"])
        self.assertEqual(self.load(out, "fake_afl_args.json")["SMART_METHODS"], "m1,m2,m3,m4")
        out = self.out("smart", "02")
        proc = self.run_one("smart", "fake", out, "12", "--methods", "m2,m5")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.load(out, "run_meta.json")["methods"],
                         {"m1": False, "m2": True, "m3": False, "m4": False, "m5": True})

    def test_smart_passes_its_methods(self):
        out = self.out("smart")
        proc = self.run_one("smart", "fake", out, "12", "--methods", "m2,m3")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        fake = self.load(out, "fake_afl_args.json")
        self.assertEqual(fake["SMART_METHODS"], "m2,m3")
        meta = self.load(out, "run_meta.json")
        self.assertEqual(meta["methods"], {"m1": False, "m2": True, "m3": True, "m4": False, "m5": False})

    def test_calc_target_reads_stdin(self):
        # the real scripts/targets/calc.env: calc takes its input on stdin,
        # so afl-fuzz gets the binary with no arguments and no @@
        root = self.tmp.name
        subjects = os.path.join(root, "subjects")
        for d in ("calc-afl", "calc-ori"):
            os.makedirs(os.path.join(subjects, d))
        open(os.path.join(subjects, "calc-afl", "calc"), "w").close()
        hyll = os.path.join(root, "hyllfuzz")
        os.makedirs(os.path.join(hyll, "agent", "AutoBug"), exist_ok=True)
        open(os.path.join(hyll, "agent", "AutoBug", "calc.autotrace"), "w").close()
        env = dict(self.env, TARGETS_DIR=os.path.join(REPO, "scripts", "targets"),
                   SUBJECTS_DIR=subjects, HYLLFUZZ_DIR=hyll,
                   TARGET_SEEDS=os.path.join(root, "seeds"))
        out = os.path.join(self.results, "calc", "smart", "01")
        proc = self.run_one("smart", "calc", out, "12", "--methods", "m5", env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        argv = self.load(out, "fake_afl_args.json")["argv"]
        self.assertEqual(argv[-1], os.path.join(subjects, "calc-afl", "calc"))
        self.assertNotIn("@@", argv)
        self.assertEqual(self.load(out, "run_meta.json")["run_id"], "calc-smart-01")

    def test_fuzzer_that_stops_early_fails_but_keeps_output(self):
        out = self.out("afl")
        env = dict(self.env, FAKE_AFL_EXIT="1")
        proc = self.run_one("afl", "fake", out, "30", env=env)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(os.path.exists(os.path.join(out, "master", "fuzzer_stats")))
        self.assertTrue(os.path.exists(os.path.join(out, "run_meta.json")))

    def fake_runner_env(self, mode):
        runner = os.path.join(self.tmp.name, "fake_python")
        with open(runner, "w") as f:
            f.write(FAKE_RUNNER)
        os.chmod(runner, 0o755)
        return dict(self.env, PYTHON=runner, FAKE_RUN_TERM_EXIT=mode,
                    RUN_ONE_STOP_GRACE_SEC="2")

    def test_clean_stop_exits_0(self):
        out = self.out("afl")
        proc = self.run_one("afl", "fake", out, "3", env=self.fake_runner_env("0"))
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_forced_kill_after_the_time_exits_3_and_keeps_output(self):
        out = self.out("afl")
        proc = self.run_one("afl", "fake", out, "3", env=self.fake_runner_env("ignore"))
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn("killing the process group", proc.stderr)
        self.assertTrue(os.path.exists(os.path.join(out, "master", "fuzzer_stats")))
        self.assertTrue(os.path.exists(os.path.join(out, "run_meta.json")))

    def test_non_zero_exit_after_sigterm_exits_3(self):
        out = self.out("afl")
        proc = self.run_one("afl", "fake", out, "3", env=self.fake_runner_env("5"))
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn("exited with 5", proc.stderr)
        self.assertTrue(os.path.exists(os.path.join(out, "run_meta.json")))

    def test_bad_arguments_are_rejected_before_starting(self):
        cases = [
            ("aflpp", "fake", self.out("x"), "10"),
            ("afl", "nope", self.out("x"), "10"),
            ("afl", "fake", self.out("x"), "ten"),
            ("afl", "fake", self.out("x"), "10", "--methods", "m1"),
            ("smart", "fake", self.out("x"), "10", "--methods", "m9"),
            ("afl", "../targets/fake", self.out("x"), "10"),
            ("afl", "Fake", self.out("x"), "10"),
            ("afl", "", self.out("x"), "10"),
        ]
        for args in cases:
            with self.subTest(args=args):
                proc = self.run_one(*args)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                self.assertFalse(os.path.exists(self.out("x")))

    def test_non_empty_out_dir_is_rejected(self):
        out = self.out("afl")
        os.makedirs(out)
        open(os.path.join(out, "old"), "w").close()
        proc = self.run_one("afl", "fake", out, "3")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(os.listdir(out), ["old"])

    def test_missing_build_is_reported(self):
        os.remove(os.path.join(self.tmp.name, "jq.afl"))
        proc = self.run_one("afl", "fake", self.out("afl"), "3")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("AFL build", proc.stderr)

if __name__ == "__main__":
    unittest.main()
