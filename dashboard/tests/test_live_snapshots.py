"""Offline snapshots during discovery, rotation and termination. No launcher."""
import json
import unittest

from dashboard.server import comparisons, run_key, selected_runs
from eval import cost, run_experiment, stats
from eval.run_data import read_run
from eval.tests import test_stats as fixtures


class LiveSnapshots(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ArtifactsTest()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.results.mkdir()

    def test_new_directory_cannot_reassign_an_existing_selection(self):
        def discover():
            return selected_runs([], self.f.results)

        self.assertEqual(discover(), [])
        active = self.f.make_run(coverage=False)
        original = run_key(discover()[0])
        added = self.f.make_run('afl', coverage=False)
        self.assertEqual(discover(), [added, active])
        self.assertEqual(selected_runs([added], self.f.results), discover())
        result = comparisons(discover(), {})
        self.assertEqual(result['keys'].index(original), 1)
        self.assertTrue(result['issues'][1])

    def test_pending_metadata_cannot_confirm_success(self):
        root = self.f.make_run(coverage=False)
        (root / 'run_meta.json').unlink()
        status = root.parent / '.runner/01.json'
        self.assertEqual(read_run(root)['state'], 'unknown')
        self.f.change_json(status, status='running')
        self.assertEqual(read_run(root)['state'], 'running')
        self.f.change_json(status, rep=2)
        self.assertEqual(read_run(root)['state'], 'unknown')
        self.assertTrue(self.f.load(root)['errors'])

    def test_reordered_append_truncate_and_final_link(self):
        root = self.f.make_run(methods={m: m == 'm5' for m in stats.METHODS})
        status = root.parent / '.runner/01.json'
        meta = root / 'run_meta.json'
        args = run_experiment.arguments(['smart', 'jq', '1', '100', '--methods', 'm5'])
        self.assertFalse(run_experiment.metadata_warnings(root, args, 1))
        end = json.loads(meta.read_text())['end_ts']
        self.f.change_json(meta, end_ts=None)
        self.assertTrue(run_experiment.metadata_warnings(root, args, 1))
        self.f.change_json(status, status='running')
        log = root / 'agent/llm_calls.jsonl'
        delayed = json.dumps(fixtures.call_record('jq-smart-01', 50000, elapsed=10))
        with log.open('a') as stream:
            stream.write(delayed[:15])
        incomplete = read_run(root)
        self.assertIsNone(incomplete['p1'])
        self.assertIsNone(incomplete['metrics']['cost_usd'])
        self.assertEqual(incomplete['metrics']['calls'], 1)
        with log.open('a') as stream:
            stream.write(delayed[15:] + '\n')
        snapshot = read_run(root)
        self.assertEqual([r['elapsed_sec'] for r in snapshot['metrics']['cumulative']], [10, 20])
        self.assertEqual(snapshot['metrics']['cost_usd'], 1.5)
        self.assertTrue(self.f.load(root)['errors'])
        log.write_text(delayed + '\n')
        self.assertEqual(read_run(root)['metrics']['calls'], 1)
        self.f.change_json(meta, end_ts=end)
        self.f.change_json(status, status='succeeded')
        self.assertEqual(read_run(root)['metrics']['cost_usd'], cost.analyze(log)['metrics']['cost_usd'])
        self.assertEqual(self.f.load(root)['values']['C1_usd'], .5)
        self.assertEqual(read_run(root)['p1']['covered'], 100)
        self.f.change_json(meta, exit_code=3)
        self.assertIsNone(read_run(root)['p1'])
        self.assertTrue(self.f.load(root)['errors'])
