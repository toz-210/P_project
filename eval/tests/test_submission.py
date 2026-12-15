"""Submission regressions using only disposable synthetic files."""
import csv
from datetime import timedelta
import json
import os
import shutil
import unittest

from dashboard.server import discover_runs
from eval import stats, submission
from eval.run_data import read_run
from eval.tests import test_stats as fixtures

M5 = {k: k == 'm5' for k in stats.METHODS}
REVIEW = {'mujs': {'approval': 'test only', 'commits': [stats.MUJS_FIRST, stats.SIZE_CAP]}}


class SubmissionTest(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ArtifactsTest()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def named(self, rep):
        p = self.f.make_run(rep=rep, methods=M5, coverage=False)
        root = self.f.results / 'mujs/smart' / f'm5_{rep:02d}'
        root.parent.mkdir(parents=True, exist_ok=True)
        p.rename(root)
        rid = f'mujs-smart-{root.name}'
        self.f.change_json(root / 'run_meta.json', target='mujs', rep=None, run_id=rid,
                           duration_sec=14400, end_ts=(fixtures.START + timedelta(hours=4)).isoformat(),
                           commit=stats.MUJS_FIRST if rep == 1 else stats.SIZE_CAP)
        self.f.write_log(root, [fixtures.call_record(rid, elapsed=10, result='unsolved')])
        return root

    def test_drop_states_and_boundary_never_change_calls(self):
        root = self.named(2)
        path = root / 'agent/oversize_dropped.jsonl'
        before = stats.load_run(root, demo=True)['values']
        self.assertIsNone(submission.dropped(path)['recorded'])
        path.touch()
        self.assertEqual(submission.dropped(path)['state'], 'empty')
        def line(n):
            return json.dumps(dict(size=n, ts=fixtures.START.isoformat(), roadblock='x:1',
                                   generator='call_000001.py')) + '\n'
        path.write_text(line(2049))
        self.assertEqual(submission.dropped(path)['state'], 'present')
        path.write_text(line(2048) + line(2049) + 'bad\n' + line(3000) + '{"size":')
        a = submission.dropped(path)
        self.assertEqual((a['state'], a['recorded'], a['generators']), ('partial', 2, 1))
        self.assertEqual(a['bytes']['min'], 2049)
        self.assertEqual(len(a['issues']), 3)
        self.assertIn('incomplete tail', a['issues'][-1])
        self.assertEqual(stats.load_run(root, demo=True)['values'], before)

    def test_scope_restart_and_leave_first_out(self):
        roots = [self.named(i) for i in range(1, 6)]
        self.assertEqual(stats.discover([self.f.results]), roots)
        self.assertEqual(discover_runs(self.f.results), roots)
        self.assertFalse(read_run(roots[1])['preliminary'])
        def groups(paths, review=None):
            report = stats.analyze(paths, demo=True, final_study=True, reviewed_commits=review)
            return sorted(c['groups'][0]['metrics']['C1_usd']['n'] for c in report['cohorts'])
        self.assertEqual(groups(roots), [1,4])
        self.assertEqual(groups(roots, REVIEW), [5])
        self.assertEqual(groups(roots[1:], REVIEW), [4])
        self.f.change_json(roots[1]/'run_meta.json', machine='different')
        self.assertEqual(groups(roots, REVIEW), [1,4])
        with self.assertRaises(ValueError):
            groups(roots, {'mujs': dict(approval='other', commits=['a'*40,'b'*40])})

    def test_cross_arm_decision_preserves_original_revisions(self):
        review = stats.obj(fixtures.REPO / 'eval/final_reviewed_commits.json')
        def item(target, arm, rep, sha):
            record = dict(fuzzer=arm, commit=sha, rep=None if arm == 'smart' else rep)
            return dict(conditions=dict(target=target, commit=sha), meta=record,
                        warnings=[], evaluated_rep=rep if arm == 'smart' else None)
        for target in ('mujs', 'jq'):
            runs = [item(target, arm, rep, stats.study_commit(target, arm, rep))
                    for arm in stats.FUZZERS for rep in range(1, 6)]
            stats.apply_review(runs, review, final_study=True)
            self.assertEqual(len({r['conditions']['commit'] for r in runs}), 1)
            self.assertTrue(all(r['meta']['commit'] in review[target]['commits'] for r in runs))
        wrong = [item('mujs', 'smart', 1, stats.SIZE_CAP),
                 item('jq', 'hyllfuzz', 2, stats.SIZE_CAP),
                 item('mujs', 'afl', 4, stats.AFL_FIRST),
                 item('jq', 'smart', 5, '9' * 40)]
        stats.apply_review(wrong, review, final_study=True)
        self.assertTrue(all(r['conditions']['commit'] == r['meta']['commit'] for r in wrong))
        review['jq']['commits'].append('a' * 40)
        with self.assertRaises(ValueError):
            stats.apply_review([], review, final_study=True)

    def test_jq_partial_then_full_comparison(self):
        review = stats.obj(fixtures.REPO / 'eval/final_reviewed_commits.json')
        paths = []
        for arm in ('hyllfuzz', 'smart'):
            for rep in range(1, 6):
                path = self.f.make_run(arm, rep=rep, coverage=False,
                                       methods=M5 if arm == 'smart' else None)
                if arm == 'smart':
                    named = path.with_name(f'm5_{rep:02d}')
                    path.rename(named)
                    path = named
                rid = f'jq-{arm}-{path.name}'
                self.f.change_json(path / 'run_meta.json', run_id=rid,
                                   rep=None if arm == 'smart' else rep,
                                   duration_sec=14400, end_ts=(fixtures.START + timedelta(hours=4)).isoformat(),
                                   commit=stats.SIZE_CAP if arm == 'smart' else stats.BASELINES['jq'])
                self.f.write_log(path, [fixtures.call_record(rid, elapsed=10)])
                paths.append(path)
        for n in (3, 5):
            report = stats.analyze(paths[:5+n], demo=True, final_study=True, reviewed_commits=review)
            pair, = report['comparisons']
            metric = pair['metrics']['C1_usd']
            self.assertEqual((metric['n_first'], metric['n_second']), (n, 5))
            self.assertEqual(metric['incomplete_sample'], n < 5)
            self.assertIsNone(pair['metrics']['P1_branches']['p_two_sided'])

    def test_calc_case_only_and_archive_provenance(self):
        review = stats.obj(fixtures.REPO / 'eval/final_reviewed_commits.json')
        for arm in stats.FUZZERS:
            path = self.f.make_run(arm, coverage=False, methods=M5 if arm == 'smart' else None)
            rid = f'calc-{arm}-01'
            self.f.change_json(path/'run_meta.json', target='calc', run_id=rid,
                               duration_sec=14400, end_ts=(fixtures.START + timedelta(hours=4)).isoformat(),
                               commit=stats.MUJS_FIRST if arm == 'smart' else stats.SIZE_CAP)
            if arm != 'afl':
                self.f.write_log(path, [fixtures.call_record(rid, elapsed=10)])
        (self.f.results/'jq').rename(self.f.results/'calc')
        paths = stats.discover([self.f.results])
        report = stats.analyze(paths, demo=True, final_study=True, reviewed_commits=review)
        self.assertEqual(report['data_kind'], 'demonstration')
        cohort, = report['cohorts']
        self.assertTrue(cohort['conditions']['commit'].startswith('reviewed:'))
        self.assertEqual([g['repetitions_found'] for g in cohort['groups']], [1, 1, 1])
        pair, = [pair for pair in report['comparisons'] if pair['goals']]
        for key in ('C1_usd', 'P1_branches'):
            self.assertEqual(pair['goals'][key]['status'], 'undetermined')
            self.assertIsNone(pair['metrics'][key]['p_two_sided'])
            self.assertIsNone(pair['metrics'][key]['a12'])
        self.assertEqual(stats.analyze([], final_study=True, reviewed_commits=review)['data_kind'],
                         'experimental_archive_unverified')
        for name in ('02', 'demo_01'):
            path = paths[0].with_name(name)
            shutil.copytree(paths[0], path)
            self.f.change_json(path/'run_meta.json', run_id=f'calc-afl-{name}', rep=2)
            self.assertTrue(stats.load_run(path, demo=True, final_study=True)['errors'])

    def test_invalid_review_lists_and_legacy_scope(self):
        for target in ('mujs', 'jq', 'calc'):
            for invalid in ('a' * 40, stats.SIZE_CAP[:7], stats.SIZE_CAP):
                review = stats.obj(fixtures.REPO / 'eval/final_reviewed_commits.json')
                review[target]['commits'].append(invalid)
                with self.assertRaises(ValueError):
                    stats.apply_review([], review, final_study=True)
        self.assertEqual(stats.obj(fixtures.REPO / 'eval/mujs_restart.json')['mujs']['commits'],
                         REVIEW['mujs']['commits'])
        run = dict(meta=dict(fuzzer='afl', rep=1), warnings=[],
                   conditions=dict(target='mujs', commit=stats.MUJS_FIRST))
        stats.apply_review([run], REVIEW, final_study=True)
        self.assertEqual(run['conditions']['commit'], stats.MUJS_FIRST)

    def test_two_second_tolerance_is_opt_in_and_preserves_other_guards(self):
        review = stats.obj(fixtures.REPO / 'eval/final_reviewed_commits.json')
        paths = [self.named(i) for i in (1, 2)]
        def groups(tolerance):
            return stats.analyze(paths, demo=True, final_study=True, reviewed_commits=review,
                                 duration_tolerance_sec=tolerance)
        meta = paths[1]/'run_meta.json'
        self.f.change_json(meta, end_ts=(fixtures.START + timedelta(seconds=14402)).isoformat())
        self.assertEqual(len(groups(None)['cohorts']), 2)
        accepted = groups(2)
        self.assertEqual(len(accepted['cohorts']), 1)
        self.assertEqual(accepted['runs'][1]['duration'], 14402)
        for key, value in [('machine', 'other'), ('seed_dir', 'other'), ('commit', 'e'*40)]:
            previous = stats.obj(meta)[key]
            self.f.change_json(meta, **{key: value})
            self.assertEqual(len(groups(2)['cohorts']), 2)
            self.f.change_json(meta, **{key: previous})
        for seconds in (14399, 14403):
            self.f.change_json(meta, end_ts=(fixtures.START + timedelta(seconds=seconds)).isoformat())
            self.assertTrue(groups(2)['runs'][1]['errors'])

    def test_ineligible_folders_and_missing_named_meta(self):
        source = self.named(1)
        bad = [source.with_name(n) for n in ['m5_02_oversize','m5_03_aborted','c_m2','offline']]
        for p in bad:
            shutil.copytree(source, p)
        missing = source.with_name('m5_04')
        missing.mkdir()
        report = stats.analyze(stats.discover([self.f.results]), demo=True, final_study=True)
        self.assertEqual(len(report['runs']), 6)
        self.assertEqual(sum(bool(r['errors']) for r in report['runs']), 5)
        self.assertEqual(report['cohorts'][0]['groups'][0]['repetitions_found'], 1)
        self.assertFalse(stats.analyze([source], final_study=True)['cohorts'])

    def test_duplicate_across_changed_conditions(self):
        p = self.named(1)
        copy = self.f.root / 'other/mujs/smart/m5_01'
        shutil.copytree(p, copy)
        self.f.change_json(copy/'run_meta.json', machine='different')
        report = stats.analyze([p, copy], demo=True)
        self.assertFalse(report['cohorts'])
        self.assertTrue(all('Duplicate' in r['errors'][0] for r in report['runs']))

    def test_tracker_clock_and_unique_calls(self):
        p = self.named(1)
        t = int(fixtures.START.timestamp())
        detail = p/'agent/llm_io/call_000001_meta.json'
        fixtures.write_json(detail, dict(call_id=1, end_time=t+10, agent_seed_id=0, agent_seed_ids=[0,1]))
        for name in ('agent', 'master'):
            q = p/name/'queue'
            q.mkdir(parents=True)
            for i in (0,1):
                f = q / (f'id:{i:06d},' + ('x' if name=='agent' else f'sync:agent,src:{i:06d},+cov'))
                f.touch()
                when = t + (20 if name=='agent' else 620+i)
                os.utime(f,(when,when))
        (p/'master/fuzzer_stats').write_text(f'paths_total : 2\nstart_time : {t}\nlast_update : {t+700}\n')
        r = stats.load_run(p,demo=True)
        check = submission.audit(r)['queue_check']
        self.assertEqual((check['cov_calls'],check['cov_inputs'],check['import_calls']), (1,2,1))
        self.assertEqual((check['within_600_from_saved_mtime'],check['within_600_from_call_end']), (1,0))
        self.assertEqual(check['boundary_calls'], [1])
        self.assertEqual(r['values']['P3_solved'], 0)
        self.assertIsNone(r['values']['C6_usd_per_solved'])
        detail.unlink()
        self.assertNotIn('queue_check',submission.audit(r))

    def test_zero_token_timeout_scenario_is_not_official(self):
        p = self.named(2)
        rid = 'mujs-smart-m5_02'
        self.f.write_log(p, [fixtures.call_record(rid, elapsed=1),
                             fixtures.call_record(rid, 0, elapsed=310, result='error', model='sonnet')])
        for i, elapsed in enumerate([1,310],1):
            fixtures.write_json(p/f'agent/llm_io/call_{i:06d}_meta.json',
                                dict(call_id=i,end_time=fixtures.START.timestamp()+elapsed,
                                     model='sonnet' if i==2 else 'claude-sonnet-5-5',error='timeout: test'))
        r = stats.load_run(p,demo=True)
        self.assertIsNone(r['values']['C1_usd'])
        a = submission.audit(r)['timeout_sensitivity']
        self.assertEqual((a['recorded_usd'],a['hypothetical_usd']), (1,2))
        self.f.change_json(p/'agent/llm_io/call_000002_meta.json',error='unknown')
        self.assertNotIn('timeout_sensitivity',submission.audit(r))

    def test_public_scope_and_count_difference(self):
        for rep in (1, 2):
            self.f.make_run('afl', rep, covered=80)
            self.f.make_run('hyllfuzz', rep, covered=100)
            self.f.make_run('smart', rep, covered=95, cost=.5)
        report = stats.analyze(stats.discover([self.f.results]), demo=True)
        self.f.output.mkdir()
        submission.write_submission(report, self.f.output)
        with (self.f.output/'presentation.csv').open(encoding='utf-8-sig') as stream:
            rows = {r['metric']:r for r in csv.DictReader(stream) if r['group'].startswith('smart')}
        self.assertFalse(any(k.startswith(('P3_', 'P4_', 'P5_', 'C6_')) for k in rows))
        self.assertEqual(float(rows['delta_branches']['value']), 15)
        self.assertEqual(float(rows['E2']['value']), 30)
        self.assertEqual(float(rows['P1_branches_retention_percent']['value']), 95)
        from eval.presentation import draw
        from unittest.mock import MagicMock
        for number in (13, 14):
            self.assertTrue(draw(MagicMock(), number, report['cohorts'][0]['groups'], [], []))
        self.assertFalse(draw(MagicMock(), 15, [], [], report['comparisons']))

    def test_report_and_timed_crossing(self):
        for rep in (1,2):
            for kind in ('smart','hyllfuzz'):
                p = self.f.make_run(kind, rep, methods=M5 if kind=='smart' else None)
                (p/'master').mkdir()
                (p/'master/fuzzer_stats').write_text('unique_crashes : 0\n')
        report = stats.analyze(stats.discover([self.f.results]), demo=True)
        self.f.output.mkdir()
        submission.write_submission(report,self.f.output)
        with (self.f.output/'report.csv').open(encoding='utf-8-sig') as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(all(r['data_kind']=='demonstration' for r in rows))
        smart = {r['metric']:r for r in rows if r['group'].startswith('smart')}
        self.assertEqual(smart['P2_first_sample_sec']['value'],'80.0')
        self.assertEqual(smart['C1_usd']['p_two_sided'],'1.0')
        self.assertEqual(smart['P4_unsolved_fraction']['mean'],'0.0')
        self.assertEqual(smart['P5_first_logged_solve']['value'],'{"1": 1}')
        self.assertEqual(smart['P6_afl_unique_crashes']['mean'],'0')

    def test_reviewed_png_and_svg(self):
        import importlib.util
        import struct
        if not importlib.util.find_spec('matplotlib'):
            self.skipTest('optional matplotlib unavailable')
        from eval.presentation import distribution, export
        from unittest.mock import MagicMock
        report = stats.analyze([self.named(1), self.named(2)], demo=True,
                               final_study=True, reviewed_commits=REVIEW)
        axes = [MagicMock(), MagicMock()]
        distribution(axes, report['cohorts'][0]['groups'], [report['runs']])
        self.assertEqual([c.args[0] for c in axes[0].annotate.call_args_list], ['1','2'])
        stats.write_outputs(report, self.f.output)
        index = export(report, self.f.output)
        self.assertFalse(any('Export failed' in value for value in index.values()))
        png = self.f.output / 'figures/C1-01.png'
        width, height = struct.unpack('>II', png.read_bytes()[16:24])
        self.assertGreaterEqual(width, 1800)
        self.assertGreaterEqual(height, 1000)
        self.assertIn('SYNTHETIC DEMONSTRATION', (self.f.output / 'cost_coverage.svg').read_text())

    def test_duration_outside_tolerance_excludes_only_that_run(self):
        paths = [self.named(2), self.named(3)]
        self.f.change_json(paths[0]/'run_meta.json', end_ts=(fixtures.START+timedelta(seconds=14402)).isoformat())
        r = stats.analyze(paths, demo=True, duration_tolerance_sec=1, final_study=True)
        self.assertIn('outside explicit tolerance', r['runs'][0]['errors'][0])
        self.assertEqual(r['cohorts'][0]['groups'][0]['metrics']['C1_usd']['n'], 1)
