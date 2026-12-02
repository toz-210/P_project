"""Fixture regression and malformed-input tests without touching official data."""
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from eval.log_reader import read_log, record_errors
from eval.metrics import summarize
from eval.run_data import read_run

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/results/jq/smart/01'


class FixtureTests(unittest.TestCase):
    def test_official_expectations(self):
        run = read_run(FIXTURE)
        m = run['metrics']
        self.assertEqual(run['warnings'], [])
        self.assertEqual(run['duration_sec'], 7200)
        self.assertEqual(run['state'], 'completed')
        self.assertEqual((m['records'], m['calls']), (12, 10))
        self.assertEqual(m['results'], {'solved': 2, 'unsolved': 4, 'error': 4})
        self.assertEqual((m['skip'], m['defer']), (1, 1))
        self.assertEqual(m['tokens'], {'input': 23270, 'uncached': 1210,
                         'cache_write': 4100, 'cache_read': 17960, 'output': 1296, 'total': 24566})
        self.assertEqual(m['cost_usd'], 0.027426)
        self.assertEqual(m['solved_roadblocks'], 2)
        self.assertEqual(m['tokens_per_solved'], 12283)
        self.assertEqual(m['wait_sec'], 60)
        self.assertEqual(len(run['queue']), 10)
        self.assertEqual([run['plot'][i]['bitmap_percent'] for i in (0,-1)], [1.02,1.45])
        self.assertIsNone(run['p1'])

    def test_error_calls_and_context_levels(self):
        m = read_run(FIXTURE)['metrics']
        self.assertEqual(m['roadblocks']['src/jv_parse.c:530']['calls'], 7)
        self.assertEqual(m['context_levels'], {'0': 3, '1': 3, '2': 4})
        self.assertEqual(len(m['latency']), 10)
        self.assertEqual(max(x['seconds'] for x in m['latency']), 300)

    def test_ts_sort_and_no_double_count_on_refresh(self):
        run = read_run(FIXTURE)
        curve = run['metrics']['cumulative']
        self.assertEqual(curve[0]['elapsed_sec'], 1800.4)
        self.assertEqual(curve[-1]['calls'], 10)
        self.assertEqual(curve[-1]['tokens'], 24566)
        self.assertEqual([x['elapsed_sec'] for x in curve], sorted(x['elapsed_sec'] for x in curve))
        self.assertEqual(run, read_run(FIXTURE))


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'run'
        shutil.copytree(FIXTURE, self.root)
        self.log = self.root / 'agent/llm_calls.jsonl'
        self.rows = [json.loads(line) for line in self.log.read_text().splitlines()]

    def write_rows(self, rows):
        self.log.write_text('\n'.join(json.dumps(row) for row in rows)+'\n')

    def test_truncated_tail_keeps_valid_records_and_reports_line(self):
        with self.log.open('a') as f:
            f.write('{"ts":')
        result = read_log(self.log)
        self.assertEqual(len(result.records), 12)
        self.assertEqual(result.state, 'partial')
        self.assertIn(':13:', result.warnings[0])
        self.assertIsNone(summarize(result)['cost_usd'])
        with self.log.open('a') as f:
            f.write(' null}\n')
        self.assertEqual(len(read_log(self.log).records), 12)

    def test_corrupt_middle_line_continues(self):
        lines = self.log.read_text().splitlines()
        lines.insert(3, 'broken')
        self.log.write_text('\n'.join(lines))
        result = read_log(self.log)
        self.assertEqual(len(result.records), 12)
        self.assertIn(':4:', result.warnings[0])

    def test_bad_utf8_is_line_local(self):
        with self.log.open('ab') as f:
            f.write(b'\xff\n')
        result = read_log(self.log)
        self.assertEqual(len(result.records), 12)
        self.assertIn(':13:', result.warnings[0])

    def test_empty_log_is_not_zero(self):
        self.log.write_text('')
        run = read_run(self.root)
        self.assertIsNone(run['metrics'])
        self.assertEqual(run['log_state'], 'empty')

    def test_missing_afl_log_is_expected_and_not_zero(self):
        self.log.unlink()
        meta_path = self.root / 'run_meta.json'
        meta = json.loads(meta_path.read_text())
        meta['fuzzer'] = 'afl'
        meta['model'] = None
        meta_path.write_text(json.dumps(meta))
        run = read_run(self.root)
        self.assertIsNone(run['metrics'])
        self.assertEqual(run['warnings'], [])

    def test_missing_run_keeps_response_available(self):
        run = read_run(self.root / 'missing')
        self.assertIsNone(run['duration_sec'])
        self.assertIsNone(run['metrics'])
        self.assertIsNone(run['bitmap_percent'])
        self.assertTrue(run['warnings'])

    def test_unknown_and_mixed_models_disable_cost(self):
        for models in [('other-model',)*10, ('claude-sonnet-5-5',)*9+('other-model',)]:
            rows = copy.deepcopy(self.rows)
            values = iter(models)
            for row in rows:
                if row['decision'] == 'call':
                    row['model'] = next(values)
            self.write_rows(rows)
            self.assertIsNone(read_run(self.root)['metrics']['cost_usd'])

    def test_mismatched_run_id_disables_cost(self):
        self.rows[2]['run_id'] = 'other-run'
        self.write_rows(self.rows)
        self.assertIsNone(read_run(self.root)['metrics']['cost_usd'])

    def test_no_solved_roadblocks_has_no_ratio(self):
        for row in self.rows:
            if row['result'] == 'solved':
                row['result'] = 'unsolved'
        self.write_rows(self.rows)
        self.assertIsNone(read_run(self.root)['metrics']['tokens_per_solved'])

    def test_solved_roadblocks_are_distinct(self):
        self.rows.append(copy.deepcopy(next(r for r in self.rows if r['result'] == 'solved')))
        self.write_rows(self.rows)
        self.assertEqual(read_run(self.root)['metrics']['solved_roadblocks'], 2)

    def test_zero_token_errors_still_count(self):
        rows = [r for r in self.rows if r['result'] == 'error' and r['input_tokens'] == 0]
        self.write_rows(rows)
        m = read_run(self.root)['metrics']
        self.assertEqual(m['calls'], 2)
        self.assertEqual(m['tokens']['total'], 0)
        self.assertEqual(m['cost_usd'], 0)

    def test_meta_wrong_types_and_nonfinite_numbers(self):
        for meta in ({'run_id': [], 'model': {}}, {'duration_sec': float('nan')}, []):
            (self.root/'run_meta.json').write_text(json.dumps(meta))
            run = read_run(self.root)
            json.dumps(run, allow_nan=False)
            self.assertTrue(run['warnings'])

    def test_snapshot_time_uses_last_stats_not_wall_clock(self):
        (self.root/'run_meta.json').write_text('{}')
        self.assertEqual(read_run(self.root)['duration_sec'], 7200)
        self.assertEqual(read_run(self.root)['state'], 'snapshot')

    def test_corrupt_plot_and_queue_rows_are_skipped(self):
        for file, bad in [('master/plot_data', 'bad,row\n'), ('queue_times.tsv', 'bad\tNaN\n')]:
            with (self.root/file).open('a') as f:
                f.write(bad)
        run = read_run(self.root)
        self.assertEqual(len(run['plot']), 10)
        self.assertEqual(len(run['queue']), 10)
        self.assertEqual(len(run['warnings']), 2)

    def test_gcovr_requires_explicit_valid_summary(self):
        report = self.root / 'summary.json'
        report.write_text(json.dumps({'gcovr/summary_format_version':'0.6','branch_covered':45,'branch_total':100}))
        self.assertIsNone(read_run(self.root)['p1'])
        self.assertEqual(read_run(self.root, report)['p1']['percent'], 45)
        report.write_text('{"branch_covered": -1, "branch_total": 0}')
        self.assertIsNone(read_run(self.root, report)['p1'])

    def test_dictionary_records_do_not_count_as_llm_calls(self):
        dictionary = dict(self.rows[0], decision='dict', reason='stalled',
                          result='solved', roadblock='src/dict.c:10')
        self.rows.append(dictionary)
        self.write_rows(self.rows)
        run = read_run(self.root)
        self.assertEqual(run['warnings'], [])
        m = run['metrics']
        self.assertEqual(m['records'], 13)
        self.assertEqual(m['calls'], 10)
        self.assertEqual(m['tokens']['total'], 24566)
        self.assertEqual(m['cost_usd'], 0.027426)
        self.assertEqual(m['solved_roadblocks'], 3)
        self.assertEqual(m['dictionary'], {'attempts': 1, 'solved': 1})
        self.assertTrue(record_errors(dict(dictionary, model='sonnet')))
        self.assertTrue(record_errors(dict(dictionary, input_tokens=10)))
        self.assertTrue(record_errors(dict(dictionary, result=None)))

    def test_record_validation(self):
        original = next(r for r in self.rows if r['decision'] == 'call')
        cases = [('input_tokens', True), ('input_tokens', -1), ('cache_read_tokens', 999999),
                 ('latency_sec', float('inf')), ('elapsed_sec', float('nan')),
                 ('decision', 'unknown'), ('context_level', 9), ('ts', 'not-a-date'),
                 ('ts', '2026-12-02T12:00:00'), ('result', None), ('roadblock', 'no-line')]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                row = dict(original, **{key:value})
                self.assertTrue(record_errors(row))
        row = dict(original)
        del row['cache_read_tokens']
        self.assertTrue(record_errors(row))
        self.assertTrue(record_errors([]))
        row = dict(self.rows[0], input_tokens=1)
        self.assertTrue(record_errors(row))


if __name__ == '__main__':
    unittest.main()
