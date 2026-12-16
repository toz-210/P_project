"""
Unit tests for the "queue" rule of method 3 (project_docs/incidents.md 5-7):
input_probe.condition_profiles, queue_seeds, judge_profiles and check with
PROBE_RULE "queue". The program under test is the fake AutoTrace build of
test_fast_check.py; autobug must never run. The LLM is never called.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import input_probe  # noqa: E402
import llm_log  # noqa: E402
from test_fast_check import FAKE_SUBJECT, write_script  # noqa: E402

# Fails the test if the queue rule ever calls autobug.
NO_AUTOBUG = "#!/bin/sh\necho called >> \"$FAKE_COUNT\"\nexit 1\n"


class QueueRuleBase(unittest.TestCase):
    def setUp(self):
        input_probe.reset()
        self.tmp = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.tmp.name)
        self.src_dir = os.path.join(root, "src")
        os.makedirs(self.src_dir)
        self.subject = os.path.join(root, "subject")
        self.autobug = os.path.join(root, "autobug")
        write_script(self.subject, FAKE_SUBJECT)
        write_script(self.autobug, NO_AUTOBUG)
        self.count_file = os.path.join(root, "count")
        self.queue = os.path.join(root, "queue")
        os.makedirs(self.queue)
        self.n = 0
        self.seed = self.add("xa0")
        self.cond = os.path.join(self.src_dir, "parse.c") + ":42"
        self.log_path = os.path.join(root, "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="t", source_code_dir=self.src_dir)
        names = ("PROBE_RULE", "PROBE_QUEUE_SEEDS", "PROBE_MIN_REACHED", "fuzzer_seed_queue")
        self.saved = {n: getattr(globals, n) for n in names}
        globals.PROBE_RULE = "queue"
        globals.fuzzer_seed_queue = self.queue
        self.cwd = os.getcwd()
        self.run_dir = os.path.join(root, "run")
        os.makedirs(self.run_dir)
        os.chdir(self.run_dir)
        self.env = mock.patch.dict(os.environ, {"FAKE_SRC": self.src_dir,
                                                "FAKE_COUNT": self.count_file,
                                                "FAKE_HIDE_COND": "0"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        os.chdir(self.cwd)
        for n, v in self.saved.items():
            setattr(globals, n, v)
        input_probe.reset()
        self.tmp.cleanup()

    def add(self, data: str) -> str:
        path = os.path.join(self.queue, "id:%06d,src:000000" % self.n)
        self.n += 1
        with open(path, "wb") as f:
            f.write(data.encode())
        return path

    def check(self):
        return input_probe.check(self.cond, self.seed, self.autobug, self.src_dir,
                                 self.subject, "@@", rng=random.Random(1))

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f]

    def autobug_calls(self):
        return os.path.getsize(self.count_file) if os.path.exists(self.count_file) else 0


class ProfileTest(QueueRuleBase):
    def profile(self, data):
        key = input_probe.norm_key(self.cond)
        return input_probe.profile_input(self.subject, "@@", data.encode(), [key],
                                         self.src_dir)[key]

    def test_hits_count_runs_of_the_line_not_its_entries(self):
        # the condition line is written twice around a call: still one run
        self.assertEqual(self.profile("xa0")[0], 1)
        self.assertEqual(self.profile("xL0")[0], 2)   # a second loop iteration
        self.assertEqual(self.profile("na0"), (0, frozenset()))

    def test_called_function_lines_do_not_change_the_profile(self):
        self.assertEqual(self.profile("xa0"), self.profile("xa2"))

    def test_several_conditions_in_one_pass_match_one_at_a_time(self):
        key = input_probe.norm_key(self.cond)
        other = os.path.join(self.src_dir, "main.c") + ":2"
        work = tempfile.mkdtemp(dir=self.tmp.name)
        trace = input_probe._trace(self.subject, "@@", b"xL1", work)
        both = input_probe.condition_profiles(trace, [key, other], self.src_dir)
        self.assertEqual(both[key], input_probe.condition_profiles(trace, [key], self.src_dir)[key])
        self.assertEqual(both[other],
                         input_probe.condition_profiles(trace, [other], self.src_dir)[other])
        self.assertEqual(both[other][0], 1)
        self.assertEqual(input_probe.successor_signatures(trace, key, self.src_dir), both[key][1])


class QueueSeedsTest(QueueRuleBase):
    def test_distinct_contents_without_the_seed_and_only_queue_entries(self):
        self.add("xa0")                      # same as the seed
        self.add("xb0")
        self.add("xb0")                      # duplicate
        self.add("")                         # empty
        with open(os.path.join(self.queue, ".state"), "w") as f:
            f.write("not a seed")
        got = input_probe.queue_seeds(self.queue, 8, random.Random(0), b"xa0")
        self.assertEqual(sorted(d for _, d in got), [b"xb0"])

    def test_at_most_n(self):
        for i in range(5):
            self.add("x%d0" % i)
        self.assertEqual(len(input_probe.queue_seeds(self.queue, 3, random.Random(0))), 3)

    def test_missing_directory_gives_nothing(self):
        self.assertEqual(input_probe.queue_seeds("/nonexistent/q", 3, random.Random(0)), [])


class JudgeProfilesTest(unittest.TestCase):
    def test_rules(self):
        a = (1, frozenset({("l1",)}))
        self.assertTrue(input_probe.judge_profiles(a, [a, a, None]))
        self.assertFalse(input_probe.judge_profiles(a, [a, (2, a[1])]))          # hits
        self.assertFalse(input_probe.judge_profiles(a, [a, (1, frozenset())]))   # lines
        self.assertFalse(input_probe.judge_profiles(a, [(0, frozenset())]))      # unreached
        self.assertIsNone(input_probe.judge_profiles(a, [a, None]))              # too few ran
        self.assertIsNone(input_probe.judge_profiles((0, frozenset()), [a, a]))  # seed misses
        self.assertIsNone(input_probe.judge_profiles(None, [a, a]))

    def test_why_differs(self):
        a = (1, frozenset({("l1",)}))
        self.assertEqual(input_probe.why_differs(a, (0, frozenset())), "unreached")
        self.assertEqual(input_probe.why_differs(a, (3, a[1])), "hits")
        self.assertEqual(input_probe.why_differs(a, (1, frozenset())), "lines")


class CheckQueueTest(QueueRuleBase):
    def test_same_path_in_every_seed_is_deferred_without_autobug(self):
        self.add("xb1")
        self.add("xc2")
        self.assertTrue(self.check())
        self.assertIn(self.cond, input_probe.deferred())
        records = self.records()
        self.assertEqual([r["decision"] for r in records], ["defer"])
        self.assertEqual(records[0]["reason"], "input_independent")
        self.assertEqual(self.autobug_calls(), 0)

    def test_other_branch_in_one_seed_is_dependent(self):
        self.add("xb1")
        self.add("yb1")                      # goes to parse.c:45
        self.assertFalse(self.check())
        self.assertTrue(input_probe.is_checked(self.cond))
        self.assertEqual(input_probe.deferred(), set())
        self.assertEqual(self.records(), [])

    def test_more_runs_of_the_line_is_dependent(self):
        # a roadblock no mutant flips: every seed takes the same branch, but the
        # number of runs depends on the input (a parser loop)
        self.seed = self.add("ya0")
        self.add("yb1")
        self.add("yL1")                      # one more iteration, same branch
        self.assertFalse(self.check())

    def test_seed_that_misses_the_condition_line_is_dependent(self):
        self.add("xb1")
        self.add("nb1")
        self.assertFalse(self.check())

    def test_too_few_queue_seeds_is_undecided_and_not_deferred(self):
        self.add("xb1")                      # only one other seed
        self.assertFalse(self.check())
        self.assertTrue(input_probe.is_checked(self.cond))
        self.assertEqual(self.records(), [])

    def test_seed_that_does_not_reach_is_undecided(self):
        self.seed = self.add("na0")
        self.add("xb1")
        self.add("xc1")
        self.assertFalse(self.check())
        self.assertEqual(input_probe.deferred(), set())

    def test_mutant_rule_still_available(self):
        globals.PROBE_RULE = "mutants"
        with mock.patch.object(input_probe, "_check_queue") as queue:
            self.check()
        queue.assert_not_called()


if __name__ == "__main__":
    unittest.main()
