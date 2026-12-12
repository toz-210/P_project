"""Exercise real HTTP responses from the standard-library server."""
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from dashboard.server import Handler, discover_runs
from eval.cost import analyze

FIXTURE = Path(__file__).resolve().parents[2] / 'eval/fixtures/results/jq/smart/01'


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.live = Path(cls.temp.name) / '01'
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, runs=[FIXTURE, FIXTURE/'missing', cls.live]))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def test_snapshot_api_and_unavailable_run(self):
        with urlopen(self.url+'/api/runs') as response:
            payload = json.load(response)
        self.assertEqual(payload['runs'][0]['metrics']['tokens']['total'], 24566)
        self.assertIsNone(payload['runs'][1]['metrics'])

    def test_live_tail_recovery_and_cost_parity(self):
        shutil.copytree(FIXTURE, self.live)
        log = self.live / 'agent/llm_calls.jsonl'
        status = self.live.parent / '.runner/01.json'
        status.parent.mkdir()
        status.write_text(json.dumps({'rep': 1, 'status': 'running'}))

        def snapshot():
            with urlopen(self.url + '/api/runs') as response:
                run = json.load(response)['runs'][2]
            expected = analyze(log)['method_analysis']['usage']
            self.assertEqual(run['method_analysis']['usage'], json.loads(json.dumps(expected)))
            return run

        whole = log.read_bytes()
        log.write_bytes(whole.rstrip()[:-5])
        partial = snapshot()
        self.assertTrue(partial['synthetic'])
        self.assertEqual(partial['log_state'], 'partial')
        self.assertTrue(any('in-flight' in w for w in partial['warnings']))
        self.assertIsNone(partial['metrics']['cost_usd'])
        log.write_bytes(whole)
        complete = snapshot()
        self.assertEqual(complete['log_state'], 'ok')
        self.assertEqual(complete['metrics']['cost_usd'], .027426)
        meta = self.live / 'run_meta.json'
        meta.write_text('{"model":"unknown",' + meta.read_text()[1:])
        invalid = snapshot()
        self.assertIsNone(invalid['metrics']['cost_usd'])
        self.assertEqual(invalid['method_analysis']['usage']['runs'][0]['unpriced_tokens'], 24566)

    def test_assets_and_security_headers(self):
        for route in ('/', '/app.js', '/style.css'):
            with urlopen(self.url+route) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
                self.assertTrue(response.read())

    def test_arbitrary_paths_not_served(self):
        for route in ('/../AGENTS.md','/eval/fixtures/README.md','/api/run?path=/etc/passwd'):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url+route)
            self.assertEqual(error.exception.code, 404)


if __name__ == '__main__':
    unittest.main()


class DiscoveryTests(unittest.TestCase):
    def test_auxiliary_folders_are_not_experiments(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('jq/smart/01', 'jq/smart/.runner', 'jq/smart/01-coverage', 'jq/other/01'):
                (root / name).mkdir(parents=True)
            self.assertEqual(discover_runs(root), [root / 'jq/smart/01'])
