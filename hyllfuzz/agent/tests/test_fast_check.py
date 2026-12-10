"""
Unit tests for the fast branch check (input_probe.successor_signatures and
input_probe.Prober) and its use by method 3 (input_probe.check) and method 1
(dict_stage.find_flip). The program under test and autobug are small fake
scripts that write traces in the AutoTrace format; the LLM is never called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import os
import random
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dict_stage  # noqa: E402
import globals  # noqa: E402
import input_probe  # noqa: E402
import llm_log  # noqa: E402

# The fake AutoTrace build writes a trace like the real one:
#   main() runs parse.c:42 (unless the input starts with "n"), whose condition
#   calls util.c (1..3 lines, set by the third byte), then parse.c:43 if the
#   input starts with "x" (branch 1), else parse.c:45 (branch 2). If the second
#   byte is "L" the condition runs a second time (a loop) and goes to parse.c:45.
# Lines of xparse.c (another file whose name ends like parse.c) follow, to
# check that trimming keeps only the condition's file.
# FAKE_HIDE_COND=1 leaves the condition line out of the trace (as a condition
# written over several lines can).
FAKE_SUBJECT = """#!/usr/bin/env python3
import os, sys
last = sys.argv[-1] if len(sys.argv) > 1 else ""
data = open(last, "rb").read() if os.path.isfile(last) else sys.stdin.buffer.read()
src = os.environ["FAKE_SRC"]
hide = os.environ.get("FAKE_HIDE_COND") == "1"
out = ["CLL #1 %s/main.c:1" % src, "EXE #1 %s/main.c:2" % src]
if data[:1] != b"n":
    if not hide:
        out.append("EXE #1 %s/parse.c:42" % src)
    out.append("CLL #1 %s/util.c:5" % src)
    for i in range((data[2] if len(data) > 2 else 0) % 3 + 1):
        out.append("EXE #1 %s/util.c:%d" % (src, 6 + i))
    out.append("RET #1 %s/util.c:9" % src)
    if not hide:
        out.append("EXE #1 %s/parse.c:42" % src)
    out.append("EXE #1 %s/parse.c:%d" % (src, 43 if data[:1] == b"x" else 45))
    if data[1:2] == b"L":
        out += ["EXE #1 %s/parse.c:42" % src, "EXE #1 %s/parse.c:45" % src]
out += ["EXE #1 %s/xparse.c:42" % src, "EXE #1 %s/main.c:9" % src, "RET #1 %s/main.c:10" % src]
open(os.environ["TRACE_DUMP"], "w").write("\\n".join(out) + "\\n")
"""

# The fake autobug counts its calls, records the files named in the trace it
# got, and reads the branches of parse.c:42 from the trace.
FAKE_AUTOBUG = """#!/usr/bin/env python3
import os, sys
cmd, src, trace = sys.argv[1], sys.argv[2], sys.argv[3]
assert cmd == "get-branch"
with open(os.environ["FAKE_COUNT"], "a") as f:
    f.write("x")
locs = [l.split(" ")[-1] for l in open(trace).read().split("\\n") if l]
with open(os.environ["FAKE_FILES"], "a") as f:
    f.write(" ".join(sorted({os.path.basename(l.rpartition(":")[0]) for l in locs})) + "\\n")
taken = sorted({1 if l.endswith("/parse.c:43") else 2 for l in locs
                if l.endswith("/parse.c:43") or l.endswith("/parse.c:45")})
lines = []
if taken:
    lines.append(f"{src}/parse.c:42 [{','.join(map(str, taken))}]/2")
open("BRANCH.dump", "w").write("\\n".join(lines) + "\\n")
"""


def write_script(path, body):
    with open(path, "w") as f:
        f.write(body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


class SignatureTest(unittest.TestCase):
    """successor_signatures on hand-written traces."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.realpath(self.tmp.name)
        self.key = self.src + "/a.c:10"

    def tearDown(self):
        self.tmp.cleanup()

    def sigs(self, events, key=None, src=None, n=3):
        path = os.path.join(self.tmp.name, "TRACE.dump")
        with open(path, "w") as f:
            for e in events:
                kind, loc = e.split(" ", 1)
                if not loc.startswith("/"):
                    loc = self.src + "/" + loc
                f.write(f"{kind} #1 {loc}\n")
        return input_probe.successor_signatures(path, key or self.key, src or self.src, n)

    def loc(self, s):
        return self.src + "/" + s

    def test_next_lines_of_the_same_function(self):
        got = self.sigs(["EXE a.c:9", "EXE a.c:10", "EXE a.c:11", "EXE a.c:12", "EXE a.c:13",
                         "EXE a.c:14"])
        self.assertEqual(got, {(self.loc("a.c:11"), self.loc("a.c:12"), self.loc("a.c:13"))})

    def test_lines_of_called_functions_are_skipped(self):
        got = self.sigs(["EXE a.c:10", "CLL b.c:1", "EXE b.c:2", "EXE b.c:3", "RET b.c:4",
                         "EXE a.c:10", "EXE a.c:11", "EXE a.c:12"], n=2)
        self.assertEqual(got, {(self.loc("a.c:11"), self.loc("a.c:12"))})

    def test_a_line_written_several_times_counts_once(self):
        got = self.sigs(["EXE a.c:10", "EXE a.c:10", "EXE a.c:11", "EXE a.c:11", "EXE a.c:12"],
                        n=2)
        self.assertEqual(got, {(self.loc("a.c:11"), self.loc("a.c:12"))})

    def test_return_and_end_close_a_signature(self):
        got = self.sigs(["CLL a.c:1", "EXE a.c:10", "EXE a.c:11", "RET a.c:20", "EXE m.c:5",
                         "EXE m.c:6", "EXE m.c:7"])
        self.assertEqual(got, {(self.loc("a.c:11"), input_probe.RETURNED)})
        got = self.sigs(["EXE a.c:10", "EXE a.c:11"])
        self.assertEqual(got, {(self.loc("a.c:11"), input_probe.ENDED)})

    def test_each_loop_iteration_is_one_signature(self):
        got = self.sigs(["EXE a.c:10", "EXE a.c:11", "EXE a.c:10", "EXE a.c:13"], n=1)
        self.assertEqual(got, {(self.loc("a.c:11"),), (self.loc("a.c:13"),)})

    def test_unreached_condition_gives_none(self):
        self.assertIsNone(self.sigs(["EXE a.c:9", "EXE a.c:110", "EXE b.c:10", "EXE a.c:11"]))

    def test_trace_paths_under_another_prefix_match_by_source_relative_path(self):
        key = self.src + "/src/a.c:10"
        got = self.sigs(["EXE /build/x/src/a.c:10", "EXE /build/x/src/a.c:11"],
                        key=key, src=self.src, n=1)
        self.assertEqual(got, {("/build/x/src/a.c:11",)})

    def test_missing_trace_gives_none(self):
        self.assertIsNone(input_probe.successor_signatures(
            os.path.join(self.tmp.name, "none"), self.key, self.src))


class Base(unittest.TestCase):
    def setUp(self):
        input_probe.reset()
        dict_stage.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.tmp.name)
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        self.subject = os.path.join(root, "subject")
        self.autobug = os.path.join(root, "autobug")
        write_script(self.subject, FAKE_SUBJECT)
        write_script(self.autobug, FAKE_AUTOBUG)
        self.count_file = os.path.join(root, "count")
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"
        self.log_path = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="t", source_code_dir=self.src_dir)
        self.files_file = os.path.join(root, "files")
        self.saved = {n: getattr(globals, n)
                      for n in ("FAST_BRANCH_CHECK", "PROBE_MUTANTS", "TRIM_TRACE", "PROBE_RULE")}
        globals.FAST_BRANCH_CHECK = True
        globals.PROBE_RULE = "mutants"   # these tests are about the mutant rule
        globals.TRIM_TRACE = True
        self.cwd = os.getcwd()
        self.run_dir = os.path.join(root, "run")
        os.makedirs(self.run_dir)
        os.chdir(self.run_dir)
        self.env = mock.patch.dict(os.environ, {"FAKE_SRC": self.src_dir,
                                                "FAKE_COUNT": self.count_file,
                                                "FAKE_FILES": self.files_file,
                                                "FAKE_HIDE_COND": "0"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        input_probe.reset()
        dict_stage.reset()
        self.tmp.cleanup()

    def get_branch_calls(self):
        if not os.path.exists(self.count_file):
            return 0
        with open(self.count_file) as f:
            return len(f.read())

    def files_seen(self):
        """Per get-branch call, the source files named in the trace it got."""
        if not os.path.exists(self.files_file):
            return []
        with open(self.files_file) as f:
            return [line.split() for line in f.read().splitlines()]

    def prober(self):
        return input_probe.Prober(self.autobug, self.src_dir, self.subject, "@@", self.cond)


class ProberTest(Base):
    def test_seed_runs_get_branch_once_and_learns_its_lines(self):
        p = self.prober()
        self.assertEqual(p.set_seed(b"xa\x00"), frozenset({1}))
        self.assertEqual(self.get_branch_calls(), 1)
        self.assertIsNotNone(p.seed_sigs)

    def test_candidate_on_the_seed_path_skips_get_branch(self):
        p = self.prober()
        p.set_seed(b"xa\x00")
        self.assertEqual(p.taken(b"xb\x00zz"), frozenset({1}))
        self.assertEqual(p.taken(b"xc\x01"), frozenset({1}))   # different lines in util.c only
        self.assertEqual(self.get_branch_calls(), 1)
        self.assertEqual((p.fast_skipped, p.precise), (2, 0))

    def test_candidate_off_the_seed_path_is_confirmed_by_get_branch(self):
        p = self.prober()
        p.set_seed(b"xa\x00")
        self.assertEqual(p.taken(b"ya\x00"), frozenset({2}))
        self.assertEqual(self.get_branch_calls(), 2)
        self.assertEqual((p.fast_skipped, p.precise), (0, 1))

    def test_candidate_that_does_not_reach_the_condition_gives_none_without_get_branch(self):
        p = self.prober()
        p.set_seed(b"xa\x00")
        self.assertIsNone(p.taken(b"na\x00"))
        self.assertEqual(self.get_branch_calls(), 1)

    def test_check_off_runs_get_branch_for_every_candidate(self):
        globals.FAST_BRANCH_CHECK = False
        p = self.prober()
        p.set_seed(b"xa\x00")
        self.assertEqual(p.taken(b"xb\x00"), frozenset({1}))
        self.assertEqual(p.taken(b"ya\x00"), frozenset({2}))
        self.assertEqual(self.get_branch_calls(), 3)
        self.assertIsNone(p.seed_sigs)

    def test_seed_trace_without_the_condition_line_falls_back_to_get_branch(self):
        os.environ["FAKE_HIDE_COND"] = "1"
        p = self.prober()
        self.assertEqual(p.set_seed(b"xa\x00"), frozenset({1}))
        self.assertIsNone(p.seed_sigs)
        self.assertEqual(p.taken(b"xb\x00"), frozenset({1}))
        self.assertEqual(p.taken(b"ya\x00"), frozenset({2}))
        self.assertEqual(self.get_branch_calls(), 3)

    def test_given_seed_branches_need_no_get_branch(self):
        p = self.prober()
        self.assertEqual(p.set_seed(b"xa\x00", seed_taken=frozenset({1})), frozenset({1}))
        self.assertEqual(self.get_branch_calls(), 0)

    def test_run_input_is_unchanged_and_always_runs_get_branch(self):
        taken = input_probe.run_input(self.autobug, self.src_dir, self.subject, "@@", b"xa")
        self.assertEqual(taken[input_probe.norm_key(self.cond)], frozenset({1}))
        input_probe.run_input(self.autobug, self.src_dir, self.subject, "@@", b"xa")
        self.assertEqual(self.get_branch_calls(), 2)
        self.assertEqual(os.listdir(self.run_dir), [])   # no trace or BRANCH.dump left here


class EqualityTest(Base):
    """incidents.md 5-5: a candidate whose signatures are a subset of the seed's
    is not "the same"; it goes through get-branch."""

    def test_subset_of_the_seed_signatures_goes_through_get_branch(self):
        saved = globals.FAST_CHECK_LINES
        self.addCleanup(setattr, globals, "FAST_CHECK_LINES", saved)
        globals.FAST_CHECK_LINES = 1     # signatures: (parse.c:43,) and (parse.c:45,)
        p = self.prober()
        self.assertEqual(p.set_seed(b"xL\x00"), frozenset({1, 2}))   # a loop: both branches
        self.assertEqual(p.taken(b"xa\x00"), frozenset({1}))         # one iteration only
        self.assertEqual(p.last_how, "precise")
        self.assertEqual(self.get_branch_calls(), 2)
        self.assertTrue(p.last_sigs < p.seed_sigs)

    def test_equal_signatures_are_decided_fast(self):
        p = self.prober()
        p.set_seed(b"xL\x00")
        self.assertEqual(p.taken(b"xL\x01"), frozenset({1, 2}))
        self.assertEqual(p.last_how, "fast")
        self.assertEqual(self.get_branch_calls(), 1)


class TrimTest(Base):
    """trim_trace and its use before get-branch (incidents.md 5-5, item 3)."""

    def test_trim_keeps_only_lines_of_the_condition_file(self):
        trace = os.path.join(self.tmp.name, "t.dump")
        out = os.path.join(self.tmp.name, "t.trim")
        with open(trace, "w") as f:
            f.write(f"CLL #1 {self.src_dir}/main.c:1\n"
                    f"EXE #1 {self.src_dir}/parse.c:42\n"
                    f"CLL #1 {self.src_dir}/parse.c:7\n"
                    f"EXE #1 {self.src_dir}/xparse.c:42\n"
                    f"RET #1 {self.src_dir}/parse.c:9\n"
                    f"EXE #1 parse.c:43\n")
        self.assertEqual(input_probe.trim_trace(trace, self.cond, out), 4)
        with open(out) as f:
            kept = f.read().splitlines()
        self.assertEqual([l.split(" ")[-1].rpartition("/")[2] for l in kept],
                         ["parse.c:42", "parse.c:7", "parse.c:9", "parse.c:43"])

    def test_get_branch_gets_the_trimmed_trace_and_the_same_answer(self):
        p = self.prober()
        self.assertEqual(p.set_seed(b"xa\x00"), frozenset({1}))
        self.assertEqual(p.taken(b"ya\x00"), frozenset({2}))
        self.assertEqual(p.taken(b"xL\x00"), frozenset({1, 2}))
        self.assertEqual(self.files_seen(), [["parse.c"]] * 3)
        globals.TRIM_TRACE = False
        q = self.prober()
        self.assertEqual(q.set_seed(b"xa\x00"), frozenset({1}))
        self.assertEqual(q.taken(b"ya\x00"), frozenset({2}))
        self.assertEqual(q.taken(b"xL\x00"), frozenset({1, 2}))
        self.assertIn("main.c", self.files_seen()[-1])

    def test_no_line_of_the_file_means_unreached_without_get_branch(self):
        globals.FAST_BRANCH_CHECK = False
        p = self.prober()
        p.set_seed(b"xa\x00")
        self.assertIsNone(p.taken(b"na\x00"))
        self.assertEqual(self.get_branch_calls(), 1)


class Method3Test(Base):
    def check(self, mutants):
        seed = os.path.join(self.tmp.name, "seed")
        with open(seed, "wb") as f:
            f.write(b"xyz12345")
        it = iter(mutants)
        with mock.patch.object(input_probe, "mutate", side_effect=lambda d, r: next(it)):
            return input_probe.check(self.cond, seed, self.autobug, self.src_dir,
                                     self.subject, "@@", rng=random.Random(1))

    def test_independent_verdict_uses_get_branch_for_the_seed_only(self):
        globals.PROBE_MUTANTS = 4
        self.assertTrue(self.check([b"xa1", b"xb2", b"xc3", b"xd4"]))
        self.assertEqual(self.get_branch_calls(), 1)
        self.assertIn(self.cond, input_probe.deferred())

    def test_dependent_mutant_is_found_through_get_branch(self):
        globals.PROBE_MUTANTS = 4
        self.assertFalse(self.check([b"xa1", b"ya2", b"xc3", b"xd4"]))
        self.assertEqual(self.get_branch_calls(), 2)       # the seed and the flipping mutant
        self.assertEqual(input_probe.deferred(), set())

    def test_same_verdicts_with_the_check_off(self):
        globals.PROBE_MUTANTS = 4
        globals.FAST_BRANCH_CHECK = False
        self.assertTrue(self.check([b"xa1", b"xb2", b"xc3", b"xd4"]))
        input_probe.reset()
        self.assertFalse(self.check([b"xa1", b"ya2", b"xc3", b"xd4"]))


class Method1Test(Base):
    def find(self, cands):
        with mock.patch.object(dict_stage, "candidates", return_value=cands):
            return dict_stage.find_flip(self.cond, b"xseed", "", {1}, self.autobug,
                                        self.src_dir, self.subject, "@@")

    def test_flip_is_found_and_same_path_candidates_skip_get_branch(self):
        found, tried = self.find([b"xa", b"xb", b"ya", b"xc"])
        self.assertEqual((found, tried), (b"ya", 3))
        self.assertEqual(self.get_branch_calls(), 1)       # only the flipping candidate

    def test_no_flip_runs_no_get_branch_when_every_candidate_follows_the_seed(self):
        found, tried = self.find([b"xa", b"xb", b"na"])
        self.assertEqual((found, tried), (None, 3))
        self.assertEqual(self.get_branch_calls(), 0)

    def test_same_result_with_the_check_off(self):
        globals.FAST_BRANCH_CHECK = False
        found, tried = self.find([b"xa", b"xb", b"ya", b"xc"])
        self.assertEqual((found, tried), (b"ya", 3))
        self.assertEqual(self.get_branch_calls(), 3)


if __name__ == "__main__":
    unittest.main()
