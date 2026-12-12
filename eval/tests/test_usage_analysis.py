"""Independent small-number checks of run-scoped costs and diagnostic limits."""
import json
from pathlib import Path
import tempfile
import unittest
from eval.cost import analyze
from eval.log_reader import read_log, LogRead
from eval.method_analysis import analyze_methods
from eval.usage_analysis import usage_analysis
from eval.tests.test_stats import call_record


def call(t, road='a.c:1', **kwargs):
    return call_record('run-a', elapsed=t, roadblock=road, input_tokens=100,
                       output_tokens=10, **kwargs)


def log(rows, state='ok'):
    return LogRead(rows, [], state)


class UsageTests(unittest.TestCase):
    def scenario(self):
        # A solves after an error; B never solves; dict C costs nothing.
        return [call(1, result='error', cache_write_tokens=20, cache_read_tokens=30),
                call(2, context_level=1), call(3, road='b.c:2', result='unsolved', context_level=None),
                call_record('run-a', elapsed=4, roadblock='c.c:3', decision='dict',
                    model=None, context_level=None, input_tokens=0, output_tokens=0,
                    latency_sec=0, prompt_lines=0)]

    def test_independent_prices_and_partitions(self):
        r = usage_analysis(log(self.scenario()))['runs'][0]
        # (2*50 + 2.5*20 + .1*30 + 10*10)/1e6 = .000253
        # Other two calls each .000300. Error cost is part of solved A's cost.
        self.assertAlmostEqual(r['totals']['cost_usd'], .000853)
        self.assertAlmostEqual(r['roadblock_outcomes']['recorded_solved']['cost_usd'], .000553)
        self.assertAlmostEqual(r['roadblock_outcomes']['no_recorded_solution']['cost_usd'], .000300)
        self.assertAlmostEqual(r['error_calls']['cost_usd'], .000253)
        self.assertEqual(r['totals']['tokens']['total'], 330)
        self.assertEqual(r['totals']['tokens']['uncached'], 250)
        self.assertEqual(r['roadblocks'][0]['additional_recorded_calls'], 1)
        self.assertEqual(r['roadblocks'][2]['calls'], 0)
        self.assertTrue(r['roadblocks'][2]['recorded_solved'])
        self.assertEqual(r['call_count_distribution'], {1:1, 2:1})

    def test_concentration_rounding_and_tie_break(self):
        rows = [call(i, road=f'{i:02}.c:1') for i in range(11)]
        r = usage_analysis(log(rows))['runs'][0]['concentration']
        self.assertEqual(r['top_5']['count'], 5)
        self.assertEqual(r['top_10']['count'], 10)
        self.assertEqual(r['top_10_percent']['count'], 2)
        self.assertEqual(r['top_20_percent']['count'], 3)
        self.assertAlmostEqual(r['top_10_percent']['token_share'], 2/11)
        self.assertEqual(r['top_5']['roadblocks'][0]['roadblock'], '00.c:1')
        self.assertEqual((r['mean'],r['median'],r['max']), (110,110,110))

    def test_context_levels_and_outcomes(self):
        r = usage_analysis(log(self.scenario()))['runs'][0]
        self.assertEqual(set(r['levels']), {'0','1','null'})
        self.assertEqual(r['levels']['0']['results'], {'solved':0,'unsolved':0,'error':1})
        self.assertEqual(r['levels']['null']['no_recorded_solution']['tokens']['total'],110)
        self.assertAlmostEqual(r['levels']['0']['cost_share'],253/853)
        self.assertEqual(r['multiple_known_levels']['fraction'],1)
        self.assertEqual(r['roadblocks'][0]['call_end_cumulative'][-1]['cumulative_tokens'],220)

    def test_equal_timestamps_do_not_invent_retry_order(self):
        r = usage_analysis(log([call(2),call(2,context_level=1)]))['runs'][0]['roadblocks'][0]
        self.assertEqual(len(r['call_end_cumulative']),1)
        self.assertEqual(r['call_end_cumulative'][0]['calls_at_timestamp'],2)

    def test_same_roadblock_different_runs_never_pooled(self):
        rows=[call(1),dict(call(2),run_id='run-b',result='unsolved')]
        m=analyze_methods(log(rows))
        self.assertEqual(m['roadblocks'],{})
        self.assertEqual(len(m['usage']['runs']),2)
        for r in m['usage']['runs']:
            self.assertEqual(r['roadblocks'][0]['calls'],1)
            self.assertIsNone(r['totals']['cost_usd'])
        self.assertFalse(m['usage']['runs'][1]['roadblocks'][0]['recorded_solved'])

    def test_unknown_mixed_models_and_invalid_metadata_suppress_every_subgroup(self):
        for rows, allowed in [([dict(call(1),model='sonnet')],True),
                              ([call(1),dict(call(2),model='unknown')],True),
                              ([call(1)],False)]:
            r=usage_analysis(log(rows),allowed)['runs'][0]
            self.assertEqual(r['unpriced_calls'],len(rows))
            self.assertEqual(r['unpriced_tokens'],110*len(rows))
            self.assertIsNone(r['totals']['cost_usd'])
            self.assertIsNone(r['roadblocks'][0]['cost_usd'])
            self.assertIsNone(r['error_calls']['cost_share'])

    def test_no_calls_and_zero_usage(self):
        d = dict(self.scenario()[-1],decision='defer',result=None)
        r=usage_analysis(log([d]))['runs'][0]
        self.assertEqual(r['totals']['cost_usd'],0)
        self.assertIsNone(r['totals']['cost_share'])
        self.assertIsNone(r['concentration']['mean'])
        self.assertIsNone(r['multiple_known_levels']['fraction'])
        z=dict(call(1),input_tokens=0,output_tokens=0,result='unsolved')
        r=usage_analysis(log([z]))['runs'][0]
        self.assertIsNone(r['concentration']['top_5']['token_share'])
        self.assertFalse(r['roadblocks'][0]['recorded_solved'])

    def test_empty_input_is_unavailable_not_zero_price(self):
        r=usage_analysis(log([],state='empty'))
        self.assertFalse(r['pricing_available'])
        self.assertEqual(r['runs'],[])

    def test_partial_records_are_marked_and_not_priced(self):
        r=usage_analysis(LogRead([call(1)],['bad'], 'partial', 2))
        self.assertEqual(r['rejected_records'],2)
        self.assertIsNone(r['rejected_record_tokens'])
        self.assertEqual(r['runs'][0]['unpriced_tokens'],110)

    def test_input_order_does_not_change_analysis(self):
        rows=self.scenario()
        self.assertEqual(usage_analysis(log(rows)),usage_analysis(log(list(reversed(rows)))))


class ReaderReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'llm_calls.jsonl'

    def test_identical_records_are_ambiguous_not_silently_deduplicated(self):
        self.path.write_text((json.dumps(call(1))+'\n')*2)
        r=read_log(self.path)
        self.assertEqual(r.state,'partial')
        self.assertEqual(len(r.records),2)
        self.assertIn('identity ambiguous',r.warnings[0])
        self.assertIsNone(analyze(self.path)['metrics']['cost_usd'])

    def test_missing_context_is_rejected_not_level_zero(self):
        old=call(1); del old['context_level']
        self.path.write_text(json.dumps(old)+'\n'+json.dumps(call(2,context_level=None)))
        r=analyze(self.path)
        self.assertFalse(r['valid'])
        self.assertIn('missing fields: context_level',r['diagnostics'][0])
        u=r['method_analysis']['usage']
        self.assertEqual(set(u['runs'][0]['levels']),{'null'})
        self.assertEqual(u['rejected_records'],1)
        self.assertEqual(u['rejected_missing_context_calls_by_run'], {'run-a': {
            'calls': 1, 'input_tokens': 100, 'output_tokens': 10, 'cost_usd': None}})

    def test_legacy_missing_cache_fields_are_not_invented(self):
        old = call(1)
        for key in ('cache_write_tokens', 'cache_read_tokens', 'context_level'):
            del old[key]
        self.path.write_text(json.dumps(old))
        result = analyze(self.path)
        self.assertIsNone(result['metrics'])
        self.assertEqual(result['method_analysis']['usage']['rejected_missing_context_calls_by_run'], {})
        self.assertIn('cache_read_tokens', result['diagnostics'][0])

    def test_oversize_tokens_are_rejected_locally_without_overflow(self):
        row=dict(call(1), input_tokens=10**400)
        self.path.write_text(json.dumps(row)+'\n'+json.dumps(call(2)))
        r=analyze(self.path)
        self.assertEqual(r['metrics']['calls'],1)
        self.assertFalse(r['valid'])

    def test_filter_cannot_hide_unknown_model(self):
        self.path.write_text(json.dumps(dict(call(1),model='sonnet'))+'\n'+json.dumps(call(91)))
        r=analyze(self.path,exclude_first_sec=90)
        self.assertIsNone(r['auxiliary_exclusion']['metrics']['cost_usd'])
        self.assertEqual(r['method_analysis']['usage']['runs'][0]['unpriced_calls'],2)

class RelativeSummaryTests(unittest.TestCase):
    def test_cost_token_reductions_and_coverage_retention(self):
        from eval.stats import relative_summary
        r=relative_summary([60,80],[100,100,100])
        self.assertAlmostEqual(r['reduction_percent'],30)
        self.assertEqual(r['n_baseline'],3)
        self.assertEqual(relative_summary([95,95],[100,100])['retention_percent'],95)

    def test_no_invented_ratios_for_missing_singleton_zero_or_mismatch(self):
        from eval.stats import relative_summary
        for first,base,compatible in [([],[],True),([1],[1,2],True),([1,2],[0,0],True),([1,2],[2,3],False)]:
            self.assertIsNone(relative_summary(first,base,compatible)['ratio'])
