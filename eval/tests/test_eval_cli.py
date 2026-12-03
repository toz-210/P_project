"""Exercise B1/B2 entry points, cost contracts and B3 regression behavior."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from eval.cost import analyze
from eval.log_reader import FIELDS, INTEGER_FIELDS, read_log, record_errors
from eval.metrics import summarize
from eval.run_data import read_run

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'eval/fixtures/results/jq/smart/01'
FIXTURE_LOG = FIXTURE / 'agent/llm_calls.jsonl'


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'llm_calls.jsonl'
        self.rows = [json.loads(line) for line in FIXTURE_LOG.read_text().splitlines()]
        self.write_rows(self.rows)

    def write_rows(self, rows):
        self.path.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')

    def cli(self, name, path=None, *options):
        return subprocess.run([sys.executable, str(ROOT/'eval'/name), str(path or self.path),
                               *map(str, options)], cwd=self.root, capture_output=True,
                              text=True, timeout=15)

    def test_official_b1_read_only_success(self):
        before = hashlib.sha256(FIXTURE_LOG.read_bytes()).hexdigest()
        result = self.cli('validate_log.py', FIXTURE_LOG)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS: 12 records', result.stdout)
        self.assertEqual(result.stderr, '')
        self.assertEqual(hashlib.sha256(FIXTURE_LOG.read_bytes()).hexdigest(), before)

    def test_official_b2_output_and_shared_metrics(self):
        before = FIXTURE_LOG.read_bytes()
        result = self.cli('cost.py', FIXTURE_LOG)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {
            'Log records (readable)': '12', 'C3 LLM calls': '10',
            'Solved calls': '2', 'Unsolved calls': '4', 'Error calls': '4',
            'Skip': '1', 'Defer': '1', 'Input tokens (including cache)': '23,270',
            'C2 Uncached input tokens': '1,210', 'C2 Cache write tokens': '4,100',
            'C2 Cache read tokens': '17,960', 'C2 Output tokens': '1,296',
            'Total tokens': '24,566', 'C4 Average tokens per call': '2,456.6',
            'C1 API equivalent cost (USD)': '$0.027426',
            'P3 Unique solved roadblocks': '2',
            'C6 Cost per solved roadblock (USD)': '$0.013713',
            'Tokens per solved roadblock': '12,283',
            'Confirmed duration (seconds)': '7,200',
            'C5 API equivalent cost per hour (USD)': '$0.013713',
        }
        for label, value in expected.items():
            self.assertIn(f'{label}: {value}\n', result.stdout)
        for roadblock, calls in [('src/jv_parse.c:412',1), ('src/jv_parse.c:530',7), ('src/jv_print.c:201',2)]:
            self.assertIn(f'  {roadblock}: {calls}\n', result.stdout)
        self.assertEqual(FIXTURE_LOG.read_bytes(), before)

    def test_every_required_field_is_checked(self):
        for index, field in enumerate(FIELDS):
            row = copy.deepcopy(self.rows[1])
            del row[field]
            self.rows.append(row)
        self.write_rows(self.rows)
        result = self.cli('validate_log.py')
        self.assertEqual(result.returncode, 1)
        for line, field in enumerate(FIELDS,13):
            self.assertIn(f':{line}: missing fields: {field}',result.stderr)
        self.assertIn('12 readable records', result.stdout)

    def test_corruption_is_line_local_and_b1_fails_while_b3_keeps_data(self):
        self.path.write_bytes(json.dumps(self.rows[1]).encode()+b'\n{broken\n\xff\n\n'+
                              json.dumps(self.rows[2]).encode()+b'\n{"truncated":')
        before = self.path.read_bytes()
        result = self.cli('validate_log.py')
        self.assertEqual(result.returncode, 1)
        for line in (2,3,4,6):
            self.assertIn(f':{line}:', result.stderr)
        self.assertIn('invalid UTF-8',result.stderr)
        self.assertIn('2 readable records',result.stdout)
        log = read_log(self.path)
        self.assertEqual(summarize(log)['calls'],2)
        self.assertIsNone(summarize(log)['cost_usd'])
        cost = self.cli('cost.py')
        self.assertEqual(cost.returncode,1)
        self.assertIn('C1 API equivalent cost (USD): No data',cost.stdout)
        self.assertIn('C6 Cost per solved roadblock (USD): No data',cost.stdout)
        self.assertEqual(self.path.read_bytes(),before)

    def test_empty_missing_and_directory_inputs(self):
        empty = self.root/'empty'
        empty.write_bytes(b'')
        for path in (empty,self.root/'missing',self.root):
            for script in ('validate_log.py','cost.py'):
                with self.subTest(path=path,script=script):
                    result = self.cli(script,path)
                    self.assertEqual(result.returncode,1,result.stderr)
                    self.assertNotIn('Traceback',result.stderr)
                    self.assertTrue(result.stderr)

    def test_run_id_reports_original_line_before_timestamp_sort(self):
        self.rows[2]['run_id'] = 'other-run'
        self.write_rows(self.rows)
        result = self.cli('validate_log.py')
        self.assertEqual(result.returncode,1)
        self.assertIn(":3: run_id 'other-run'",result.stderr)
        self.assertIn('on line 1',result.stderr)
        self.assertFalse(analyze(self.path)['valid'])
        self.assertIsNone(analyze(self.path)['metrics']['cost_usd'])

    def test_cache_overflow_negative_and_bool_tokens(self):
        for index,value in enumerate((True,-1,1.5)):
            self.rows[index+1]['input_tokens']=value
        self.rows[5]['cache_read_tokens']=100000
        self.write_rows(self.rows)
        result=self.cli('validate_log.py')
        self.assertEqual(result.returncode,1)
        for line in (2,3,4):
            self.assertIn(f':{line}: input_tokens must be',result.stderr)
        self.assertIn(':6: cache tokens exceed',result.stderr)
        self.assertIsNone(analyze(self.path)['metrics']['cost_usd'])

    def test_iso_times_types_nonfinite_and_result_rules(self):
        cases=[('ts','2026-02-30T12:00:00+09:00'),('ts','2026-12-02T12:00:00'),
               ('ts',12),('elapsed_sec',-1),('wait_sec',float('nan')),
               ('latency_sec',float('inf')),('latency_sec',True),('model',None),
               ('result','unknown'),('context_level',False),('reason',[])]
        rows=[]
        for key,value in cases:
            rows.append(dict(self.rows[1],**{key:value}))
        self.write_rows(rows)
        result=self.cli('validate_log.py')
        self.assertEqual(result.returncode,1)
        for line in range(1,len(rows)+1):
            self.assertIn(f':{line}:',result.stderr)

    def test_four_decisions_and_non_call_constraints(self):
        dictionary=dict(self.rows[0],decision='dict',result='solved',reason='stalled')
        valid=[self.rows[1],dictionary,dict(dictionary,result='unsolved'),self.rows[0],self.rows[-1]]
        self.write_rows(valid)
        self.assertEqual(self.cli('validate_log.py').returncode,0)
        for decision in ('dict','skip','defer'):
            base = dictionary if decision=='dict' else dict(self.rows[0],decision=decision)
            for key in (*INTEGER_FIELDS,'latency_sec','wait_sec','model','context_level'):
                bad=dict(base,**{key:'sonnet' if key=='model' else 1})
                self.assertTrue(record_errors(bad),(decision,key))
        self.assertTrue(record_errors(dict(dictionary,result=None)))
        self.assertTrue(record_errors(dict(self.rows[0],result='solved')))

    def test_error_tokens_are_included(self):
        self.write_rows([r for r in self.rows if r['result']=='error'])
        report=analyze(self.path)
        self.assertTrue(report['valid'])
        m=report['metrics']
        self.assertEqual(m['calls'],4)
        self.assertEqual(m['tokens']['total'],7013)
        self.assertAlmostEqual(m['cost_usd'],.005722)

    def test_unknown_alias_and_mixed_models_never_priced(self):
        for mode in ('unknown','sonnet','mixed'):
            rows=copy.deepcopy(self.rows)
            for row in rows:
                if row['decision']=='call':
                    row['model']='claude-sonnet-5-5' if mode=='mixed' else mode
            if mode=='mixed':rows[1]['model']='other-model'
            self.write_rows(rows)
            result=self.cli('cost.py')
            self.assertEqual(result.returncode,1)
            self.assertIn('C1 API equivalent cost (USD): No data',result.stdout)
            self.assertIn('C6 Cost per solved roadblock (USD): No data',result.stdout)
            self.assertTrue(result.stderr)

    def write_meta(self, **overrides):
        meta=json.loads((FIXTURE/'run_meta.json').read_text())
        meta.update(overrides)
        path=self.root/'run_meta.json'
        path.write_text(json.dumps(meta))
        return path

    def test_explicit_meta_and_confirmed_duration(self):
        meta=self.write_meta(duration_sec=7200)
        result=self.cli('cost.py',self.path,'--run-meta',meta)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('Confirmed duration (seconds): 7,200',result.stdout)
        self.assertIn('C5 API equivalent cost per hour (USD): $0.013713',result.stdout)

    def test_early_and_failed_runs_have_no_c5(self):
        meta = self.write_meta(duration_sec=21600)
        report = analyze(self.path, meta)
        self.assertEqual(report['metrics']['cost_usd'], .027426)
        self.assertIsNone(report['metrics']['cost_per_hour_usd'])
        meta = self.write_meta()
        sidecars = self.root.parent / '.runner'
        sidecars.mkdir(exist_ok=True)
        status = sidecars / f'{self.root.name}.json'
        self.addCleanup(status.unlink, missing_ok=True)
        status.write_text(json.dumps({'status': 'interrupted', 'rep': 1}))
        report = analyze(self.path, meta)
        self.assertIsNone(report['duration_sec'])
        self.assertIsNone(report['metrics']['cost_per_hour_usd'])

    def test_duplicate_fields_fail_locally_and_preserve_other_rows(self):
        with self.path.open('a') as stream:
            stream.write(json.dumps(self.rows[1])[:-1] + ', "input_tokens": 0}\n')
        result = self.cli('validate_log.py')
        self.assertEqual(result.returncode, 1)
        self.assertIn('duplicate JSON field: input_tokens', result.stderr)
        self.assertEqual(len(read_log(self.path).records), 12)
        self.assertIsNone(analyze(self.path)['metrics']['cost_usd'])

    def test_error_alias_invalidates_cost_even_with_zero_tokens(self):
        rows = [dict(self.rows[1]), dict(next(r for r in self.rows if r['result']=='error' and r['input_tokens']==0))]
        rows[-1]['model'] = 'sonnet'
        self.write_rows(rows)
        report = analyze(self.path)
        self.assertIsNone(report['metrics']['cost_usd'])
        self.assertIn('Mixed or mismatched models', report['metrics']['cost_reason'])

    def test_meta_model_and_run_id_mismatch(self):
        for key,value in [('model','sonnet'),('run_id','another-run'),('run_id',[]),('model',{})]:
            meta=self.write_meta(**{key:value})
            result=self.cli('cost.py',self.path,'--run-meta',meta)
            self.assertEqual(result.returncode,1,(key,result.stderr))
            for metric in ('C1 API equivalent cost (USD)','C5 API equivalent cost per hour (USD)',
                           'C6 Cost per solved roadblock (USD)'):
                self.assertIn(metric+': No data',result.stdout)

    def test_unknown_zero_negative_and_invalid_duration(self):
        report=analyze(self.path)
        self.assertTrue(report['valid'])
        self.assertIsNone(report['metrics']['cost_per_hour_usd'])
        for end in (None,'bad-time','2026-12-02T12:00:00+09:00','2026-12-02T11:00:00+09:00'):
            meta=self.write_meta(end_ts=end)
            report=analyze(self.path,meta)
            self.assertTrue(report['valid'])
            self.assertEqual(report['metrics']['cost_usd'],.027426)
            self.assertIsNone(report['metrics']['cost_per_hour_usd'])
        for duration in (None,0,-1,True,float('inf'),float('nan')):
            self.assertIsNone(summarize(read_log(self.path),duration_sec=duration)['cost_per_hour_usd'])

    def test_invalid_explicit_metadata_suppresses_cost(self):
        meta=self.root/'bad.json'
        for data in ('','broken','[]','{"run_id": NaN}'):
            meta.write_text(data)
            report=analyze(self.path,meta)
            self.assertFalse(report['valid'])
            self.assertIsNone(report['metrics']['cost_usd'])
        self.assertEqual(self.cli('cost.py',self.path,'--run-meta',self.root/'missing').returncode,1)

    def test_dictionary_and_duplicate_solved_roadblocks(self):
        dictionary=dict(self.rows[0],decision='dict',reason='stalled',result='solved')
        self.rows.extend([dictionary,dict(dictionary),dict(dictionary,result='unsolved',roadblock='a.c:20')])
        self.write_rows(self.rows)
        m=analyze(self.path)['metrics']
        self.assertEqual(m['calls'],10)
        self.assertEqual(m['cost_usd'],.027426)
        self.assertEqual(m['tokens']['total'],24566)
        self.assertEqual(m['solved_roadblocks'],3)
        self.assertAlmostEqual(m['cost_per_solved_usd'],.009142)

    def test_zero_calls_with_and_without_solved(self):
        for result in ('solved','unsolved'):
            self.write_rows([dict(self.rows[0],decision='dict',reason='stalled',result=result)])
            report=analyze(self.path)
            self.assertTrue(report['valid'])
            m=report['metrics']
            self.assertEqual(m['calls'],0)
            self.assertEqual(m['tokens']['total'],0)
            self.assertEqual(m['cost_usd'],0)
            self.assertIsNone(m['average_tokens_per_call'])
            self.assertEqual(m['cost_per_solved_usd'],0 if result=='solved' else None)
            self.assertEqual(m['tokens_per_solved'],0 if result=='solved' else None)

    def test_b3_result_matches_cli_without_changing_existing_metrics(self):
        cli=analyze(FIXTURE_LOG)['metrics']
        dashboard=read_run(FIXTURE)['metrics']
        self.assertEqual({k:v for k,v in cli.items() if k!='cost_per_hour_usd'},
                         {k:v for k,v in dashboard.items() if k!='cost_per_hour_usd'})
        self.assertEqual(dashboard['results'],{'solved':2,'unsolved':4,'error':4})
        self.assertEqual(dashboard['cumulative'][-1]['tokens'],24566)
        self.assertEqual(dashboard['cumulative'][-1]['calls'],10)
        self.assertEqual(dashboard['cost_usd'],.027426)

    def test_module_invocation_and_no_argument_usage_error(self):
        for script in ('eval.validate_log','eval.cost'):
            result=subprocess.run([sys.executable,'-m',script,str(FIXTURE_LOG)],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
        result=subprocess.run([sys.executable,str(ROOT/'eval/validate_log.py')],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('usage:',result.stderr)


if __name__=='__main__':
    unittest.main()
