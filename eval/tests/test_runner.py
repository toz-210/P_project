"""Exercise B5 in isolated repositories; never run a real fuzzer or LLM."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
FAKE = r'''
import datetime, json, os, pathlib, subprocess, sys, time
fuzzer, target, output, duration, *extra = sys.argv[1:]
out = pathlib.Path(output)
assert list(out.iterdir()) == [], "launcher must receive an empty directory"
root = out.parents[3]
rep = int(out.name)
with (root / "events.jsonl").open("a") as stream:
    stream.write(json.dumps(["start", rep, time.monotonic()]) + "\n")
(out / "arguments.json").write_text(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd(),
    "SAVE_LLM_IO": os.environ.get("SAVE_LLM_IO"), "TARGET_SEEDS": os.environ.get("TARGET_SEEDS")}))
queue = out / "master" / "queue"
queue.mkdir(parents=True)
for name, stamp in [("id:000001,src:000000", 1796180500123456789),
                    ("id:000000,orig:seed", 1796180400000000000)]:
    seed = queue / name
    seed.write_bytes(b"seed")
    os.utime(seed, ns=(stamp, stamp))
(queue / ".state").mkdir()
(queue / "linked").symlink_to(queue / "id:000000,orig:seed")
(out / "run_one.log").write_text("fake fuzzer output\n")
meta = {"run_id": f"{target}-{fuzzer}-{out.name}", "fuzzer": fuzzer, "target": target,
        "rep": rep, "duration_sec": int(duration), "commit": "fake-commit", "base_fuzzer": "AFL 2.57b",
        "model": None if fuzzer == "afl" else "sonnet", "methods": {"m1": False, "m2": False, "m3": False, "m4": False},
        "seed_dir": "test seeds (test source)", "cores": 1, "machine": "test CPU, Linux",
        "start_ts": "2026-12-03T00:00:00+00:00", "end_ts": "2026-12-03T00:00:01+00:00"}
from datetime import datetime, timedelta
meta['end_ts'] = (datetime.fromisoformat(meta['start_ts']) + timedelta(seconds=int(duration))).isoformat()
if os.environ.get('EARLY_END'):
    meta['end_ts'] = meta['start_ts']
active = (extra[1] if extra else "m1,m2,m3,m4").split(",") if fuzzer == "smart" else []
meta["methods"] = {m: m in active for m in ("m1", "m2", "m3", "m4")}
if "m5" in active or os.environ.get("M5_KEY"):
    meta["methods"]["m5"] = "m5" in active
if os.environ.get("BAD_METHODS"):
    meta["methods"]["m5"] = not meta["methods"].get("m5", False)
if not os.environ.get("NO_META"):
    (out / "run_meta.json").write_text(json.dumps(meta))
if os.environ.get("BAD_META"):
    (out / "run_meta.json").write_text('{"truncated":')
if os.environ.get("NO_QUEUE"):
    queue.rename(out / "saved-queue")
if os.environ.get("EXISTING_TIMES"):
    (out / "queue_times.tsv").write_text("name\tmtime\noriginal\t123\n")
if os.environ.get("CHILD"):
    child_code = "import os, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); open('child-ready', 'w').write(str(os.getpid())); time.sleep(60)"
    child = subprocess.Popen([sys.executable, "-c", child_code], cwd=root, start_new_session=True)
    while not (root / "child-ready").exists():
        time.sleep(.01)
    (root / "pids.json").write_text(json.dumps([os.getpid(), child.pid]))
    if os.environ["CHILD"] != "orphan":
        time.sleep(60)
time.sleep(float(os.environ.get("FAKE_DELAY", ".08")))
with (root / "events.jsonl").open("a") as stream:
    stream.write(json.dumps(["end", rep, time.monotonic()]) + "\n")
print("launcher output", flush=True)
sys.exit(int(os.environ.get("FAIL_CODE", "7")) if rep == int(os.environ.get("FAIL_REP", "0")) else 0)
'''


@unittest.skipUnless(sys.platform == "linux", "B5 requires Linux /proc and subreapers")
class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="b5-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("eval", "scripts/targets", "hyllfuzz/agent/AutoBug", "seeds", "src", "bin"):
            (self.root / name).mkdir(parents=True)
        for name in ("run_experiment.sh", "run_experiment.py"):
            shutil.copyfile(REPO / "eval" / name, self.root / "eval" / name)
        self.write("scripts/run_one.sh", '#!/bin/bash\nset -m\n"$PYTHON" "$(dirname "$0")/fake_campaign.py" "$@" &\nwait $!\n')
        self.write("scripts/fake_campaign.py", FAKE)
        for name in ("afl-fuzz", "jq.afl", "jq.autotrace", "bin/claude", "hyllfuzz/agent/AutoBug/autobug"):
            self.write(name, "#!/bin/sh\nexit 0\n", executable=True)
        self.write("hyllfuzz/run.py", "# fake run.py\n")
        self.write("hyllfuzz/agent/main.py", "# fake agent\n")
        self.write("scripts/targets/jq.env", '''
HYLLFUZZ_DIR="$REPO_ROOT/hyllfuzz"
TARGET_NAME=jq
TARGET_AFL_BIN="$REPO_ROOT/jq.afl"
TARGET_AUTOTRACE_BIN="$REPO_ROOT/jq.autotrace"
TARGET_SRC_DIR="$REPO_ROOT/src"
TARGET_ARGS='. @@'
TARGET_SEEDS="${TARGET_SEEDS:-$REPO_ROOT/seeds}"
TARGET_SEEDS_SOURCE='test source'
AFL_FUZZ="$REPO_ROOT/afl-fuzz"
''')
        self.env = dict(os.environ, PYTHON=sys.executable, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")
        for key in ("TARGETS_DIR", "TARGET_SEEDS", "SAVE_LLM_IO"):
            self.env.pop(key, None)

    def write(self, name, text, executable=False):
        path = self.root / name
        path.write_text(text)
        if executable:
            path.chmod(0o755)

    def command(self, *args):
        return ["bash", str(self.root / "eval/run_experiment.sh"), *map(str, args)]

    def run_cli(self, *args, **env):
        return subprocess.run(self.command(*args), cwd=self.tmp.name, env=dict(self.env, **env),
                              text=True, capture_output=True, timeout=20)

    def start(self, *args, **env):
        proc = subprocess.Popen(self.command(*args), cwd=self.tmp.name, env=dict(self.env, **env),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                start_new_session=True)
        def finish():
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=15)
        self.addCleanup(finish)
        return proc

    def out(self, fuzzer="afl", rep=1):
        return self.root / "results" / "jq" / fuzzer / f"{rep:02d}"

    def status(self, fuzzer="afl", rep=1):
        return json.loads((self.out(fuzzer).parent / ".runner" / f"{rep:02d}.json").read_text())

    def wait_file(self, path, proc):
        deadline = time.monotonic() + 5
        while not path.exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                self.fail(f"process ended or timed out before {path}")
            time.sleep(.02)

    def test_all_groups_arguments_structure_and_sequential_repeats(self):
        for fuzzer in ("afl", "hyllfuzz", "smart"):
            with self.subTest(fuzzer=fuzzer):
                result = self.run_cli(fuzzer, "jq", 3, 3600, SAVE_LLM_IO="1", TARGET_SEEDS=str(self.root / "seeds"))
                self.assertEqual(result.returncode, 0, result.stderr)
                for rep in range(1, 4):
                    out = self.out(fuzzer, rep)
                    invocation = json.loads((out / "arguments.json").read_text())
                    self.assertEqual(invocation["argv"], [fuzzer, "jq", str(out), "3600"])
                    self.assertEqual(invocation["cwd"], str(self.root))
                    self.assertEqual(invocation["SAVE_LLM_IO"], "1")
                    self.assertEqual(invocation["TARGET_SEEDS"], str(self.root / "seeds"))
                    self.assertEqual(self.status(fuzzer, rep)["status"], "succeeded")
                events = [json.loads(line) for line in (self.root / "events.jsonl").read_text().splitlines()][-6:]
                self.assertEqual([(e[0], e[1]) for e in events],
                                 [(kind, rep) for rep in range(1, 4) for kind in ("start", "end")])

    def test_methods_forwarded_without_changing_metadata(self):
        result = self.run_cli("smart", "jq", 1, 10, "--methods", "m1,m2,m3,m4")
        self.assertEqual(result.returncode, 0, result.stderr)
        out = self.out("smart")
        self.assertEqual(json.loads((out / "arguments.json").read_text())["argv"][-2:],
                         ["--methods", "m1,m2,m3,m4"])
        # Alias stays as emitted, without guessing a resolved model or prices.
        self.assertEqual(json.loads((out / "run_meta.json").read_text())["model"], "sonnet")

    def enable_fake_m5(self):
        launcher = self.root / "scripts/run_one.sh"
        # The same parser arm as PR #24, with a fake campaign downstream.
        launcher.write_text(launcher.read_text().replace('set -m',
            'm=""; case "$m" in m5) M5=true ;; esac\nset -m'))

    def test_m5_unsupported_fails_before_output_or_launch(self):
        result = self.run_cli("smart", "jq", 3, 10, "--methods", "m5")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no recognized m5 support", result.stderr)
        self.assertFalse((self.root / "results").exists())
        self.assertFalse((self.root / "events.jsonl").exists())

    def test_m5_only_forwarding(self):
        self.enable_fake_m5()
        result = self.run_cli("smart", "jq", 2, 10, "--methods", "m5")
        self.assertEqual(result.returncode, 0, result.stderr)
        for rep in (1, 2):
            out = self.out("smart", rep)
            self.assertEqual(json.loads((out / "arguments.json").read_text())["argv"][-2:], ["--methods", "m5"])
            self.assertEqual(json.loads((out / "run_meta.json").read_text())["methods"],
                             {"m1": False, "m2": False, "m3": False, "m4": False, "m5": True})

    def test_four_hour_metadata_with_explicit_pacing(self):
        self.enable_fake_m5()
        result = self.run_cli("smart", "jq", 1, 14400, "--methods", "m5", MIN_CALL_INTERVAL_SEC="45")
        self.assertEqual(result.returncode, 0, result.stderr)
        status = self.status("smart")
        self.assertEqual(status['reproducibility']['explicit_parameters']['MIN_CALL_INTERVAL_SEC'], '45')
        self.assertIsNone(status['reproducibility']['effective_defaults'])
        self.assertEqual(json.loads((self.out('smart') / 'run_meta.json').read_text())['duration_sec'], 14400)

    def test_m5_combined_forwarding_and_path_collision(self):
        self.enable_fake_m5()
        result = self.run_cli("smart", "jq", 1, 10, "--methods", "m1,m3,m5")
        self.assertEqual(result.returncode, 0, result.stderr)
        meta_path = self.out("smart") / "run_meta.json"
        original = meta_path.read_bytes()
        self.assertEqual(json.loads(original)["methods"],
                         {"m1": True, "m2": False, "m3": True, "m4": False, "m5": True})
        result = self.run_cli("smart", "jq", 1, 10, "--methods", "m5")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(meta_path.read_bytes(), original)

    def test_m5_capable_launcher_keeps_default_off(self):
        self.enable_fake_m5()
        result = self.run_cli("smart", "jq", 1, 10, M5_KEY="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads((self.out("smart") / "run_meta.json").read_text())["methods"]["m5"])

    def test_method_mismatch_fails_without_rewriting_metadata(self):
        result = self.run_cli("smart", "jq", 1, 10, BAD_METHODS="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.status("smart")["status"], "failed")
        self.assertIn("methods do not match", result.stderr)
        self.assertTrue(json.loads((self.out("smart") / "run_meta.json").read_text())["methods"]["m5"])

    def test_bad_arguments(self):
        cases = [("unknown", "jq", 1, 1), ("afl", "missing", 1, 1),
                 ("afl", "../jq", 1, 1), ("afl", "jq", 0, 1), ("afl", "jq", -1, 1),
                 ("afl", "jq", 1, 0), ("afl", "jq", 1, -1), ("afl", "jq", "1.5", 1),
                 ("afl", "jq", 1, 1, "--methods", "m1"), ("smart", "jq", 1, 1, "--methods", "m6"),
                 ("smart", "jq", 1, 1, "--methods", ""), ("smart", "jq", 1, 1, "--methods", "m1,m1"),
                 ("smart", "jq", 1, 1, "--methods", "m1,"), ("afl", "jq", 1, 1, "--unknown")]
        for args in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse((self.root / "events.jsonl").exists())

    def test_missing_or_non_executable_dependencies(self):
        for name in ("afl-fuzz", "jq.afl", "hyllfuzz/run.py", "jq.autotrace", "bin/claude"):
            with self.subTest(name=name):
                original = (self.root / name).read_bytes()
                (self.root / name).unlink()
                result = self.run_cli("smart", "jq", 2, 10)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse((self.root / "events.jsonl").exists())
                (self.root / name).write_bytes(original)
                (self.root / name).chmod(0o755)
        (self.root / "afl-fuzz").chmod(0o644)
        self.assertEqual(self.run_cli("afl", "jq", 1, 10).returncode, 2)

    def test_existing_later_output_rejects_entire_batch(self):
        out = self.out(rep=2)
        out.mkdir(parents=True)
        (out / "original").write_text("keep")
        self.assertEqual(self.run_cli("afl", "jq", 3, 10).returncode, 2)
        self.assertFalse(self.out(rep=1).exists())
        self.assertEqual((out / "original").read_text(), "keep")

    def test_existing_empty_directory_and_dangling_symlink_are_protected(self):
        self.out().mkdir(parents=True)
        self.assertEqual(self.run_cli("afl", "jq", 1, 10).returncode, 2)
        self.assertEqual(list(self.out().iterdir()), [])
        self.out("smart").parent.mkdir(parents=True)
        self.out("smart").symlink_to(self.root / "absent")
        self.assertEqual(self.run_cli("smart", "jq", 1, 10).returncode, 2)
        self.assertTrue(self.out("smart").is_symlink())

    def test_early_metadata_cannot_be_a_success(self):
        result = self.run_cli("afl", "jq", 1, 10, EARLY_END="1")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.status()["status"], "failed")
        self.assertEqual(self.status()["launcher_exit_code"], 0)
        self.assertTrue(self.out().exists())

    def test_forced_stop_exit_three_is_preserved(self):
        result = self.run_cli("afl", "jq", 2, 10, FAIL_REP="1", FAIL_CODE="3")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.status()["status"], "failed")
        self.assertEqual(self.status()["launcher_exit_code"], 3)
        self.assertEqual(self.status(rep=2)["status"], "succeeded")

    def test_single_and_combined_methods_use_exact_arguments(self):
        for i, methods in enumerate(('m1', 'm2', 'm3', 'm1,m2', 'm1,m2,m3')):
            # Independent target names keep existing output protection active.
            target = 'case' + str(i)
            (self.root / 'scripts/targets' / (target + '.env')).write_text(
                (self.root / 'scripts/targets/jq.env').read_text())
            result = self.run_cli("smart", target, 1, 10, "--methods", methods)
            self.assertEqual(result.returncode, 0, result.stderr)
            out = self.root / 'results' / target / 'smart/01'
            invocation = json.loads((out / 'arguments.json').read_text())
            self.assertEqual(invocation['argv'][-2:], ['--methods', methods])

    def test_failure_is_preserved_and_later_repeats_continue(self):
        result = self.run_cli("afl", "jq", 3, 10, FAIL_REP="2", FAIL_CODE="7")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([self.status(rep=n)["status"] for n in range(1, 4)],
                         ["succeeded", "failed", "succeeded"])
        self.assertEqual(self.status(rep=2)["launcher_exit_code"], 7)
        self.assertIn("fake fuzzer", (self.out(rep=2) / "run_one.log").read_text())
        self.assertTrue((self.out(rep=2) / "queue_times.tsv").exists())
        self.assertIn("launcher output", (self.out().parent / ".runner/02.log").read_text())

    def test_launcher_configuration_failure_stops_remaining_repeats(self):
        result = self.run_cli("afl", "jq", 3, 10, FAIL_REP="1", FAIL_CODE="2")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.status()["launcher_exit_code"], 2)
        self.assertFalse(self.out(rep=2).exists())

    def test_queue_times_are_actual_precise_mtimes(self):
        self.assertEqual(self.run_cli("afl", "jq", 1, 10).returncode, 0)
        text = (self.out() / "queue_times.tsv").read_text()
        self.assertEqual(text, "name\tmtime\nid:000000,orig:seed\t1796180400\nid:000001,src:000000\t1796180500.123456789\n")
        self.assertEqual((self.out() / "master/queue/id:000001,src:000000").stat().st_mtime_ns, 1796180500123456789)

    def test_existing_queue_snapshot_is_never_replaced(self):
        self.run_cli("afl", "jq", 1, 10, EXISTING_TIMES="1")
        self.assertEqual((self.out() / "queue_times.tsv").read_text(), "name\tmtime\noriginal\t123\n")

    def test_missing_metadata_cannot_look_successful(self):
        result = self.run_cli("afl", "jq", 1, 10, NO_META="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.status()["launcher_exit_code"], 0)
        self.assertEqual(self.status()["status"], "failed")
        self.assertFalse((self.out() / "run_meta.json").exists())

    def test_missing_queue_and_corrupt_metadata_are_preserved(self):
        result = self.run_cli("afl", "jq", 1, 10, NO_QUEUE="1", BAD_META="1")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.out() / "queue_times.tsv").exists())
        self.assertEqual((self.out() / "run_meta.json").read_text(), '{"truncated":')
        self.assertIn("master/queue is missing", result.stderr)

    def test_concurrent_afl_output_is_protected(self):
        proc = self.start("afl", "jq", 1, 10, FAKE_DELAY="1")
        self.wait_file(self.out() / "arguments.json", proc)
        self.assertEqual(self.run_cli("afl", "jq", 1, 10).returncode, 2)
        stdout, stderr = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0, stdout + stderr)
        self.assertEqual(self.status()["status"], "succeeded")

    def test_real_launcher_metadata_contract_with_fake_run_py(self):
        # Exercise the unmodified launcher, but replace the entire fuzzer entry
        # point with a tiny process. No fuzzer module is imported or executed.
        shutil.copyfile(REPO / "scripts/run_one.sh", self.root / "scripts/run_one.sh")
        self.write("hyllfuzz/run.py", r'''
import json, pathlib, signal, sys, time
args = sys.argv[1:]
out = pathlib.Path(args[args.index("-o") + 1])
(out / "master/queue").mkdir(parents=True)
(out / "master/queue/id:000000,orig:seed").write_text("seed")
(out / "master/fuzzer_stats").write_text("afl_version : 2.57b\n")
if "--no_agent" not in args:
    (out / "agent").mkdir()
    (out / "agent/llm_calls.jsonl").write_text(json.dumps({"decision": "call", "model": "sonnet"}) + "\n")
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True:
    time.sleep(.02)
''')
        self.write("bin/git", '#!/bin/sh\ncase "$*" in *rev-parse*) echo 0123456789012345678901234567890123456789;; esac\n', executable=True)
        for fuzzer in ("afl", "hyllfuzz", "smart"):
            with self.subTest(fuzzer=fuzzer):
                before = time.time()
                result = self.run_cli(fuzzer, "jq", 1, 2)
                after = time.time()
                self.assertEqual(result.returncode, 0, result.stderr)
                out = self.out(fuzzer)
                meta = json.loads((out / "run_meta.json").read_text())
                self.assertEqual(meta["run_id"], f"jq-{fuzzer}-01")
                self.assertEqual(meta["rep"], 1)
                self.assertEqual(meta["target"], "jq")
                self.assertEqual(meta["fuzzer"], fuzzer)
                self.assertEqual(meta["commit"], "0123456789012345678901234567890123456789")
                self.assertEqual(meta["model"], None if fuzzer == "afl" else "sonnet")
                self.assertEqual(meta["methods"], {**{m: fuzzer == "smart" for m in ("m1", "m2", "m3", "m4")}, "m5": False})
                self.assertEqual(meta["seed_dir"], f"{self.root / 'seeds'} (test source)")
                self.assertEqual(meta["duration_sec"], 2)
                self.assertEqual(meta["cores"], 1)
                self.assertIn("Linux", meta["machine"])
                from datetime import datetime
                start = datetime.fromisoformat(meta["start_ts"]).timestamp()
                end = datetime.fromisoformat(meta["end_ts"]).timestamp()
                self.assertLessEqual(int(before), start)
                self.assertLessEqual(start, end)
                self.assertLessEqual(end, after)
                self.assertTrue((out / "queue_times.tsv").exists())

    def test_sigint_sigterm_clean_separate_groups_and_sessions(self):
        for sig, fuzzer in ((signal.SIGINT, "hyllfuzz"), (signal.SIGTERM, "smart")):
            with self.subTest(signal=sig):
                for name in ("child-ready", "pids.json"):
                    (self.root / name).unlink(missing_ok=True)
                proc = self.start(fuzzer, "jq", 3, 60, CHILD="wait")
                self.wait_file(self.root / "pids.json", proc)
                pids = json.loads((self.root / "pids.json").read_text())
                proc.send_signal(sig)
                stdout, stderr = proc.communicate(timeout=15)
                self.assertEqual(proc.returncode, 128 + sig, stdout + stderr)
                self.assertEqual(self.status(fuzzer)["status"], "interrupted")
                self.assertEqual(self.status(fuzzer)["exit_code"], 128 + sig)
                self.assertFalse(self.out(fuzzer, 2).exists())
                self.assertTrue((self.out(fuzzer) / "queue_times.tsv").exists())
                for pid in pids:
                    self.assertFalse(Path(f"/proc/{pid}").exists(), f"surviving child {pid}")

    def test_orphans_are_reaped_after_normal_launcher_exit(self):
        result = self.run_cli("afl", "jq", 1, 10, CHILD="orphan")
        self.assertEqual(result.returncode, 0, result.stderr)
        for pid in json.loads((self.root / "pids.json").read_text()):
            self.assertFalse(Path(f"/proc/{pid}").exists())

    def test_llm_lock_blocks_second_group_but_allows_afl_and_releases(self):
        proc = self.start("hyllfuzz", "jq", 1, 60, CHILD="wait")
        self.wait_file(self.root / "pids.json", proc)
        other = self.run_cli("smart", "jq", 1, 10)
        self.assertEqual(other.returncode, 2)
        self.assertIn("another B5 LLM experiment", other.stderr)
        self.assertFalse(self.out("smart").exists())
        self.assertEqual(self.run_cli("afl", "jq", 1, 10).returncode, 0)
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=15)
        self.assertEqual(self.run_cli("smart", "jq", 1, 10).returncode, 0)


if __name__ == "__main__":
    unittest.main()
