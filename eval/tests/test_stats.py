"""B6 known statistical answers and explicitly synthetic artifact integration."""
import csv
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from eval import stats
from eval.cost import analyze as b2_analyze
from eval.metrics import MODEL

REPO = Path(__file__).resolve().parents[2]
START = datetime(2026, 12, 3, tzinfo=timezone.utc)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def call_record(run_id, output_tokens=100000, elapsed=20, **updates):
    record = dict(ts=(START + timedelta(seconds=elapsed)).isoformat(), elapsed_sec=elapsed,
        run_id=run_id, roadblock='src/parser.c:1', decision='call', reason='stalled', model=MODEL,
        input_tokens=0, output_tokens=output_tokens, prompt_lines=10, latency_sec=1, wait_sec=0,
        result='solved', new_edges=0, cache_write_tokens=0, cache_read_tokens=0, context_level=0)
    record.update(updates)
    return record


class StatisticsTest(unittest.TestCase):
    def test_descriptive_known_answer(self):
        self.assertEqual(stats.describe([1, 2, 3, 4]), dict(n=4, mean=2.5, median=2.5,
                         sample_variance=5/3, min=1, max=4))

    def test_empty_singleton_and_insufficient_pairs(self):
        self.assertIsNone(stats.describe([])['mean'])
        self.assertIsNone(stats.describe([3])['sample_variance'])
        for a, b in (([], []), ([1], [2, 3]), ([1, 2], [])):
            pair = stats.mann_whitney(a, b)
            self.assertIsNone(pair['p_two_sided'])
            self.assertIsNone(pair['a12'])

    def test_exact_separated_two_and_three(self):
        for a, b, expected in (([1, 2], [3, 4], 1/3), ([1, 2, 3], [4, 5, 6], .1),
                               ([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], 2/252)):
            pair = stats.mann_whitney(a, b, higher_is_better=False)
            self.assertEqual(pair['u_first'], 0)
            self.assertEqual(pair['a12'], 0)
            self.assertEqual(pair['favors'], 'first')
            self.assertAlmostEqual(pair['p_two_sided'], expected)

    def test_ties_exact_conditional_permutations(self):
        pair = stats.mann_whitney([1, 2], [2, 3])
        self.assertEqual(pair['u_first'], .5)
        self.assertEqual(pair['a12'], .125)
        self.assertEqual(pair['p_two_sided'], 2/3)
        all_ties = stats.mann_whitney([4, 4], [4, 4])
        self.assertEqual((all_ties['u_first'], all_ties['p_two_sided'], all_ties['a12']), (2, 1, .5))

    def test_direction_and_symmetry(self):
        a, b = [1, 2, 2, 4], [2, 3, 5]
        forward, reverse = stats.mann_whitney(a, b), stats.mann_whitney(b, a)
        self.assertEqual(forward['p_two_sided'], reverse['p_two_sided'])
        self.assertAlmostEqual(forward['a12'] + reverse['a12'], 1)
        direct = sum(x > y for x in a for y in b) + .5 * sum(x == y for x in a for y in b)
        self.assertEqual(forward['u_first'], direct)

    def test_normal_fallback_tie_variance_and_continuity(self):
        pair = stats.mann_whitney([1, 2], [2, 3], exact_limit=0)
        # n=m=2, tie groups 1/2/1: Var(U)=1.5, |U-2|-.5 = 1.
        expected = math.erfc((1 / math.sqrt(1.5)) / math.sqrt(2))
        self.assertAlmostEqual(pair['p_two_sided'], expected)
        self.assertIn('normal', pair['method'])
        self.assertEqual(stats.mann_whitney([2, 2], [2, 2], exact_limit=0)['p_two_sided'], 1)

    def test_threshold_boundaries_and_failures(self):
        for metric, smart, expected in [('C1_usd', [.7, .7], 'met'), ('C1_usd', [.701, .701], 'not_met'),
                                         ('P1_branches', [.95, .95], 'met'), ('P1_branches', [.94, .94], 'not_met')]:
            self.assertEqual(stats.assess(smart, [1, 1], metric)['status'], expected)
        self.assertEqual(stats.assess([0, 0], [0, 0], 'C1_usd')['status'], 'undetermined')
        self.assertEqual(stats.assess([.5], [1], 'C1_usd')['status'], 'undetermined')
        self.assertEqual(stats.assess([.5, .5], [1, 1], 'C1_usd', False)['status'], 'undetermined')

    def test_common_interval_previous_value_mean(self):
        curves = [[[1, 10], [3, 30], [5, 50]], [[2, 20], [4, 40], [6, 60]]]
        self.assertEqual(stats.mean_curve(curves), [[2, 15], [3, 25], [4, 35], [5, 45]])
        self.assertEqual(stats.mean_curve([[[1, 2]], [[3, 4]]]), [])


class ArtifactsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='b6-synthetic-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.results = self.root / 'results'
        self.output = self.root / 'analysis'

    def make_run(self, fuzzer='smart', rep=1, cost=1, covered=100, methods=None, coverage=True):
        path = self.results / 'jq' / fuzzer / f'{rep:02d}'
        path.mkdir(parents=True)
        meta = dict(run_id=f'jq-{fuzzer}-{rep:02d}', target='jq', fuzzer=fuzzer, rep=rep,
                    commit='same-experiment-commit', seed_dir='common-seeds (test source)',
                    machine='test machine', base_fuzzer='AFL 2.57b', duration_sec=100, cores=1,
                    model=None if fuzzer == 'afl' else MODEL, start_ts=START.isoformat(),
                    end_ts=(START + timedelta(seconds=100)).isoformat(), synthetic=True,
                    methods=methods or {m: fuzzer == 'smart' for m in stats.METHODS[:4]})
        write_json(path / 'run_meta.json', meta)
        if fuzzer != 'afl':
            self.write_log(path, [call_record(meta['run_id'], round(cost * 100000))])
        write_json(path.parent / '.runner' / f'{path.name}.json', dict(status='succeeded', exit_code=0,
                   launcher_exit_code=0, rep=rep, ended_at=meta['end_ts']))
        if coverage:
            folder = path.with_name(path.name + '-coverage')
            write_json(folder / 'measurement.json', dict(status='complete', run_id=meta['run_id'],
                start_ts=meta['start_ts'], errors=[], binary_sha256='synthetic-test-binary',
                gcno_sha256={'target.gcno': 'synthetic-test-notes'}, tool_versions={'gcov': 'test', 'gcovr': 'test'},
                target_args=['.', '@@'], interval_sec='0', seeds=[{'accepted': True}, {'accepted': True}]))
            write_json(folder / 'gcovr-summary.json', {'gcovr/summary_format_version': '0.6',
                'branch_covered': covered, 'branch_total': 200, 'branch_percent': covered/2})
            with (folder / 'coverage.csv').open('w', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['elapsed_sec', 'branch_covered', 'branch_total', 'branch_percent',
                                 'seeds_processed', 'seeds_with_data', 'reliable', 'is_final'])
                writer.writerow([10, covered//2, 200, covered//2/2, 1, 1, 'true', 'false'])
                writer.writerow([80, covered, 200, covered/2, 2, 2, 'true', 'true'])
        return path

    def write_log(self, path, records):
        folder = path / 'agent'
        folder.mkdir(exist_ok=True)
        (folder / 'llm_calls.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in records))

    def change_json(self, path, **updates):
        value = json.loads(path.read_text())
        value.update(updates)
        write_json(path, value)

    def load(self, path, **kwargs):
        return stats.load_run(path, demo=True, **kwargs)

    def analyze(self):
        return stats.analyze(stats.discover([self.results]), demo=True)

    def cli(self, *extra, demo=True):
        return subprocess.run([sys.executable, str(REPO / 'eval/stats.py'), str(self.results),
                               '--output-dir', str(self.output), *(['--demo'] if demo else []), *extra],
                              cwd=self.root, capture_output=True, text=True, timeout=20)

    def test_official_fixture_cost_matches_b2_without_edits(self):
        path = REPO / 'eval/fixtures/results/jq/smart/01'
        log = path / 'agent/llm_calls.jsonl'
        before = log.read_bytes()
        run = self.load(path)
        self.assertEqual(run['values']['C1_usd'], b2_analyze(log)['metrics']['cost_usd'])
        self.assertEqual(run['values']['C1_usd'], .027426)
        self.assertEqual(run['values']['C3_calls'], 10)
        self.assertEqual(run['values']['total_tokens'], 24566)
        self.assertIsNone(run['values']['P1_branches'])
        self.assertEqual(log.read_bytes(), before)

    def test_primary_goals_mean_variance_and_sample_counts(self):
        for rep in (1, 2):
            self.make_run('afl', rep, covered=80)
            self.make_run('hyllfuzz', rep, cost=1, covered=100)
            self.make_run('smart', rep, cost=.7, covered=95)
        report = self.analyze()
        pair = next(c for c in report['comparisons'] if c['second'].startswith('hyllfuzz'))
        self.assertEqual([g['status'] for g in pair['goals'].values()], ['met', 'met'])
        self.assertAlmostEqual(pair['relative_means']['C1_usd']['reduction_percent'], 30)
        self.assertAlmostEqual(pair['relative_means']['total_tokens']['reduction_percent'], 30)
        self.assertEqual(pair['relative_means']['P1_branches']['retention_percent'], 95)
        self.assertEqual(pair['metrics']['C1_usd']['p_two_sided'], 1/3)
        self.assertEqual(pair['metrics']['C1_usd']['favors'], 'first')
        self.assertEqual(pair['metrics']['P1_branches']['favors'], 'second')
        self.assertTrue(any('not evidence of equivalence' in w for w in report['warnings']))

    def test_m5_missing_false_and_true_configurations(self):
        first = self.make_run(rep=1)
        second = self.make_run(rep=2, methods=dict(m1=True, m2=True, m3=True, m4=True, m5=False))
        third = self.make_run(rep=3, methods=dict(m1=True, m2=True, m3=True, m4=True, m5=True))
        self.assertEqual(self.load(first)['group'], self.load(second)['group'])
        self.assertNotEqual(self.load(first)['group'], self.load(third)['group'])
        groups = self.analyze()['cohorts'][0]['groups']
        self.assertEqual(sorted(g['metrics']['C1_usd']['n'] for g in groups), [1, 2])

    def test_missing_cost_is_not_afl_zero(self):
        afl, llm = self.make_run('afl'), self.make_run('smart')
        (llm / 'agent/llm_calls.jsonl').unlink()
        self.assertEqual(self.load(afl)['values']['C1_usd'], 0)
        run = self.load(llm)
        self.assertIsNone(run['values']['C1_usd'])
        self.assertEqual(run['values']['P1_branches'], 100)
        self.assertIsNone(run['cost_events'])

    def test_afl_with_llm_data_is_not_a_zero_cost_baseline(self):
        path = self.make_run('afl')
        self.write_log(path, [call_record('jq-afl-01')])
        self.assertTrue(self.load(path)['errors'])
        self.assertIsNone(self.load(path)['values']['C1_usd'])

    def test_b5_failed_or_running_excludes_both_metrics(self):
        for rep, status in enumerate(('failed', 'running', 'interrupted'), 1):
            path = self.make_run(rep=rep)
            self.change_json(path.parent / '.runner' / f'{path.name}.json', status=status)
            run = self.load(path)
            self.assertIsNone(run['values']['C1_usd'])
            self.assertIsNone(run['values']['P1_branches'])

    def test_malformed_sidecars_excluded_without_losing_other_runs(self):
        for rep, update in enumerate([{'launcher_exit_code': False}, {'reproducibility': None},
                                      {'reproducibility': {'explicit_parameters': []}}], 1):
            path = self.make_run(rep=rep)
            self.change_json(path.parent / '.runner' / f'{path.name}.json', **update)
            run = self.load(path)
            self.assertTrue(run['errors'])
            self.assertIsNone(run['values']['C1_usd'])
        valid = self.make_run(rep=4)
        self.assertEqual(self.load(valid)['values']['C1_usd'], 1)
        self.assertEqual(len(self.analyze()['runs']), 4)

    def test_missing_sidecar_is_reported_but_completed_meta_is_usable(self):
        path = self.make_run()
        (path.parent / '.runner/01.json').unlink()
        self.assertIsNotNone(self.load(path)['values']['C1_usd'])
        self.assertTrue(any('sidecar absent' in w for w in self.load(path)['warnings']))

    def test_missing_corrupt_incomplete_metadata(self):
        path = self.make_run()
        self.change_json(path / 'run_meta.json', end_ts=None)
        self.assertTrue(self.load(path)['errors'])
        (path / 'run_meta.json').write_text('{')
        self.assertTrue(self.load(path)['errors'])
        (path / 'run_meta.json').unlink()
        self.assertTrue(self.load(path)['errors'])

    def test_mixed_and_unsupported_models(self):
        path = self.make_run()
        self.write_log(path, [call_record('jq-smart-01'), call_record('jq-smart-01', model='other')])
        self.assertIsNone(self.load(path)['values']['P1_branches'])
        self.change_json(path / 'run_meta.json', model='sonnet')
        self.write_log(path, [call_record('jq-smart-01', model='sonnet')])
        run = self.load(path)
        self.assertIsNone(run['values']['C1_usd'])
        self.assertEqual(run['values']['P1_branches'], 100)

    def test_partial_log_never_has_a_cost_curve(self):
        path = self.make_run()
        with (path / 'agent/llm_calls.jsonl').open('a') as stream:
            stream.write('{broken\n')
        run = self.load(path)
        self.assertIsNone(run['values']['C1_usd'])
        self.assertEqual(stats.cost_curve(run), [])
        self.assertEqual(run['values']['P1_branches'], 100)

    def test_failure_retry_cache_tokens_reuse_shared_calculator(self):
        path = self.make_run()
        rows = [call_record('jq-smart-01', 100, elapsed=60, result='error', input_tokens=1000,
                            cache_write_tokens=200, cache_read_tokens=500), call_record('jq-smart-01', 200, elapsed=20)]
        self.write_log(path, rows)
        with patch.object(stats, 'summarize', wraps=stats.summarize) as shared:
            run = self.load(path)
        self.assertGreaterEqual(shared.call_count, 3)
        self.assertEqual(run['values']['C1_usd'], b2_analyze(path / 'agent/llm_calls.jsonl')['metrics']['cost_usd'])
        self.assertEqual(run['values']['C3_calls'], 2)
        self.assertEqual(run['values']['C2_uncached'], 300)
        self.assertEqual([p[0] for p in run['cost_events']], [0, 20, 60])
        self.assertAlmostEqual(run['cost_events'][-1][1], run['values']['C1_usd'])

    def test_cost_time_join_and_final_checkpoint(self):
        path = self.make_run()
        self.write_log(path, [call_record('jq-smart-01', 50000, 20), call_record('jq-smart-01', 50000, 90)])
        run = self.load(path)
        self.assertEqual(stats.cost_curve(run), [[0.0, 50], [.5, 50], [.5, 100], [1.0, 100]])
        self.write_log(path, [call_record('jq-smart-01', 100000, 120)])
        run = self.load(path)
        self.assertEqual(run['values']['C1_usd'], 1)
        self.assertIsNone(run['cost_events'])

    def test_wait_over_five_percent_invalidates_run(self):
        path = self.make_run()
        self.write_log(path, [call_record('jq-smart-01', wait_sec=6)])
        self.assertIsNone(self.load(path)['values']['P1_branches'])
        self.assertTrue(any('5%' in error for error in self.load(path)['errors']))

    def test_missing_or_incomplete_b4_keeps_cost_only(self):
        path = self.make_run(coverage=False)
        self.assertEqual(self.load(path)['values']['C1_usd'], 1)
        self.assertIsNone(self.load(path)['values']['P1_branches'])
        path2 = self.make_run(rep=2)
        self.change_json(path2.with_name('02-coverage') / 'measurement.json', status='incomplete')
        self.assertIsNone(self.load(path2)['values']['P1_branches'])

    def test_b4_summary_csv_and_identity_mismatches(self):
        for rep, updates in enumerate(({'branch_covered': 99}, {'branch_total': 201}, {'branch_covered': True}), 1):
            path = self.make_run(rep=rep)
            self.change_json(path.with_name(path.name + '-coverage') / 'gcovr-summary.json', **updates)
            self.assertIsNone(self.load(path)['values']['P1_branches'])
        path = self.make_run(rep=4)
        self.change_json(path.with_name('04-coverage') / 'measurement.json', run_id='wrong')
        self.assertIsNone(self.load(path)['values']['P1_branches'])

    def test_denominator_or_queue_mismatch_suppresses_only_p1_in_b3_and_b6(self):
        from eval.run_data import read_run
        for rep, update in enumerate([{'baseline_branch_total': 199}, {'queue_times_sha256': 'wrong'}], 1):
            path = self.make_run(rep=rep)
            (path / 'queue_times.tsv').write_text('name\tmtime\n')
            self.change_json(path.with_name(path.name + '-coverage') / 'measurement.json', **update)
            run = self.load(path)
            self.assertIsNone(run['values']['P1_branches'])
            self.assertEqual(run['values']['C1_usd'], 1)
            self.assertIsNone(read_run(path)['p1'])

    def test_bad_model_type_does_not_abort_analysis(self):
        bad = self.make_run()
        self.change_json(bad / 'run_meta.json', model=[])
        self.make_run(rep=2)
        report = self.analyze()
        self.assertTrue(report['runs'][0]['errors'])
        self.assertEqual(report['cohorts'][0]['groups'][0]['metrics']['C1_usd']['n'], 1)

    def test_b4_corrupt_csv_and_non_cumulative_rows(self):
        for rep, replacement in enumerate(('false,false', 'true,true'), 1):
            path = self.make_run(rep=rep)
            csv_path = path.with_name(path.name + '-coverage') / 'coverage.csv'
            csv_path.write_text(csv_path.read_text().replace('true,false', replacement))
            self.assertIsNone(self.load(path)['values']['P1_branches'])

    def test_condition_mismatches_split_cohorts(self):
        first = self.make_run(rep=1)
        second = self.make_run(rep=2)
        self.change_json(second / 'run_meta.json', commit='different', machine='other machine', seed_dir='other seeds')
        report = self.analyze()
        self.assertEqual(len(report['cohorts']), 2)
        self.assertTrue(any('Condition mismatch: commit' in w for w in report['warnings']))
        self.assertTrue(all(c['goals']['C1_usd']['status'] == 'undetermined' for c in report['comparisons']))

    def test_missing_baseline_has_explicit_undetermined_goals(self):
        self.make_run(rep=1)
        self.make_run(rep=2)
        pair = self.analyze()['comparisons'][0]
        self.assertEqual(pair['second'], 'hyllfuzz (missing)')
        self.assertEqual(pair['goals']['C1_usd']['status'], 'undetermined')
        self.assertEqual(pair['goals']['P1_branches']['status'], 'undetermined')

    def test_model_mismatch_blocks_pairwise_coverage_goal(self):
        for rep in (1, 2):
            self.make_run('hyllfuzz', rep)
            smart = self.make_run('smart', rep)
            self.change_json(smart / 'run_meta.json', model='other-model')
            self.write_log(smart, [call_record(f'jq-smart-{rep:02d}', model='other-model')])
        pair = self.analyze()['comparisons'][0]
        self.assertEqual(pair['goals']['P1_branches']['status'], 'undetermined')
        self.assertIsNone(pair['metrics']['P1_branches']['p_two_sided'])

    def test_b4_conditions_differ_within_group_excludes_p1_only(self):
        self.make_run(rep=1)
        path = self.make_run(rep=2)
        self.change_json(path.with_name('02-coverage') / 'measurement.json', binary_sha256='other-build')
        group = self.analyze()['cohorts'][0]['groups'][0]
        self.assertEqual(group['metrics']['P1_branches']['n'], 0)
        self.assertEqual(group['metrics']['C1_usd']['n'], 2)

    def test_synthetic_inputs_excluded_without_demo(self):
        path = self.make_run()
        self.assertIsNone(stats.load_run(path)['values']['C1_usd'])
        proc = self.cli(demo=False)
        self.assertEqual(proc.returncode, 1)
        self.assertIn('Synthetic fixture excluded', (self.output / 'warnings.txt').read_text())

    def test_duplicate_run_identity_is_excluded(self):
        path = self.make_run()
        copy = self.root / 'copy/jq/smart/01'
        copy.parent.mkdir(parents=True)
        shutil.copytree(path, copy)
        report = stats.analyze([path, copy], demo=True)
        self.assertTrue(all(r['values']['C1_usd'] is None for r in report['runs']))
        self.assertTrue(any('Duplicate run identity' in w for w in report['warnings']))

    def test_cli_outputs_svg_and_input_preservation(self):
        paths = [self.make_run(f, rep, cost=.7 if f == 'smart' else 1,
                               covered=95 if f == 'smart' else 100) for f in stats.FUZZERS for rep in (1, 2)]
        before = {p: p.read_bytes() for p in self.results.rglob('*') if p.is_file()}
        proc = self.cli()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual({p.name for p in self.output.iterdir()}, {'summary.csv', 'statistics.json', 'time_coverage.svg', 'cost_coverage.svg', 'warnings.txt'})
        for name in ('time', 'cost'):
            path = self.output / f'{name}_coverage.svg'
            root = ET.parse(path).getroot()
            self.assertTrue(root.tag.endswith('svg'))
            self.assertIn('SYNTHETIC DEMONSTRATION', path.read_text())
            self.assertIn('gcovr P1', path.read_text())
        with (self.output / 'summary.csv').open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(all(r['data_kind'] == 'demonstration' for r in rows))
        self.assertTrue(any(r['kind'] == 'group' for r in rows))
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)
        sentinel = (self.output / 'statistics.json').read_bytes()
        self.assertNotEqual(self.cli().returncode, 0)
        self.assertEqual((self.output / 'statistics.json').read_bytes(), sentinel)

    def test_explicit_b4_association(self):
        path = self.make_run()
        separate = self.root / 'external-report'
        path.with_name('01-coverage').rename(separate)
        proc = self.cli('--coverage', f'{path}={separate}')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads((self.output / 'statistics.json').read_text())
        self.assertEqual(report['runs'][0]['values']['P1_branches'], 100)

    def test_svg_escapes_untrusted_labels(self):
        path = self.make_run()
        self.change_json(path / 'run_meta.json', model='<script>&')
        self.write_log(path, [call_record('jq-smart-01', model='<script>&')])
        svg = stats.svg_chart(self.analyze(), 'time')
        ET.fromstring(svg)
        self.assertNotIn('<script>', svg)
        self.assertIn('&lt;script&gt;&amp;', svg)


if __name__ == '__main__':
    unittest.main()
