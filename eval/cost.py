#!/usr/bin/env python3
"""Report C1-C6 from the shared metrics implementation without editing inputs."""
import argparse
import json
import math
from dataclasses import replace
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.log_reader import read_log
from eval.method_analysis import analyze_methods
from eval.metrics import MODEL, PRICE_DATE, PRICES, summarize
from eval.run_data import execution_status, read_object, time_value


def load_context(log_path, explicit_meta=None):
    """Only completed, associated run metadata establishes an elapsed duration."""
    candidate = explicit_meta
    if candidate is None and log_path.parent.name == 'agent':
        nearby = log_path.parent.parent / 'run_meta.json'
        if nearby.exists():
            candidate = nearby
    if candidate is None:
        return {}, None, [], ['Duration unavailable: no associated run_meta.json.']
    errors, notes = [], []
    meta = read_object(Path(candidate), errors)
    for key in ('run_id', 'model'):
        value = meta.get(key)
        if (key == 'run_id' or value is not None) and (
                not isinstance(value, str) or not value):
            errors.append(f'run_meta.json: {key} must be a non-empty string')
            meta[key] = None
    start, end = time_value(meta.get('start_ts')), time_value(meta.get('end_ts'))
    duration = None
    if not errors and start is not None and end is not None and end > start:
        duration = end - start
    else:
        notes.append('Duration unavailable: valid completed start_ts/end_ts required; '
                     'planned duration and last log time are not elapsed run time.')
    state, _ = execution_status(Path(candidate).parent, meta, notes)
    if state != 'completed':
        duration = None
        notes.append('C5 unavailable: execution is not confirmed complete. C1 describes recorded calls only.')
    return meta, duration, errors, notes


def analyze(log_path, meta_path=None, exclude_first_sec=None):
    """Keep valid record counts visible, but never price an invalid input."""
    path = Path(log_path)
    log = read_log(path)
    meta, duration, errors, notes = load_context(path, meta_path)
    metrics = summarize(replace(log, state='partial') if errors else log,
                        meta.get('run_id'), meta.get('model'), duration)
    diagnostics = [*log.warnings, *errors]
    if metrics and metrics['cost_reason']:
        diagnostics.append(metrics['cost_reason'])
    if errors:
        diagnostics.append('Metadata could not be validated; monetary metrics suppressed.')
    if metrics and metrics['cost_usd'] is None:
        duration = None
    auxiliary = None
    if exclude_first_sec is not None:
        if not math.isfinite(exclude_first_sec) or exclude_first_sec < 0:
            raise ValueError('exclude-first-sec must be finite and nonnegative')
        filtered = replace(log, records=[r for r in log.records if r['elapsed_sec'] >= exclude_first_sec])
        auxiliary = summarize(filtered, meta.get('run_id'), meta.get('model'))
        if auxiliary and (not metrics or metrics['cost_usd'] is None):
            auxiliary['cost_usd'] = None
            auxiliary['cost_per_solved_usd'] = None
            auxiliary['cost_reason'] = 'Full-log validation/pricing unavailable; filtering cannot repair it.'
    return {'auxiliary_exclusion': {'threshold_sec': exclude_first_sec, 'basis': 'elapsed_sec at call end >= threshold; not call start', 'metrics': auxiliary},
            'method_analysis': analyze_methods(log, duration, bool(metrics and metrics['cost_usd'] is not None)), 'metrics': metrics, 'duration_sec': duration, 'diagnostics': diagnostics,
            'notes': notes, 'valid': log.state == 'ok' and not errors
            and metrics is not None and metrics['cost_usd'] is not None}


def format_value(value, currency=False):
    if value is None:
        return 'No data'
    if type(value) is int and not currency:
        return f'{value:,}'
    return f'${value:.6f}' if currency else f'{value:,.6f}'.rstrip('0').rstrip('.')


def print_report(report):
    m = report['metrics'] or {}
    tokens, results = m.get('tokens', {}), m.get('results', {})
    print('Status: ' + ('VALID' if report['valid'] else 'INVALID (not a complete cost result)'))
    print(f'Price basis: {MODEL}; {PRICE_DATE}; USD per million tokens')
    print('Rates: ' + ', '.join(f'{key}={value}' for key, value in PRICES.items()))
    fields = [
        ('Log records (readable)', m.get('records'), False),
        ('C3 LLM calls', m.get('calls'), False),
        ('Solved calls', results.get('solved'), False),
        ('Unsolved calls', results.get('unsolved'), False),
        ('Error calls', results.get('error'), False),
        ('Skip', m.get('skip'), False), ('Defer', m.get('defer'), False),
        ('Dictionary attempts', m.get('dictionary', {}).get('attempts'), False),
        ('Input tokens (including cache)', tokens.get('input'), False),
        ('C2 Uncached input tokens', tokens.get('uncached'), False),
        ('C2 Cache write tokens', tokens.get('cache_write'), False),
        ('C2 Cache read tokens', tokens.get('cache_read'), False),
        ('C2 Output tokens', tokens.get('output'), False),
        ('Total tokens', tokens.get('total'), False),
        ('C4 Average tokens per call', m.get('average_tokens_per_call'), False),
        ('C1 API equivalent cost (USD)', m.get('cost_usd'), True),
        ('P3 Unique solved roadblocks', m.get('solved_roadblocks'), False),
        ('C6 Cost per solved roadblock (USD)', m.get('cost_per_solved_usd'), True),
        ('Tokens per solved roadblock', m.get('tokens_per_solved'), False),
        ('Confirmed duration (seconds)', report['duration_sec'], False),
        ('C5 API equivalent cost per hour (USD)', m.get('cost_per_hour_usd'), True),
    ]
    for label, value, currency in fields:
        print(f'{label}: {format_value(value, currency)}')
    print('C3 Calls by roadblock:')
    for roadblock, values in sorted(m.get('roadblocks', {}).items()):
        print(f'  {roadblock}: {values["calls"]}')
    if not m.get('roadblocks'):
        print('  No recorded LLM calls' if m else '  No data')
    for note in report['notes']:
        print(note)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, help='Path to llm_calls.jsonl')
    parser.add_argument('--run-meta', type=Path,
                        help='Optional explicit run_meta.json for a standalone log')
    parser.add_argument("--exclude-first-sec", type=float)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.exclude_first_sec is not None and (not math.isfinite(args.exclude_first_sec) or args.exclude_first_sec < 0):
        parser.error("exclude-first-sec must be finite and nonnegative")
    report = analyze(args.log, args.run_meta, args.exclude_first_sec)
    for diagnostic in report['diagnostics']:
        print(diagnostic, file=sys.stderr)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        print_report(report)
        print("Supplementary method analysis: " + json.dumps(report["method_analysis"]))
        if args.exclude_first_sec is not None:
            print("Supplementary exclusion (official full result unchanged): " + json.dumps(report["auxiliary_exclusion"]))
    return 0 if report['valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
