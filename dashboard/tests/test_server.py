"""Exercise real HTTP responses from the standard-library server."""
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from dashboard.server import Handler, discover_runs

FIXTURE = Path(__file__).resolve().parents[2] / 'eval/fixtures/results/jq/smart/01'


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, runs=[FIXTURE, FIXTURE/'missing']))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_snapshot_api_and_unavailable_run(self):
        with urlopen(self.url+'/api/runs') as response:
            payload = json.load(response)
        self.assertEqual(payload['runs'][0]['metrics']['tokens']['total'], 24566)
        self.assertIsNone(payload['runs'][1]['metrics'])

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
