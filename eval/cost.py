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
from eval.pricing import policy_info
from eval.imports import configuration, import_summary
from eval.method_analysis import analyze_methods
from eval.metrics import verify_timeouts, MODEL, PRICE_DATE, PRICES, summarize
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
    log = verify_timeouts(log, path.parent.parent if path.parent.name == 'agent' else None, meta)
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
            auxiliary['recorded_subtotal'] = None
            auxiliary['cost_usd'] = None
            auxiliary['normalized_cost_usd'] = None
            auxiliary['cost_per_solved_usd'] = None
            auxiliary['cost_reason'] = 'Full-log validation/pricing unavailable; filtering cannot repair it.'
    root = path.parent.parent if path.parent.name == 'agent' else None
    inventory = import_summary(root, metrics, log.state == 'ok' and not errors and
                               all(not meta.get('run_id') or r['run_id'] == meta['run_id'] for r in log.records),
                               log if configuration(meta)['m5_enabled'] else None)
    return {'pricing': policy_info(), 'imports': inventory, 'configuration': configuration(meta),
            'auxiliary_exclusion': {'threshold_sec': exclude_first_sec, 'basis': 'elapsed_sec at call end >= threshold; not call start', 'metrics': auxiliary},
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
    print('Policies: project_5m and normalized (only cache writes change from $2.50 to $2.00 per million).')
    inventory = report['imports']
    subtotal = m.get('recorded_subtotal')
    if m.get('confirmed_timeouts'):
        print('Confirmed zero-token timeouts included in C3:', m['confirmed_timeouts'])
        print('Sensitivity only (same-run non-error component medians):', json.dumps(m['timeout_sensitivity']))
    if subtotal:
        print(f"Recorded-token subtotal: ${subtotal['usd']:.6f} ({subtotal['zero_token_alias_errors']} zero-token aliases)")
        print(subtotal['note'])
    if inventory.get('linked'):
        print('Final queue evidence (separate from P3): ' + json.dumps(inventory['linked']))
    if inventory.get('link_warning'):
        print(inventory['link_warning'])
    fields = [
        ('Normalized C1 (USD)', m.get('normalized_cost_usd'), True),
        ('Direct sync:agent imports', inventory['agent_imports'], False),
        ('Imports per call (not success rate)', inventory['imports_per_call'], False),
        ('Project C1 per import (USD)', inventory['usd_per_import'], True),
        ('Exact successes', inventory['exact_successes'], False),
        ('Incidental successes', inventory['incidental_successes'], False),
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


def print_usage_report(usage):
    print('Supplementary usage: ' + usage['state'] + '; readable records only')
    for run in usage['runs']:
        print('Run: ' + run['run_id'])
        for r in run['roadblocks']:
            print(f"  {r['roadblock']}: calls={r['calls']}, input={r['tokens']['input']}, "
                  f"output={r['tokens']['output']}, total={r['tokens']['total']}, "
                  f"API cost={format_value(r['cost_usd'], True)}, recorded_solved={r['recorded_solved']}")
        for name in ('top_5', 'top_10', 'top_10_percent', 'top_20_percent'):
            item = run['concentration'][name]
            print(f"  {name}: {item['count']} roadblocks, token share={format_value(item['token_share'])}")
        for label, item in run['roadblock_outcomes'].items():
            print(f"  Roadblock outcome {label}: tokens={item['tokens']['total']}, API cost={format_value(item['cost_usd'], True)}")
        print(f"  Error-call subset (overlaps outcomes): API cost={format_value(run['error_calls']['cost_usd'], True)}")
        print(f"  Unpriced readable calls={run['unpriced_calls']}, tokens={run['unpriced_tokens']}")
        for label, item in run['levels'].items():
            print(f"  Context {label}: calls={item['calls']}, input={item['tokens']['input']}, "
                  f"output={item['tokens']['output']}, API cost={format_value(item['cost_usd'], True)}")
    print('Rejected record count: ' + str(usage['rejected_records']))
    for run_id, diagnostic in usage['rejected_missing_context_calls_by_run'].items():
        print(f"  Rejected calls missing only context for {run_id}: {json.dumps(diagnostic)}")
    for note in usage['limitations']:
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
        print_usage_report(report["method_analysis"]["usage"])
        print("Supplementary method analysis: " + json.dumps({k:v for k,v in report["method_analysis"].items() if k != "usage"}))
        if args.exclude_first_sec is not None:
            print("Supplementary exclusion (official full result unchanged): " + json.dumps(report["auxiliary_exclusion"]))
    return 0 if report['valid'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
