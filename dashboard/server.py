#!/usr/bin/env python3
"""Serve the B3 dashboard and read-only experiment snapshots with the stdlib."""
import argparse
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.run_data import read_run
from eval.stats import analyze

STATIC = Path(__file__).resolve().parent / 'static'
ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css'), '/favicon.svg': ('favicon.svg', 'image/svg+xml')}


def discover_runs(root):
    return sorted(path for path in root.glob('*/*/*') if path.is_dir()
                  and (path.name.isdigit() or (not path.name.startswith('.') and
                       not path.name.endswith('-coverage') and (path / 'run_meta.json').is_file()))
                  and path.parent.name in ('afl', 'hyllfuzz', 'smart'))


def comparisons(runs, reports):
    # B6 keeps synthetic and real cohorts separate even when both are visible.
    associations = {root: reports[str(root)].parent for root in runs if str(root) in reports}
    report = analyze(runs, associations, demo=True)
    return {'cohorts': [run.get('cohort') for run in report['runs']],
            'pairs': [{'cohort': p['cohort'], 'first': p['first'], 'second': p['second'],
                       'relative': p['relative_means']} for p in report['comparisons'] if p['goals']]}


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, runs, reports=None, **kwargs):
        self.runs = runs
        self.reports = reports or {}
        super().__init__(*args, **kwargs)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == '/api/runs':
            snapshots = []
            for root in self.runs:
                snapshot = read_run(root, self.reports.get(str(root)))
                snapshot['key'] = str(len(snapshots))
                snapshot['label'] = snapshot['meta'].get('run_id') or root.name
                snapshots.append(snapshot)
            body = json.dumps({'runs': snapshots}, allow_nan=False).encode()
            mime = 'application/json'
        elif route == '/api/comparisons':
            body = json.dumps(comparisons(self.runs, self.reports), allow_nan=False).encode()
            mime = 'application/json'
        elif route in ASSETS:
            filename, mime = ASSETS[route]
            body = (STATIC / filename).read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='*', type=Path, help='One or more experiment output directories')
    parser.add_argument('--results-root', type=Path, help='Discover target/fuzzer/rep directories')
    parser.add_argument('--gcov-report', action='append', default=[], metavar='RUN_DIR=FILE',
                        help='Associate an existing gcovr --json-summary report with an explicit run directory')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=3000)
    args = parser.parse_args()
    roots = args.runs
    if args.results_root:
        roots += discover_runs(args.results_root)
    roots = list(dict.fromkeys(path.resolve() for path in roots))
    if not roots:
        parser.error('specify at least one output directory or a populated --results-root')
    reports = {}
    for entry in args.gcov_report:
        directory, sep, filename = entry.partition('=')
        if not sep or Path(directory).resolve() not in roots or not filename:
            parser.error('--gcov-report requires RUN_DIR=FILE for a selected run')
        reports[str(Path(directory).resolve())] = Path(filename).resolve()
    server = ThreadingHTTPServer((args.host, args.port), partial(Handler, runs=roots, reports=reports))
    print(f'Dashboard listening on http://{args.host}:{server.server_port} ({len(roots)} runs)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
