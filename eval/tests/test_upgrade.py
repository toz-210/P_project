"""Synthetic supplementary analysis regression tests."""
import json
from pathlib import Path
import tempfile
import unittest
from eval.cost import analyze
from eval.log_reader import LogRead, record_errors
from eval.method_analysis import analyze_methods
from eval.tests.test_stats import call_record
from eval.stats import describe

FIXTURE = Path(__file__).parents[1] / 'fixtures/results/jq/smart/01/agent/llm_calls.jsonl'

class UpgradeTests(unittest.TestCase):
    def test_official_totals_unchanged(self):
        r = analyze(FIXTURE, exclude_first_sec=90)
        self.assertEqual(r['metrics']['tokens']['total'], 24566)
        self.assertAlmostEqual(r['metrics']['cost_usd'], .027426)

    def test_cutoff_is_inclusive_call_end(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'calls.jsonl'
            p.write_text('\n'.join(json.dumps(call_record('mujs-smart-01', elapsed=t)) for t in (89,90,91)))
            r = analyze(p, exclude_first_sec=90)
            self.assertEqual(r['metrics']['calls'], 3)
            self.assertEqual(r['auxiliary_exclusion']['metrics']['calls'], 2)

    def test_defer_followup_not_savings(self):
        defer = call_record('mujs-smart-01', elapsed=5, decision='defer', reason='input_independent', result=None, model=None, output_tokens=0)
        r = analyze_methods(LogRead([call_record('mujs-smart-01', elapsed=10),defer], [], 'ok'))
        self.assertEqual(r['deferred_called'], 1)
        self.assertEqual(r['deferred'][0]['seconds_to_first_call_end'], 5)
        self.assertNotIn('saved_calls', r)

    def test_new_edges_and_reason_are_supported(self):
        self.assertEqual(record_errors(call_record('mujs-smart-01', new_edges=8, reason=None)), [])

    def test_extended_descriptives(self):
        r = describe([1,2,3,4], extended=True)
        self.assertAlmostEqual(r['iqr'], 1.5)
        self.assertAlmostEqual(r['standard_deviation'], (5/3)**.5)

    def test_running_tail_still_invalid_for_pricing(self):
        from eval.log_reader import read_log
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'calls.jsonl'
            p.write_text(json.dumps(call_record('mujs-smart-01')) + '\n{"ts":')
            log = read_log(p, running=True)
            self.assertEqual(log.state, 'partial')
            self.assertIn('in-flight', log.warnings[0])
            self.assertIsNone(analyze(p)['metrics']['cost_usd'])

    def test_profile_args_and_target(self):
        from eval.coverage import options
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'mujs.json'
            p.write_text(json.dumps({'target': 'mujs', 'binary': '/example/mujs', 'args': '@@'}))
            args = options(['run', 'build', '--target-config', str(p)])
            self.assertEqual(args.target_args, ['@@'])
            self.assertEqual(args.profile_target, 'mujs')

    def test_explicit_duration_tolerance(self):
        from datetime import timedelta
        from eval.tests.test_stats import ArtifactsTest, START, write_json
        from eval.stats import analyze as stats_analyze
        helper = ArtifactsTest()
        helper.setUp()
        try:
            a = helper.make_run(rep=1)
            b = helper.make_run(rep=2)
            meta = json.loads((b / 'run_meta.json').read_text())
            meta['end_ts'] = (START + timedelta(seconds=101)).isoformat()
            write_json(b / 'run_meta.json', meta)
            strict = stats_analyze([a,b], demo=True)
            relaxed = stats_analyze([a,b], demo=True, duration_tolerance_sec=1)
            self.assertEqual(len(strict['cohorts']), 2)
            self.assertEqual(len(relaxed['cohorts']), 1)
            self.assertEqual(relaxed['runs'][1]['duration'], 101)
        finally:
            helper.doCleanups()

    def test_allowlist_does_not_capture_secret(self):
        from unittest.mock import patch
        from eval.run_experiment import reproducibility
        with patch.dict('os.environ', {'PROBE_RULE': 'mutants', 'ANTHROPIC_API_KEY': 'test-secret'}):
            r = reproducibility('jq')
        self.assertEqual(r['explicit_parameters']['PROBE_RULE'], 'mutants')
        self.assertNotIn('test-secret', json.dumps(r))
        self.assertIsNone(r['effective_defaults'])
