"""Synthetic final-study checks. No producer or external model is executed."""
from datetime import timedelta
import json
from pathlib import Path
import shutil
import unittest

from eval import stats, cost
from eval.imports import configuration, count_imports
from eval.tests import test_stats as cases

M5 = {f'm{i}': i == 5 for i in range(1, 6)}
FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/results/jq/smart/01'


class FinalStudy(unittest.TestCase):
    def setUp(self):
        self.data = cases.ArtifactsTest()
        self.data.setUp()
        self.addCleanup(self.data.doCleanups)

    def run_dir(self, fuzzer='smart', rep=1, **kwargs):
        if fuzzer == 'smart':
            kwargs.setdefault('methods', M5)
        out = self.data.make_run(fuzzer, rep, **kwargs)
        self.data.change_json(out / 'run_meta.json', duration_sec=14400,
                              end_ts=(cases.START + timedelta(hours=4)).isoformat())
        queue = out / 'master/queue'
        queue.mkdir(parents=True)
        (queue / 'id:000000,orig:seed').touch()
        return out

    def report(self):
        return stats.analyze(stats.discover([self.data.results]), demo=True, final_study=True)

    def test_one_call_three_direct_imports(self):
        root = self.run_dir()
        for i in range(1, 4):
            (root / 'master/queue' / f'id:{i:06d},sync:agent,src:{i:06d},+cov').touch()
        (root / 'master/queue/id:000004,src:000001,op:havoc').touch()
        (root / 'master/queue/id:000005,sync:agent2,src:000010').touch()
        log = cost.analyze(root / 'agent/llm_calls.jsonl')
        self.assertTrue(log['valid'])
        self.assertEqual(log['metrics']['calls'], 1)
        self.assertEqual(log['metrics']['results']['solved'], 1)
        self.assertEqual(log['metrics']['solved_roadblocks'], 1)
        self.assertEqual(log['imports']['agent_imports'], 3)
        self.assertEqual(log['imports']['imports_per_call'], 3)
        self.assertAlmostEqual(log['imports']['usd_per_import'], 1 / 3)
        self.assertIsNone(log['imports']['exact_successes'])
        self.assertIsNone(log['imports']['incidental_successes'])
        self.assertEqual(self.report()['runs'][0]['values']['imports_per_call'], 3)

    def test_missing_empty_and_zero_are_distinct(self):
        root = self.run_dir()
        self.assertEqual(count_imports(root)[0], 0)
        self.assertIsNone(cost.analyze(root / 'agent/llm_calls.jsonl')['imports']['usd_per_import'])
        (root / 'master/queue/id:000000,orig:seed').unlink()
        self.assertIsNone(count_imports(root)[0])
        self.assertIsNone(count_imports(root / 'missing')[0])
        self.assertIsNone(self.report()['runs'][0]['values']['agent_imports'])

    def test_no_calls_afl_and_baseline_alone(self):
        self.run_dir('afl')
        self.run_dir('hyllfuzz')
        report = self.report()
        self.assertEqual(len(report['cohorts'][0]['groups']), 2)
        self.assertEqual(report['runs'][0]['values']['normalized_C1_usd'], 0)
        self.assertIsNone(report['runs'][0]['values']['imports_per_call'])
        self.assertTrue(all(not c['goals'] for c in report['comparisons']))

    def test_preserve_fixture_and_unpriceable_filter(self):
        path = FIXTURE / 'agent/llm_calls.jsonl'
        m = cost.analyze(path)['metrics']
        self.assertEqual(m['cost_usd'], .027426)
        self.assertEqual(m['normalized_cost_usd'], (2 * (23270 - 17960) + .1 * 17960 + 10 * 1296) / 1e6)
        self.assertEqual(m['tokens']['total'], 24566)
        root = self.run_dir()
        self.data.write_log(root, [cases.call_record('jq-smart-01', model='sonnet'),
                                   cases.call_record('jq-smart-01', elapsed=91)])
        r = cost.analyze(root / 'agent/llm_calls.jsonl', exclude_first_sec=90)
        self.assertIsNone(r['metrics']['normalized_cost_usd'])
        self.assertIsNone(r['auxiliary_exclusion']['metrics']['normalized_cost_usd'])

    def test_separate_verdict_and_statistical_evidence(self):
        for rep in range(1, 6):
            base = self.run_dir('hyllfuzz', rep)
            self.data.write_log(base, [cases.call_record(f'jq-hyllfuzz-{rep:02d}', 0,
                input_tokens=400000, cache_write_tokens=400000)])
            self.run_dir('smart', rep, cost=.7, covered=95)
        c = self.report()['comparisons'][0]
        self.assertEqual(c['goals']['C1_usd']['status'], 'met')
        self.assertEqual(c['normalized_goal']['status'], 'not_met')
        self.assertEqual(c['goals']['P1_branches']['status'], 'met')
        self.assertAlmostEqual(c['relative_means']['normalized_C1_usd']['reduction_percent'], 12.5)
        self.assertAlmostEqual(c['relative_means']['C1_usd']['reduction_percent'], 30)
        self.assertAlmostEqual(c['metrics']['C1_usd']['p_two_sided'], 2/252)
        self.assertEqual(c['metrics']['C1_usd']['a12'], 0)
        self.assertTrue(c['metrics']['normalized_C1_usd']['significant_at_005'])
        self.assertFalse(c['normalized_goal']['incomplete_sample'])

    def test_only_eligible_samples_and_override_evidence(self):
        self.run_dir()
        self.run_dir(rep=2, methods=dict(M5, m1=True))
        bad = self.run_dir(rep=3)
        self.data.change_json(bad / 'run_meta.json', exit_code=3)
        dirty = self.run_dir(rep=4)
        self.data.change_json(dirty.parent / '.runner/04.json', reproducibility={'tracked_worktree_dirty': True})
        short = self.run_dir(rep=5)
        self.data.change_json(short / 'run_meta.json', duration_sec=3600)
        report = self.report()
        self.assertEqual(sum(r['values']['C1_usd'] is not None for r in report['runs']), 1)
        primary = next(c for c in report['comparisons'] if c['goals'])
        self.assertTrue(primary['normalized_goal']['incomplete_sample'])
        self.assertEqual(report['runs'][0]['configuration']['inferred_default_sec'], 30)
        override = configuration({'methods': M5, 'fuzzer': 'smart'},
                                 {'explicit_parameters': {'MIN_CALL_INTERVAL_SEC': '45'}})
        self.assertEqual(override['interval_override'], '45')
        self.assertIsNone(override['inferred_default_sec'])
        self.assertIsNone(override['observed_interval_sec'])

    def test_targets_never_pool(self):
        root = self.run_dir()
        other = self.data.results / 'mujs/smart/01'
        shutil.copytree(root, other)
        self.data.change_json(other / 'run_meta.json', target='mujs', run_id='mujs-smart-01')
        self.data.write_log(other, [cases.call_record('mujs-smart-01')])
        r = self.report()
        self.assertEqual(len(r['cohorts']), 2)
        self.assertTrue(all(c['groups'][0]['metrics']['C1_usd']['n'] == 1 for c in r['cohorts']))

    def test_png_export_and_unavailable_verdict(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest('optional matplotlib missing')
        from eval.presentation import export
        for rep in (1, 2):
            self.run_dir('afl', rep)
            self.run_dir('hyllfuzz', rep)
            root = self.run_dir('smart', rep, cost=.7, covered=95)
            for n in range(1, 4):
                (root / 'master/queue' / f'id:{n:06d},sync:agent,src:{n:06d}').touch()
        report = self.report()
        primary = next(c for c in report['comparisons'] if c['goals'])
        self.assertTrue(primary['normalized_goal']['incomplete_sample'])
        stats.write_outputs(report, self.data.output)
        index = export(report, self.data.output)
        self.assertEqual(len(index), 12)
        for name, label in index.items():
            file = self.data.output / 'figures' / name
            if name.endswith('-11.png'):
                self.assertIn('N/A', label)
                self.assertFalse(file.exists())
            else:
                self.assertTrue(file.is_file(), label)
                self.assertEqual(file.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')

    def test_dashboard_comparisons_match_statistics(self):
        from dashboard.server import comparisons
        from eval.run_data import read_run
        for rep in (1, 2):
            self.run_dir('hyllfuzz', rep)
            root = self.run_dir('smart', rep, cost=.7, covered=95)
        actual = comparisons(stats.discover([self.data.results]), {})
        self.assertEqual(actual['pairs'][0]['relative'], self.report()['comparisons'][0]['relative_means'])
        self.assertEqual(read_run(root)['configuration']['inferred_default_sec'], 30)
        self.data.change_json(root / 'run_meta.json', exit_code=3)
        self.assertEqual(read_run(root)['state'], 'failed')

    def test_preserved_archive_mtime_and_non_overwrite(self):
        import io
        import tarfile
        from eval.unpack_results import unpack
        stamp = '1796180401.123456789'
        archive = self.data.root / 'sample.tar.gz'
        with tarfile.open(archive, 'w:gz') as tar:
            for filename in ('run_meta.json', 'master/queue/id:000000,orig:seed'):
                item = tarfile.TarInfo('results/jq/afl/01/' + filename)
                item.pax_headers = {'mtime': stamp}
                item.size = 2
                tar.addfile(item, io.BytesIO(b'{}'))
        dest = self.data.root / 'unpacked'
        unpack(archive, dest, snapshot=True)
        run = dest / 'results/jq/afl/01'
        self.assertIn(stamp, (run / 'queue_times.tsv').read_text())
        with self.assertRaises(FileExistsError):
            unpack(archive, dest)

    def test_reject_archive_traversal(self):
        import tarfile
        from eval.unpack_results import unpack
        archive = self.data.root / 'test.tar'
        with tarfile.open(archive, 'w') as tar:
            tar.addfile(tarfile.TarInfo('../escape'))
        with self.assertRaises(ValueError):
            unpack(archive, self.data.root / 'new')
        self.assertFalse((self.data.root / 'escape').exists())

    def test_approved_commit_sets_are_explicit_and_do_not_override_other_conditions(self):
        a, b = self.run_dir('hyllfuzz'), self.run_dir()
        commits = ['a'*40, 'b'*40]
        for root, commit in zip((a, b), commits):
            self.data.change_json(root / 'run_meta.json', commit=commit)
        self.assertEqual(len(self.report()['cohorts']), 2)
        paths = stats.discover([self.data.results])
        review = {'jq': {'commits': commits, 'approval': 'synthetic review'}}
        report = stats.analyze(paths, demo=True, reviewed_commits=review)
        self.assertEqual(len(report['cohorts']), 1)
        self.assertEqual(report['runs'][0]['meta']['commit'], commits[0])
        self.data.change_json(b / 'run_meta.json', machine='another')
        self.assertEqual(len(stats.analyze(paths, demo=True, reviewed_commits=review)['cohorts']), 2)
        with self.assertRaises(ValueError):
            stats.analyze(paths, demo=True, reviewed_commits={'jq': {'commits': commits}})

    def test_queue_mismatch_preserves_valid_cost_and_dirty_commit_excluded(self):
        root = self.run_dir()
        (root / 'queue_times.tsv').write_text('name\tmtime\nother\t1\n')
        run = self.report()['runs'][0]
        self.assertIsNone(run['values']['agent_imports'])
        self.assertEqual(run['values']['C1_usd'], 1)
        self.data.change_json(root / 'run_meta.json', commit='old-dirty')
        self.assertIsNone(self.report()['runs'][0]['values']['C1_usd'])

    def test_mismatched_b5_request_is_excluded(self):
        root = self.run_dir()
        self.data.change_json(root.parent / '.runner/01.json',
                              command=['bash', 'run_one.sh', 'smart', 'jq', 'out', '14400', '--methods', 'm1'])
        self.assertIn('method arguments mismatch', self.report()['runs'][0]['errors'][0])
