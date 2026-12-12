"""Mock P1 tests plus optional real GCC/gcov/gcovr isolation tests. No fuzzing."""

import csv
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "coverage.py"
SPEC = importlib.util.spec_from_file_location("b4_coverage", SCRIPT)
coverage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(coverage)

FAKE_TARGET = r'''
import json, os, pathlib, signal, sys, time
build = pathlib.Path(os.environ['FAKE_BUILD'])
seed = pathlib.Path(sys.argv[-1]).read_text()
if seed == 'timeout':
    time.sleep(10)
if seed == 'no-data':
    sys.exit(0)
profile = build / 'target.gcda'
data = json.loads(profile.read_text()) if profile.exists() else {'seeds': []}
data['seeds'].append(seed)
profile.write_text(json.dumps(data))
if seed == 'gcov-error':
    pathlib.Path(os.environ['GCOV_ERROR_FILE']).write_text('cannot write instrumented library profile')
if seed == 'unknown':
    (build / 'unknown.gcda').write_text('bad')
if seed == 'escape':
    try:
        pathlib.Path(os.environ['PROTECTED']).write_text('corrupted')
    except OSError:
        pass
    else:
        raise RuntimeError('original was writable')
if seed == 'signal':
    os.kill(os.getpid(), signal.SIGKILL)
if seed == 'exit':
    sys.exit(7)
'''
FAKE_GCOVR = r'''
import json, os, pathlib, sys
if '--version' in sys.argv:
    print('fake gcovr for unit tests')
    sys.exit(0)
build = pathlib.Path(sys.argv[sys.argv.index('--root')+1])
out = pathlib.Path(sys.argv[sys.argv.index('--json-summary')+1])
profile = build / 'target.gcda'
seeds = json.loads(profile.read_text())['seeds'] if profile.exists() else []
covered, total = len(set(seeds)), 10
mode = os.environ.get('REPORT_MODE', '')
if mode == 'valid-zero':
    covered = 0
if mode == 'failure' and seeds:
    sys.exit(3)
if mode == 'timeout' and seeds:
    import time
    time.sleep(10)
if mode == 'decrease' and len(seeds) > 1:
    covered = 0
if mode == 'denominator' and len(seeds) > 1:
    total = 11
report = {'gcovr/summary_format_version': '0.6', 'branch_covered': covered,
          'branch_total': total, 'branch_percent': 100 * covered / total,
          'test_seed_order': seeds}
if mode == 'bad-json' and seeds:
    out.write_text('{')
    sys.exit(0)
if mode == 'bad-counts' and seeds:
    report['branch_covered'] = True
if mode == 'bad-percent' and seeds:
    report['branch_percent'] = 1000
if mode == 'missing-version' and seeds:
    del report['gcovr/summary_format_version']
if mode == 'zero-total':
    report.update(branch_total=0, branch_covered=0, branch_percent=0)
out.write_text(json.dumps(report))
'''


def has_isolation():
    if sys.platform != 'linux' or not shutil.which('bwrap'):
        return False
    check = subprocess.run(['bwrap', '--ro-bind', '/', '/', '--unshare-pid', '--unshare-net',
                            '--proc', '/proc', '--', '/bin/true'], capture_output=True, timeout=10)
    return check.returncode == 0


ISOLATION = has_isolation()
GCOVR = os.environ.get('B4_TEST_GCOVR') or shutil.which('gcovr')


class InputsTest(unittest.TestCase):
    def test_duplicate_json_counts_are_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'summary.json'
            path.write_text('{"branch_covered": 1, "branch_covered": 0}')
            with self.assertRaisesRegex(coverage.MeasurementError, 'duplicate JSON field'):
                coverage.read_json(path)

    def test_invalid_profile_binary_is_a_cli_error(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'profile.json'
            path.write_text('{"target": "jq", "binary": 42}')
            with self.assertRaises(SystemExit) as caught:
                coverage.options(['run', 'build', '--target-config', str(path)])
            self.assertEqual(caught.exception.code, 2)

    def test_epoch_preserves_nanoseconds_and_timezone(self):
        self.assertEqual(coverage.epoch('2026-12-02T12:00:00.123456789+09:00'),
                         Decimal('1796180400.123456789'))
        for bad in (None, '2026-12-02T12:00:00', 'NaN', '2026-13-02T12:00:00Z'):
            with self.subTest(bad=bad), self.assertRaises(coverage.MeasurementError):
                coverage.epoch(bad)

    def test_summary_rejects_invalid_counts(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'summary.json'
            for values in ((True, 2), (-1, 2), (3, 2), (0, 0), (1.0, 2)):
                path.write_text(json.dumps({'gcovr/summary_format_version': '0.6',
                    'branch_covered': values[0], 'branch_total': values[1], 'branch_percent': 50}))
                with self.subTest(values=values), self.assertRaises(coverage.MeasurementError):
                    coverage.summary_counts(path)


class FixtureBase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='b4-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.build = self.root / 'build'
        self.build.mkdir()
        (self.build / 'target.gcno').write_text('fake notes')
        (self.build / 'target.gcda').write_text('{"seeds": ["old contamination"]}')
        self.out = self.root / 'run'
        self.queue = self.out / 'master/queue'
        self.queue.mkdir(parents=True)
        self.destination = self.root / 'analysis'
        self.meta = {'target': 'jq', 'fuzzer': 'smart', 'run_id': 'jq-smart-01',
                     'start_ts': '2026-12-02T12:00:00+09:00', 'end_ts': '2026-12-02T12:01:00+09:00'}
        self.write_meta()
        self.target = self.make_program('target', FAKE_TARGET)
        self.gcovr = self.make_program('gcovr', FAKE_GCOVR)
        self.gcov = self.make_program('gcov', 'print("fake gcov")')
        self.protected = self.root / 'original.gcda'
        self.protected.write_text('untouched')
        self.env = dict(os.environ, FAKE_BUILD=str(self.build), PROTECTED=str(self.protected))
        self.set_seeds([('b', 'B', '1796180402.123456789'), ('a', 'A', '1796180401'),
                        ('c', 'C', '1796180402.123456789')])

    def make_program(self, name, body):
        path = self.root / name
        path.write_text(f'#!{sys.executable}\n' + body)
        path.chmod(0o755)
        return path

    def write_meta(self):
        (self.out / 'run_meta.json').write_text(json.dumps(self.meta))

    def set_seeds(self, rows):
        for path in self.queue.iterdir():
            if path.is_file():
                path.unlink()
        for name, text, _ in rows:
            (self.queue / name).write_text(text)
        (self.out / 'queue_times.tsv').write_text('name\tmtime\n' + ''.join(f'{n}\t{t}\n' for n, _, t in rows))

    def call(self, *extra, use_defaults=False, **env):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.out), str(self.build),
            '--binary', str(self.target), '--gcovr', str(self.gcovr), '--gcov', str(self.gcov),
            *([] if use_defaults else ['--args', '@@']), '--output-dir', str(self.destination), *extra],
            capture_output=True, text=True, env=dict(self.env, **env), timeout=30)

    def manifest(self):
        return json.loads((self.destination / 'measurement.json').read_text())

    def assert_incomplete(self, result):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.destination / 'coverage.csv').exists())
        self.assertFalse((self.destination / 'gcovr-summary.json').exists())


class InputErrorsTest(FixtureBase):
    def test_timestamp_sorting_does_not_use_live_file_mtimes(self):
        _, seeds = coverage.load_queue(self.out)
        self.assertEqual([(str(s[0]), s[1]) for s in seeds], [('1', 'a'), ('2.123456789', 'b'), ('2.123456789', 'c')])

    def test_bad_tsv_cases(self):
        cases = ['bad\theader\n', 'name\tmtime\na\tNaN\n', 'name\tmtime\na\tInfinity\n',
                 'name\tmtime\na\t1796180401\na\t1796180401\n',
                 'name\tmtime\nmissing\t1796180401\n', 'name\tmtime\na\t1796180399\n',
                 'name\tmtime\na\t1796180500\n', 'name\tmtime\n../a\t1796180401\n',
                 'name\tmtime\na\t1796180401\textra\n']
        for text in cases:
            (self.out / 'queue_times.tsv').write_text(text)
            with self.subTest(text=text), self.assertRaises(coverage.MeasurementError):
                coverage.load_queue(self.out)

    def test_absent_tsv_and_queue_file(self):
        (self.out / 'queue_times.tsv').unlink()
        self.assert_incomplete(self.call())
        self.set_seeds([('a', 'A', '1796180401')])
        (self.queue / 'a').unlink()
        self.assert_incomplete(self.call())

    def test_metadata_errors(self):
        for data in ('{', '{}', '{"start_ts": "invalid"}', '{"start_ts": "2026-12-02T12:00:00"}'):
            (self.out / 'run_meta.json').write_text(data)
            self.assert_incomplete(self.call())
        (self.out / 'run_meta.json').unlink()
        self.assert_incomplete(self.call())

    def test_missing_executables_and_notes(self):
        for extra in (('--binary', '/missing/binary'), ('--gcovr', '/missing/gcovr'), ('--gcov', '/missing/gcov')):
            with self.subTest(extra=extra):
                self.assert_incomplete(self.call(*extra))
        self.target.chmod(0o644)
        self.assert_incomplete(self.call())
        self.target.chmod(0o755)
        (self.build / 'target.gcno').unlink()
        self.assert_incomplete(self.call())

    def test_output_protection(self):
        self.destination.mkdir()
        sentinel = self.destination / 'coverage.csv'
        sentinel.write_text('keep')
        self.assertNotEqual(self.call().returncode, 0)
        self.assertEqual(sentinel.read_text(), 'keep')
        self.assertFalse((self.destination / 'measurement.json').exists())
        self.assertNotEqual(self.call('--output-dir', str(self.out / 'inside')).returncode, 0)

    def test_invalid_utf8_and_unlisted_inputs(self):
        (self.out / 'queue_times.tsv').write_bytes(b'name\tmtime\n\xff')
        self.assert_incomplete(self.call())
        self.set_seeds([('a', 'A', '1796180401')])
        (self.queue / 'unlisted').write_text('B')
        self.assert_incomplete(self.call())

    def test_missing_isolation_tool_has_no_unconfined_fallback(self):
        before = (self.build / 'target.gcda').read_bytes()
        self.assert_incomplete(self.call(PATH='/nonexistent'))
        self.assertEqual((self.build / 'target.gcda').read_bytes(), before)

    def test_failed_isolation_has_no_unconfined_fallback(self):
        tools = self.root / 'tools'
        tools.mkdir()
        fake = tools / 'bwrap'
        fake.write_text(f'#!{sys.executable}\nimport sys\nsys.exit(1)\n')
        fake.chmod(0o755)
        before = (self.build / 'target.gcda').read_bytes()
        result = self.call(PATH=str(tools))
        self.assert_incomplete(result)
        self.assertIn('cannot establish read-only build isolation', result.stderr)
        self.assertEqual((self.build / 'target.gcda').read_bytes(), before)


@unittest.skipUnless(ISOLATION, 'Linux bubblewrap isolation is unavailable')
class ReplayTest(FixtureBase):
    def test_valid_zero_is_not_measurement_failure(self):
        result = self.call(REPORT_MODE='valid-zero')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.destination / 'gcovr-summary.json').read_text())
        self.assertEqual((report['branch_covered'], report['branch_total']), (0, 10))
        self.assertEqual(self.manifest()['status'], 'complete')

    def test_duplicate_seed_contents_do_not_duplicate_coverage(self):
        self.set_seeds([('a', 'A', '1796180401'), ('b', 'A', '1796180402')])
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.destination / 'gcovr-summary.json').read_text())
        self.assertEqual(report['branch_covered'], 1)
        self.assertEqual(len(self.manifest()['seeds']), 2)
        self.assertEqual(self.manifest()['seeds'][0]['sha256'], self.manifest()['seeds'][1]['sha256'])

    def test_cumulative_csv_final_json_and_originals(self):
        before = {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in [self.build / 'target.gcda', self.build / 'target.gcno', self.queue / 'a', self.out / 'queue_times.tsv']}
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.destination / 'coverage.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row['elapsed_sec'] for row in rows], ['1', '2.123456789'])
        self.assertEqual([row['branch_covered'] for row in rows], ['1', '3'])
        self.assertEqual([row['seeds_processed'] for row in rows], ['1', '3'])
        self.assertEqual([row['branch_total'] for row in rows], ['10', '10'])
        self.assertEqual(rows[-1]['branch_percent'], '30.000000000')
        final = json.loads((self.destination / 'gcovr-summary.json').read_text())
        self.assertEqual(final['test_seed_order'], ['A', 'B', 'C'])
        self.assertEqual(final['gcovr/summary_format_version'], '0.6')
        self.assertEqual(self.manifest()['status'], 'complete')
        for name, expected in before.items():
            path = Path(name)
            self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), expected)

    def test_mock_target_defaults_are_distinct(self):
        for name, expected in [('mujs', ['@@']), ('jq', ['.', '@@'])]:
            self.meta['target'] = name
            self.write_meta()
            self.destination = self.root / name
            result = self.call('--final-only', use_defaults=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.manifest()['target_args'], expected)

    def test_final_only_still_replays_every_seed(self):
        result = self.call('--final-only', '--source-revision', 'test-revision')
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.destination / 'coverage.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['seeds_processed'], '3')
        self.assertEqual(rows[0]['is_final'], 'true')
        self.assertEqual(self.manifest()['source_revision'], 'test-revision')

    def test_interval_always_includes_last_seed(self):
        self.set_seeds([(str(i), str(i), str(1796180400 + i)) for i in range(1, 5)])
        result = self.call('--interval-sec', '600')
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.destination / 'coverage.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row['seeds_processed'] for row in rows], ['1', '4'])
        self.assertEqual(rows[-1]['is_final'], 'true')

    def test_groups_are_independent_and_use_the_same_algorithm(self):
        counts = []
        for fuzzer in ('afl', 'hyllfuzz', 'smart'):
            self.meta['fuzzer'] = fuzzer
            self.write_meta()
            self.destination = self.root / f'analysis-{fuzzer}'
            result = self.call()
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((self.destination / 'gcovr-summary.json').read_text())
            counts.append(report['branch_covered'])
        self.assertEqual(counts, [3, 3, 3])

    def test_nonzero_with_flushed_data_is_reported_and_measured(self):
        self.set_seeds([('a', 'exit', '1796180401')])
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        record = self.manifest()['seeds'][0]
        self.assertEqual(record['returncode'], 7)
        self.assertTrue(record['accepted'])
        self.assertTrue(record['warnings'])

    def test_unknown_contributions_never_publish_a_final(self):
        for seed in ('no-data', 'timeout', 'signal', 'gcov-error', 'unknown'):
            with self.subTest(seed=seed):
                self.destination = self.root / f'analysis-{seed}'
                self.set_seeds([('a', seed, '1796180401'), ('b', 'B', '1796180402')])
                self.assert_incomplete(self.call('--timeout-sec', '.2'))
                if seed != 'unknown':
                    self.assertFalse(self.manifest()['seeds'][0]['accepted'])

    def test_bad_gcovr_results_never_publish_a_final(self):
        for mode in ('failure', 'timeout', 'bad-json', 'bad-counts', 'bad-percent', 'missing-version', 'decrease', 'denominator', 'zero-total'):
            with self.subTest(mode=mode):
                self.destination = self.root / f'analysis-{mode}'
                self.assert_incomplete(self.call('--gcovr-timeout-sec', '.3', REPORT_MODE=mode))
                self.assertTrue(self.manifest()['errors'])

    def test_original_files_are_read_only_even_when_target_ignores_gcov_environment(self):
        self.set_seeds([('a', 'escape', '1796180401')])
        result = self.call(GCOV_PREFIX=str(self.root), GCOV_PREFIX_STRIP='100')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.protected.read_text(), 'untouched')

    def test_external_build_symlink_is_rejected(self):
        (self.build / 'external.gcno').symlink_to(self.protected)
        self.assert_incomplete(self.call())


@unittest.skipUnless(ISOLATION and GCOVR and shutil.which('gcc') and shutil.which('gcov'),
                     'real integration requires gcc, gcov, gcovr and usable bubblewrap')
class NativeTest(FixtureBase):
    def test_real_gcc_gcovr_isolation_and_cumulative_counts(self):
        # Replace fake notes/profiles in this disposable test directory only.
        (self.build / 'target.gcno').unlink()
        (self.build / 'target.gcda').unlink()
        source = self.build / 'target.c'
        source.write_text('#include <stdio.h>\nint main(int argc,char **argv){FILE*f=fopen(argv[1],"r");int c=fgetc(f);fclose(f);if(c==65)puts("A");else puts("other");return 0;}\n')
        subprocess.run(['gcc', '--coverage', '-O0', '-o', 'target', 'target.c'], cwd=self.build, check=True, capture_output=True)
        self.target = self.build / 'target'
        self.gcovr = Path(GCOVR)
        self.gcov = Path(shutil.which('gcov'))
        self.set_seeds([('b', 'B', '1796180402.123456789'), ('a', 'A', '1796180401')])
        # Deliberately contaminate the original build before measuring A alone.
        subprocess.run([str(self.target), str(self.queue / 'b')], check=True, capture_output=True)
        before = (self.build / 'target.gcda').read_bytes()
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.destination / 'coverage.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([(r['branch_covered'], r['branch_total']) for r in rows], [('1', '2'), ('2', '2')])
        self.assertEqual((self.build / 'target.gcda').read_bytes(), before)
        self.destination = self.root / 'second-measurement'
        self.set_seeds([('a', 'A', '1796180401')])
        result = self.call()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads((self.destination / 'gcovr-summary.json').read_text())
        self.assertEqual((report['branch_covered'], report['branch_total']), (1, 2))
        self.assertEqual((self.build / 'target.gcda').read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
