"""Validate final snapshots without executing a target, sandbox or coverage tool."""
from datetime import timedelta
import unittest
from unittest.mock import patch

from eval import coverage as b4, stats
from eval.run_data import read_run
from eval.tests import test_stats as fixtures


class FinalCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ArtifactsTest()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.root = self.f.make_run(coverage=False)
        self.queue = self.root / 'master/queue'
        self.queue.mkdir(parents=True)
        self.files = ['id:000000,orig:seed', 'id:000001,src:000000']
        for name in self.files:
            (self.queue / name).write_bytes(b'mock')
        start = int(fixtures.START.timestamp())
        self.stats = self.queue.parent / 'fuzzer_stats'
        self.stats.write_text(f'paths_total : 2\nstart_time : {start}\nlast_update : {start+99}\n')
        self.tsv = self.root / 'queue_times.tsv'

    def test_final_inventory_without_seed_times_only(self):
        for stamp in (None, '1', 'NaN'):
            if stamp:
                self.tsv.write_text('name\tmtime\n' + ''.join(f'{n}\t{stamp}\n' for n in self.files))
            with self.assertRaises(b4.MeasurementError):
                b4.load_queue(self.root)
            _, seeds = b4.load_queue(self.root, final_only=True)
            self.assertEqual([(s[0], s[1]) for s in seeds], [(None, n) for n in self.files])
        self.tsv.write_text('name\tmtime\n' + self.files[0] + '\t1\n')
        with self.assertRaises(b4.MeasurementError):
            b4.load_queue(self.root, True)

    def test_missing_tail_gap_and_missing_evidence_rejected(self):
        last = self.queue / self.files[1]
        last.unlink()
        with self.assertRaisesRegex(b4.MeasurementError, 'paths_total'):
            b4.load_queue(self.root, True)
        (self.queue / 'id:000003,src:000000').touch()
        with self.assertRaisesRegex(b4.MeasurementError, 'contiguous'):
            b4.load_queue(self.root, True)
        self.stats.unlink()
        with self.assertRaisesRegex(b4.MeasurementError, 'fuzzer_stats'):
            b4.load_queue(self.root, True)

    def test_identity_and_exit_checks_do_not_depend_on_seed_times(self):
        for field in [dict(run_id='other'), dict(run_id='jq-smart-01', exit_code=3),
                      dict(exit_code=0, end_ts=None),
                      dict(end_ts=(fixtures.START+timedelta(seconds=30)).isoformat())]:
            self.f.change_json(self.root/'run_meta.json', **field)
            with self.assertRaises(b4.MeasurementError):
                b4.load_queue(self.root, True)

    def test_stdin_and_file_profiles_preserve_isolation(self):
        args = b4.options(['run', 'build', '--final-only', '--binary', '/mock'])
        for target, vector in [('jq', ['.', '@@']), ('mujs', ['@@']), ('calc', [])]:
            self.assertEqual(b4.target_arguments(args, {'target': target}), vector)
        with self.assertRaises(b4.MeasurementError):
            b4.target_arguments(b4.options(['run', 'build', '--args', '@@']), {'target': 'calc'})
        # Only inspect the subprocess contract. No external process is started.
        seed = self.queue / self.files[0]
        with patch.object(b4.subprocess, 'Popen') as proc, patch.object(b4.os, 'killpg'):
            proc.return_value.wait.return_value = 0
            b4.run(['mock'], self.root, {}, self.f.root/'log', 1, stdin_path=seed)
            self.assertEqual(proc.call_args.kwargs['stdin'].name, str(seed))
            self.assertTrue(proc.call_args.kwargs['stdin'].closed)

    def test_mocked_calc_replays_only_private_copies_via_stdin(self):
        (self.f.results / 'jq').rename(self.f.results / 'calc')
        self.root = self.f.results / 'calc/smart/01'
        self.f.change_json(self.root/'run_meta.json', target='calc', run_id='calc-smart-01')
        self.f.write_log(self.root, [fixtures.call_record('calc-smart-01')])
        self.mock_checkpoint(stdin=True)
        # The mock lasts 100 seconds. The target is eligible, the duration is not.
        short = stats.load_run(self.root, demo=True, final_study=True)
        self.assertTrue(any('planned duration' in error for error in short['errors']))

    def test_mocked_final_measurement_and_consumers(self):
        self.mock_checkpoint(stdin=False)

    def mock_checkpoint(self, stdin):
        meta, seeds = b4.load_queue(self.root, True)
        dest = self.root.with_name('01-coverage')
        dest.mkdir()
        args = b4.options(['run', 'build', '--final-only', '--binary', '/mock'])
        args.bwrap, args.target_args = 'mock-wrap', b4.target_arguments(args, meta)
        binary = self.f.root / 'mock.binary'
        binary.write_bytes(b'placeholder')
        args.binary = str(binary)
        manifest = dict(status='failed', errors=[], seeds=[], run_id=meta['run_id'], start_ts=meta['start_ts'],
                        target_args=args.target_args, interval_sec='0', final_only=True, binary_sha256=b4.digest(binary))
        received = []

        def fake_run(command, work, env, log, timeout, *unused, stdin_path=None):
            self.assertEqual(command[0], 'isolated')
            if command[1] == args.binary:
                if stdin:
                    self.assertEqual(stdin_path, work / 'seed')
                    self.assertEqual(command[2:], [])
                else:
                    self.assertIsNone(stdin_path)
                    self.assertEqual(command[2:], ['.', str(work / 'seed')])
                received.append((work / 'seed').read_bytes())
            else:
                log.write_text('simulated version')
            return 0, False

        def fake_report(args, destination, log):
            fixtures.write_json(destination, {'gcovr/summary_format_version': '0.6',
                                'branch_covered': 0, 'branch_total': 200, 'branch_percent': 0})
            return 0, 200

        with patch.object(b4, 'Sandbox') as box, patch.object(b4, 'run', side_effect=fake_run):
            sandbox = box.return_value
            sandbox.clone = self.f.root / 'mock-notes'
            sandbox.clone.mkdir()
            (sandbox.clone / 'unit.gcno').write_bytes(b'mock')
            sandbox.env = {}
            sandbox.command.side_effect = lambda c: ['isolated', *c]
            sandbox.report.side_effect = fake_report
            sandbox.profiles.side_effect = [{}, {}, {'x': 1}, {'x': 1}, {'x': 2}]
            b4.measure(args, self.root, self.f.root/'build', dest, meta, seeds, manifest)
            sandbox.check.assert_called_once()
        self.assertEqual(received, [b'mock', b'mock'])
        self.assertTrue(all(s['elapsed_sec'] is None for s in manifest['seeds']))
        self.assertEqual(manifest['status'], 'complete')
        fixtures.write_json(dest/'measurement.json', manifest)
        self.assertEqual(read_run(self.root)['p1']['covered'], 0)
        report = self.f.analyze()
        run = report['runs'][0]
        self.assertEqual(run['values']['P1_branches'], 0)
        self.assertEqual(run['time_curve'], [])
        self.assertEqual(run['cost_curve'], [])
        group = report['cohorts'][0]['groups'][0]
        self.assertEqual(group['metrics']['P1_branches']['n'], 1)
        self.assertEqual(group['paired_curve_n'], 0)
        self.assertIn('No sampled', stats.svg_chart(report, 'cost'))

        self.f.change_json(dest/'measurement.json', gcno_sha256={})
        self.assertIsNone(read_run(self.root)['p1'])
        self.assertIsNone(self.f.load(self.root)['values']['P1_branches'])

    def test_conflicting_final_flag_excludes_bad_report(self):
        run = self.f.make_run('afl')
        self.f.change_json(run.with_name('01-coverage')/'measurement.json', final_only=True)
        self.assertIsNone(read_run(run)['p1'])
        self.assertIsNone(self.f.load(run)['values']['P1_branches'])
