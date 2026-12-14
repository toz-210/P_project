"""Small anonymized replicas of closed-run record shapes. No replay."""
import unittest

from dashboard.server import discover_runs
from eval import cost, stats
from eval.run_data import read_run
from eval.tests import test_stats as cases


class ClosedRunTests(unittest.TestCase):
    def setUp(self):
        self.fixture = cases.ArtifactsTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        root = self.fixture.make_run(methods={key: key == 'm5' for key in stats.METHODS}, coverage=False)
        self.root = root.rename(root.with_name('m5_01'))
        self.meta = self.root / 'run_meta.json'
        self.log = self.root / 'agent/llm_calls.jsonl'
        self.id = 'jq-smart-m5_01'
        self.fixture.change_json(self.meta, rep=None, run_id=self.id)
        self.rows = [cases.call_record(self.id, elapsed=20, result='unsolved'),
                     cases.call_record(self.id, elapsed=30, result='error')]
        self.fixture.write_log(self.root, self.rows[::-1])
        self.call = self.root / 'agent/llm_io/call_000001_meta.json'
        self.details = dict(call_id=1, end_time=cases.START.timestamp()+20, agent_seed_id=0, agent_seed_ids=[0, 1])
        cases.write_json(self.call, self.details)
        cases.write_json(self.call.with_name('call_000002_meta.json'),
                         dict(call_id=2, end_time=cases.START.timestamp()+30))
        for queue in ('agent', 'master'):
            folder = self.root / queue / 'queue'
            folder.mkdir(parents=True)
            for i in range(2):
                suffix = 'example' if queue == 'agent' else f'sync:agent,src:{i:06d},+cov'
                (folder / f'id:{i:06d},{suffix}').touch()

    def test_single_seed_m5_and_plural_precedence(self):
        cases.write_json(self.call, dict(call_id=1, end_time=cases.START.timestamp()+20, agent_seed_id=0))
        cases.write_json(self.call.with_name('call_000002_meta.json'),
                         dict(call_id=2, end_time=cases.START.timestamp()+30, agent_seed_id=1))
        r = cost.analyze(self.log)
        self.assertEqual(r['imports']['linked'], dict(queued_ids=2, import_calls=2, cov_inputs=2, cov_calls=2))
        from eval.imports import seed_ids
        self.assertEqual(seed_ids({'agent_seed_ids': [0, 1]}), [0, 1])
        self.assertEqual(seed_ids(self.details), [0, 1])
        for bad in ([], None, [True], [0, 0]):
            with self.assertRaises(ValueError):
                seed_ids(dict(agent_seed_ids=bad, agent_seed_id=0))

    def test_confirmed_timeout_is_counted_without_assuming_model(self):
        self.rows[1].update(model='sonnet', output_tokens=0)
        self.fixture.write_log(self.root, self.rows)
        file = self.call.with_name('call_000002_meta.json')
        detail = dict(call_id=2, end_time=cases.START.timestamp()+30, model='sonnet',
                      error='timeout: no response within 300 s', usage={})
        cases.write_json(file, detail)
        m = cost.analyze(self.log)['metrics']
        self.assertEqual((m['calls'], m['cost_usd'], m['confirmed_timeouts']), (2, 1, 1))
        self.assertEqual(m['timeout_sensitivity']['hypothetical_usd'], 2)
        self.assertEqual(read_run(self.root)['metrics']['cost_usd'], 1)
        r = stats.load_run(self.root, demo=True)
        self.assertEqual(r['values']['C1_usd'], 1)
        self.assertEqual(r['cost_events'][-1][1], 1)
        for change in [dict(usage={'input_tokens': 1}), dict(error='other'), dict(model='other'), dict(end_time=0)]:
            cases.write_json(file, {**detail, **change})
            self.assertFalse(cost.analyze(self.log)['valid'])
        cases.write_json(file, detail)
        del self.rows[1]['input_tokens']
        self.fixture.write_log(self.root, self.rows)
        self.assertFalse(cost.analyze(self.log)['valid'])

    def test_named_series_keeps_null_rep_and_separates_candidates(self):
        original = self.meta.read_bytes()
        candidate = self.root.with_name('c_m2')
        cases.write_json(candidate / 'run_meta.json', {'run_id': 'jq-smart-c_m2'})
        self.assertEqual(discover_runs(self.fixture.results), [candidate, self.root])
        self.assertTrue(stats.load_run(candidate, demo=True)['errors'])
        run = stats.load_run(self.root, demo=True)
        self.assertEqual(run['evaluated_rep'], 1)
        self.assertEqual(run['values']['C1_usd'], 2)
        self.assertIsNone(run['meta']['rep'])
        self.assertEqual(original, self.meta.read_bytes())

    def test_unconfirmed_named_identity_is_not_inferred(self):
        for change in (dict(run_id='other'), dict(run_id=self.id, rep=2),
                       dict(rep=None, methods={m: True for m in stats.METHODS})):
            self.fixture.change_json(self.meta, **change)
            self.assertTrue(stats.load_run(self.root, demo=True)['errors'])

    def test_reordered_log_and_final_imports_never_rewrite_solved(self):
        report = cost.analyze(self.log)
        self.assertEqual(report['imports']['linked'],
                         dict(queued_ids=2, import_calls=1, cov_inputs=2, cov_calls=1))
        self.assertEqual(read_run(self.root)['imports'], report['imports'])
        self.assertEqual(report['metrics']['solved_roadblocks'], 0)
        self.assertIsNone(report['metrics']['cost_per_solved_usd'])

    def test_missing_ambiguous_or_stale_linkage_preserves_c1(self):
        for change in (dict(agent_seed_ids=[0, 0]), dict(end_time=0), dict(agent_seed_ids=[0]), dict(call_id=3)):
            cases.write_json(self.call, {**self.details, **change})
            report = cost.analyze(self.log)
            self.assertIn('link_warning', report['imports'])
            self.assertNotIn('linked', report['imports'])
            self.assertEqual(report['metrics']['cost_usd'], 2)
        self.call.unlink()
        self.assertIn('link_warning', cost.analyze(self.log)['imports'])

    def test_alias_error_subtotal_is_never_official_pricing(self):
        self.rows[1].update(model='sonnet', output_tokens=0)
        self.fixture.write_log(self.root, self.rows)
        report = cost.analyze(self.log)
        self.assertFalse(report['valid'])
        self.assertIsNone(report['metrics']['cost_usd'])
        self.assertEqual(report['metrics']['recorded_subtotal']['usd'], 1)
        run = stats.load_run(self.root, demo=True)
        self.assertEqual(run['recorded_subtotal']['usd'], 1)
        self.assertIsNone(run['values']['C1_usd'])
        for change in (dict(output_tokens=1), dict(output_tokens=0, result='solved')):
            self.rows[1].update(change)
            self.fixture.write_log(self.root, self.rows)
            self.assertIsNone(cost.analyze(self.log)['metrics']['recorded_subtotal'])

    def test_vetted_internal_hardlink_is_materialized_only_by_opt_in(self):
        import io
        import tarfile
        from eval.unpack_results import unpack
        temp = self.fixture.root
        for n, name in enumerate(('first', '../first', 'missing')):
            archive = temp / f'{n}.tar'
            with tarfile.open(archive, 'w') as tar:
                item = tarfile.TarInfo('first')
                item.size = 1
                tar.addfile(item, io.BytesIO(b'x'))
                link = tarfile.TarInfo('second')
                link.type, link.linkname, link.mtime = tarfile.LNKTYPE, name, 1234
                tar.addfile(link)
            with self.assertRaises(ValueError):
                unpack(archive, temp / f'strict{n}')
            dest = temp / f'copy{n}'
            if n:
                with self.assertRaises(ValueError):
                    unpack(archive, dest, copy_internal_links=True)
            else:
                unpack(archive, dest, copy_internal_links=True)
                self.assertEqual((dest / 'second').read_bytes(), b'x')
                self.assertEqual((dest / 'second').stat().st_mtime, 1234)
                self.assertFalse((dest / 'first').samefile(dest / 'second'))
