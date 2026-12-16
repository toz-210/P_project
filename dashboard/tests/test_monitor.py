"""Synthetic file-only monitoring tests, no target execution."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from eval.run_data import read_run


class MonitorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'calc/smart/01'
        for sub in ('agent/llm_io', 'master/queue', 'master/crashes'):
            (self.root/sub).mkdir(parents=True)
        (self.root/'master/fuzzer_stats').write_text('start_time: 100\nlast_update: 130\n')
        (self.root/'master/plot_data').write_text('# unix_time, map_size\n100, 0%\n130, 25%\n')
        self.detail = dict(call_id=1, end_time=105, model='claude-sonnet-5-5',
                           usage=dict(input_tokens=3, cache_creation_input_tokens=7,
                                      cache_read_input_tokens=10, output_tokens=6), agent_seed_id=1)
        self.file = self.root/'agent/llm_io/call_000001_meta.json'
        self.file.write_text(json.dumps(self.detail))
        (self.root/'master/queue/id:000001,sync:agent,src:000001,+cov').touch()

    def test_snapshot_advances_without_verdict_log(self):
        r = read_run(self.root)
        self.assertEqual((r['meta']['target'], r['meta']['fuzzer'], r['meta']['rep']), ('calc','smart','01'))
        self.assertIsNone(r['metrics'])
        m = r['live']
        self.assertEqual((m['calls'], m['tokens']['total'], m['cost_usd']), (1,26,.0000845))
        self.assertEqual((m['cov_calls'], m['cov_inputs']), (1,1))
        second = self.file.with_name('call_000002_meta.json')
        second.write_text('{')
        self.assertIsNone(read_run(self.root)['live']['cost_usd'])
        second.write_text(json.dumps(dict(self.detail, call_id=2, agent_seed_id=2, end_time=110)))
        self.assertEqual(read_run(self.root)['live']['curve'][-1]['usd'], .000169)
        self.assertEqual(read_run(self.root)['live']['calls'], 2)
        (self.root/'run_meta.json').write_text(json.dumps(dict(run_id='official',target='jq',fuzzer='smart')))
        self.assertEqual(read_run(self.root)['meta']['target'], 'jq')

    def test_unpriced_incomplete_and_duplicate(self):
        for change in (dict(usage={}), dict(model='unknown'), dict(call_id=True), dict(call_id=2)):
            self.file.write_text(json.dumps(dict(self.detail, **change)))
            self.assertIsNone(read_run(self.root)['live']['cost_usd'])
        self.file.write_text(json.dumps(self.detail))
        self.file.with_name('call_000002_meta.json').write_text(json.dumps(self.detail))
        data = read_run(self.root)['live']
        self.assertEqual(data['calls'], 1)
        self.assertTrue(data['partial'])

    def test_preview_never_follows_links_or_reads_unbounded_files(self):
        folder = self.root/'master/crashes'
        (folder/'README.txt').touch()
        (folder/'id:1,link').symlink_to(self.file)
        (folder/'id:2,text').write_text('1 + 2')
        os.utime(folder/'id:2,text', (115,115))
        (folder/'id:3,binary').write_bytes(b'\0'*1024)
        items = read_run(self.root)['crashes']['items']
        self.assertEqual(len(items), 2)
        self.assertEqual((items[0]['elapsed_sec'], items[0]['preview']), (15, '1 + 2'))
        self.assertEqual(items[1]['encoding'], 'HEX')
        self.assertTrue(items[1]['truncated'])
        self.assertEqual(len(items[1]['preview'].split()), 512)
