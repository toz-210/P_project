#!/usr/bin/env python3
"""B6: read-only repeated-run statistics and standalone evaluation SVGs."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from decimal import Decimal, InvalidOperation
from html import escape
from itertools import combinations
from dataclasses import replace
import json
import math
import re
from pathlib import Path
from statistics import mean, median, variance, stdev, quantiles
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.log_reader import number, read_log, timestamp
from eval.metrics import verify_timeouts, PRICE_DATE, summarize
from eval.pricing import policy_info
from eval.imports import configuration, import_summary, named_m5_rep
from eval.run_data import check_measurement_origin, read_object, synthetic_run, time_value

FUZZERS = ('afl', 'hyllfuzz', 'smart')
METHODS = ('m1', 'm2', 'm3', 'm4', 'm5')
CONDITIONS = ('target', 'duration_sec', 'seed_dir', 'commit', 'machine', 'cores', 'base_fuzzer')
COSTS = ('C1_usd', 'normalized_C1_usd')
METRICS = (*COSTS, 'agent_imports', 'imports_per_call', 'usd_per_import',
           'solved_calls', 'unsolved_calls', 'error_calls', 'C2_uncached', 'C2_cache_write', 'C2_cache_read', 'C2_output',
           'total_tokens', 'C3_calls', 'C4_tokens_per_call', 'C5_usd_per_hour',
           'C6_usd_per_solved', 'P3_solved', 'P1_branches', 'call_error_rate', 'wait_fraction')
MAX_PERMUTATIONS = 200000
MUJS_FIRST = 'f1f5e0a7708b907224e6152f300aab1f407164ad'
SIZE_CAP = '750b86174e163babc191083ae4861d0a8c878e9a'


def describe(values, extended=False):
    extra = {'standard_deviation': stdev(values) if len(values) > 1 else None,
             'iqr': quantiles(values, method='inclusive')[2] - quantiles(values, method='inclusive')[0] if len(values) > 1 else None} if extended else {}
    return {**extra, 'n': len(values), 'mean': mean(values) if values else None,
            'median': median(values) if values else None,
            'sample_variance': variance(values) if len(values) > 1 else None,
            'min': min(values) if values else None, 'max': max(values) if values else None}


def mann_whitney(first, second, higher_is_better=True, exact_limit=MAX_PERMUTATIONS):
    """Exact label permutations of doubled midranks, then tie-corrected normal U."""
    n, m = len(first), len(second)
    result = {'n_first': n, 'n_second': m, 'u_first': None, 'p_two_sided': None,
              'a12': None, 'method': None, 'favors': None,
              'a12_direction': 'P(first > second) + 0.5 * P(tie)',
              'higher_is_better': higher_is_better}
    if min(n, m) < 2:
        return dict(result, reason='At least two valid repetitions per group are required.')
    pooled = first + second
    if not all(number(value) for value in pooled):
        raise ValueError('statistics require finite nonnegative observations')
    ordered = sorted(range(n + m), key=pooled.__getitem__)
    ranks = [0] * (n + m)
    ties, i = [], 0
    while i < len(ordered):
        j = i + 1
        while j < len(ordered) and pooled[ordered[i]] == pooled[ordered[j]]:
            j += 1
        for index in ordered[i:j]:
            ranks[index] = i + 1 + j  # Twice the average of 1-based ranks.
        ties.append(j - i)
        i = j
    u2 = sum(ranks[:n]) - n * (n + 1)
    u = u2 / 2
    a12 = u / (n * m)
    total = math.comb(n + m, n)
    if total <= exact_limit:
        distance = abs(u2 - n * m)
        extreme = sum(abs(sum(ranks[i] for i in chosen) - n * (n + 1) - n * m) >= distance
                      for chosen in combinations(range(n + m), n))
        p, method = extreme / total, 'exact_label_permutation_absolute_U_distance'
    else:
        count = n + m
        var_u = n * m / 12 * (count + 1 - sum(t ** 3 - t for t in ties) / (count * (count - 1)))
        z = max(0, abs(u - n * m / 2) - 0.5) / math.sqrt(var_u) if var_u > 0 else 0
        p, method = math.erfc(z / math.sqrt(2)), 'normal_tie_corrected_continuity_0.5'
    favors = 'tie' if a12 == 0.5 else ('first' if (a12 > 0.5) == higher_is_better else 'second')
    return dict(result, u_first=u, p_two_sided=p, a12=a12, method=method, favors=favors,
                permutations=total if total <= exact_limit else None)


def assess(smart, baseline, metric, compatible=True):
    result = {'status': 'undetermined', 'n_smart': len(smart), 'n_hyllfuzz': len(baseline),
              'ratio': None, 'threshold': 0.70 if metric in COSTS else 0.95}
    if not compatible:
        return dict(result, reason='Incompatible model or coverage measurement conditions.')
    if min(len(smart), len(baseline)) < 2:
        return dict(result, reason='Fewer than two valid repetitions per group.')
    s = sum(Decimal(str(v)) for v in smart) / len(smart)
    b = sum(Decimal(str(v)) for v in baseline) / len(baseline)
    if b <= 0:
        return dict(result, reason='Baseline mean is zero; a relative target is undefined.')
    ratio = s / b
    met = ratio <= Decimal('0.70') if metric in COSTS else ratio >= Decimal('0.95')
    return dict(result, status='met' if met else 'not_met', ratio=float(ratio),
                reason='Descriptive mean-ratio criterion; not an equivalence or noninferiority test.')


def relative_summary(first, baseline, compatible=True):
    """Descriptive ratios of independent-run means, not an equivalence test."""
    result = {'n_first': len(first), 'n_baseline': len(baseline), 'ratio': None,
              'reduction_percent': None, 'retention_percent': None}
    if not compatible or min(len(first), len(baseline)) < 2:
        return dict(result, reason='Comparable groups with at least two valid runs each required.')
    b = mean(baseline)
    if b <= 0:
        return dict(result, reason='Positive baseline mean required; zero baseline is not a saving.')
    ratio = mean(first) / b
    return dict(result, ratio=ratio, reduction_percent=100 * (1 - ratio),
                retention_percent=100 * ratio)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def obj(path):
    errors = []
    value = read_object(path, errors)
    require(not errors, '; '.join(errors))
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def b4_data(folder, run):
    manifest = obj(folder / 'measurement.json')
    meta = run['meta']
    require(manifest.get('status') == 'complete' and not manifest.get('errors'), 'B4 measurement is not complete')
    require(manifest.get('run_id') == meta['run_id'], 'B4 run_id mismatch')
    require(time_value(manifest.get('start_ts')) == run['start'], 'B4 start_ts mismatch')
    final = obj(folder / 'gcovr-summary.json')
    covered, total = final.get('branch_covered'), final.get('branch_total')
    require(isinstance(final.get('gcovr/summary_format_version'), str) and final['gcovr/summary_format_version'] and type(covered) is int
            and type(total) is int and 0 <= covered <= total and total > 0, 'Invalid gcovr summary counts')
    check_measurement_origin(manifest, total, Path(run['path']))
    require(number(final.get('branch_percent')) and abs(final['branch_percent'] - 100 * covered / total) <= .11,
            'Invalid gcovr summary percentage')
    curve, rows = [], []
    with (folder / 'coverage.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            elapsed = Decimal(row['elapsed_sec'])
            c, t, n, accepted = (int(row[k]) for k in ('branch_covered', 'branch_total', 'seeds_processed', 'seeds_with_data'))
            require(elapsed.is_finite() and 0 <= elapsed <= Decimal(str(run['duration'])), 'B4 sample outside run duration')
            require(row['reliable'] == 'true' and row['is_final'] in ('true', 'false'), 'Unreliable B4 CSV row')
            require(0 <= c <= t and t == total and n > 0 and accepted == n, 'Invalid B4 cumulative counts')
            pct = float(row['branch_percent'])
            require(math.isfinite(pct) and abs(pct - 100 * c / t) < 1e-6, 'B4 CSV percentage mismatch')
            if rows:
                require(elapsed > rows[-1][0] and c >= rows[-1][1] and n > rows[-1][2], 'B4 time/counts are not cumulative')
                require(rows[-1][3] == 'false', 'B4 final row is not last')
            rows.append((elapsed, c, n, row['is_final']))
            curve.append([float(elapsed), c])
    require(rows and rows[-1][3] == 'true' and rows[-1][1] == covered, 'B4 final CSV/JSON mismatch')
    seeds = manifest.get('seeds')
    require(isinstance(seeds, list) and len(seeds) == rows[-1][2]
            and all(isinstance(s, dict) and s.get('accepted') is True for s in seeds), 'B4 seed diagnostics are incomplete')
    signature = {k: manifest.get(k) for k in ('binary_sha256', 'gcno_sha256', 'tool_versions', 'target_args', 'interval_sec')}
    require(all(value is not None for value in signature.values()), 'B4 measurement provenance missing')
    signature.update({k: manifest.get(k) for k in ('source_revision', 'timeout_sec', 'gcovr_timeout_sec')})
    signature['final_only'] = manifest.get('final_only', False)
    signature['branch_total'] = total
    require(type(signature['final_only']) is bool, 'Invalid B4 final-only flag')
    if signature['final_only']:
        require(len(rows) == 1, 'Final-only B4 must have exactly one checkpoint')
    # A terminal checkpoint is evidence for P1 only, never a sampled time series.
    return curve if len(curve) > 1 else [], covered, signature


def cumulative_cost(log, meta, duration):
    """Delegate every call's pricing to B2; no rates/formula duplicated here."""
    start = timestamp(meta['start_ts'])
    points, accumulated = [[0.0, 0.0]], Decimal(0)
    for row in log.records:
        if row['decision'] != 'call':
            continue
        elapsed = timestamp(row['ts']) - start
        require(0 <= elapsed <= duration, 'Call ts outside completed run; cumulative cost is unavailable')
        value = summarize(replace(log, records=[row]), meta['run_id'], meta['model'])['cost_usd']
        require(value is not None, 'B2 could not price a call')
        accumulated += Decimal(str(value))
        points.append([elapsed, float(accumulated)])
    return points


def load_run(path, coverage_path=None, demo=False, duration_tolerance_sec=None, final_study=False):
    run = {'path': str(path), 'meta': {}, 'group': 'invalid', 'conditions': None,
           'values': dict.fromkeys(METRICS), 'time_curve': [], 'cost_events': None,
           'coverage_signature': None, 'errors': [], 'cost_errors': [], 'coverage_errors': [], 'warnings': []}
    try:
        meta = run['meta'] = obj(path / 'run_meta.json')
        for field in ('run_id', 'target', 'fuzzer', 'commit', 'seed_dir', 'machine', 'base_fuzzer'):
            require(isinstance(meta.get(field), str) and bool(meta[field]), f'Metadata missing {field}')
        require(not meta['commit'].endswith('-dirty'), 'Producer recorded dirty tracked files')
        named = named_m5_rep(path, meta)
        if named:
            run['evaluated_rep'] = named
            run['warnings'].append(f'M5 repetition {named} inferred from matching folder and run ID. Original rep is null.')
        else:
            require(path.name.isdigit() and int(path.name) > 0, 'Preliminary/noncanonical run: metadata retained, excluded from official statistics')
            require(meta['fuzzer'] in FUZZERS and type(meta.get('rep')) is int and meta['rep'] > 0, 'Invalid fuzzer/rep')
            if path.parent.name in FUZZERS:
                require(path.parent.name == meta['fuzzer'] and path.parent.parent.name == meta['target']
                        and int(path.name) == meta['rep'], 'Metadata/path identity mismatch')
        require(number(meta.get('duration_sec')) and meta['duration_sec'] > 0
                and type(meta.get('cores')) is int and meta['cores'] > 0, 'Invalid duration/cores')
        start, end = time_value(meta.get('start_ts')), time_value(meta.get('end_ts'))
        require(start is not None and end is not None and end > start, 'Completed start/end timestamps required')
        run['start'], run['duration'] = start, end - start
        require(run['duration'] >= meta['duration_sec'], 'Run ended before requested duration')
        methods = meta.get('methods')
        require(isinstance(methods, dict) and all(type(methods.get(m)) is bool for m in METHODS[:4]), 'Invalid methods metadata')
        require(type(methods.get('m5', False)) is bool and not set(methods) - set(METHODS), 'Unknown/invalid method keys')
        active = [m for m in METHODS if methods.get(m, False)]
        run['configuration'] = configuration(meta)
        if final_study:
            require(meta['target'] in ('jq', 'mujs', 'calc') and meta['duration_sec'] == 14400,
                    'Outside final study target or planned duration')
            require(1 <= (named or meta['rep']) <= 5, 'Outside final study repetition range')
            if meta['target'] == 'calc':
                require(path.name == '01', 'Only calc case study run 01 is eligible')
            require(meta['run_id'] == f"{meta['target']}-{meta['fuzzer']}-{path.name}",
                    'Final study run ID does not match directory')
            require(meta['fuzzer'] != 'smart' or run['configuration']['m5_only'],
                    'Outside final study: expected M5 alone')
        if 'exit_code' in meta:
            require(type(meta['exit_code']) is int and meta['exit_code'] == 0, 'Invalid or nonzero reported exit')
        require(meta['fuzzer'] == 'smart' or not active, 'Baseline run has Smart methods enabled')
        if meta['fuzzer'] != 'afl':
            require(isinstance(meta.get('model'), str) and bool(meta['model']), 'Missing LLM model')
        else:
            require(meta.get('model') is None, 'AFL metadata unexpectedly declares an LLM model')
        run['group'] = meta['fuzzer'] + (f"[{','.join(active) or 'none'}]" if meta['fuzzer'] == 'smart' else '')
        if meta['fuzzer'] != 'afl':
            run['group'] += f" / {meta['model']}"
        run['conditions'] = {key: meta[key] for key in CONDITIONS}
        run['conditions']['runner_parameters'] = {}
        run['conditions']['actual_duration_sec'] = run['duration']
        if duration_tolerance_sec is not None:
            require(number(duration_tolerance_sec), 'Duration tolerance must be finite and nonnegative')
            require(abs(run['duration'] - meta['duration_sec']) <= duration_tolerance_sec, 'Actual duration outside explicit tolerance')
            run['conditions']['actual_duration_sec'] = meta['duration_sec']
            run['warnings'].append('Explicit duration tolerance applied; actual duration remains in run.duration')
        synthetic = synthetic_run(path, meta)
        run['synthetic'] = synthetic
        run['conditions']['synthetic'] = synthetic
        require(not synthetic or demo, 'Synthetic fixture excluded; use --demo for explicitly labeled analysis')
        if synthetic:
            run['warnings'].append('Synthetic data: demonstration only, not experimental evidence')
        status_path = path.parent / '.runner' / f'{path.name}.json'
        if status_path.exists():
            status = obj(status_path)
            if 'command' in status:
                command = status['command']
                require(isinstance(command, list) and len(command) >= 6 and
                        command[2:4] == [meta['fuzzer'], meta['target']] and
                        command[5] == str(meta['duration_sec']), 'B5 launch command mismatch')
                if len(command) > 6:
                    require(len(command) == 8 and command[6] == '--methods' and isinstance(command[7], str)
                            and sorted(command[7].split(',')) == active, 'B5 method arguments mismatch')
            provenance = status.get('reproducibility', {})
            require(isinstance(provenance, dict), 'Invalid B5 reproducibility metadata')
            params = provenance.get('explicit_parameters', {})
            require(isinstance(params, dict) and all(v is None or isinstance(v, str) for v in params.values()),
                    'Invalid B5 parameter metadata')
            run['configuration'] = configuration(meta, provenance)
            require(provenance.get('commit') in (None, meta['commit']), 'B5 commit mismatch')
            dirty = provenance.get('tracked_worktree_dirty')
            require(dirty is None or dirty is False, 'Dirty or invalid tracked producer tree')
            source = provenance.get('source_sha256')
            require(source is None or isinstance(source, dict), 'Invalid script digests')
            if source:
                require(all(isinstance(v, str) and v for v in source.values()), 'Invalid script digest')
                run['conditions']['script_hashes'] = source
            if not source or not provenance.get('commit') or provenance.get('tracked_worktree_dirty') is not False:
                run['warnings'].append('Incomplete script or worktree provenance')
            run['conditions']['runner_parameters'] = {k: v for k, v in params.items() if v is not None}
            require(status.get('status') == 'succeeded' and type(status.get('exit_code')) is int
                    and status['exit_code'] == 0 and type(status.get('launcher_exit_code')) is int
                    and status['launcher_exit_code'] == 0 and type(status.get('rep')) is int
                    and status.get('rep') == (named or meta['rep']) and time_value(status.get('ended_at')) is not None,
                    'B5 run failed, unfinished or mismatched')
        else:
            run['warnings'].append('B5 sidecar absent; completion is based on run_meta.json')
        log = read_log(path / 'agent' / 'llm_calls.jsonl')
        require(not log.records or {r['run_id'] for r in log.records} == {meta['run_id']}, 'Mixed/mismatched logged run IDs')
        require(sum(r['wait_sec'] for r in log.records if r['decision'] == 'call') / run['duration'] <= .05,
                'Wait time exceeds 5%: invalid experiment under evaluation section 8')
        log = verify_timeouts(log, path, meta)
        models = {r['model'] for r in log.records if r['decision'] == 'call'
                  and (r['run_id'], r['ts']) not in log.confirmed_timeouts}
        metrics = summarize(log, meta['run_id'], meta.get('model'), run['duration'])
        if metrics and metrics['recorded_subtotal']:
            run['recorded_subtotal'] = metrics['recorded_subtotal']
            run['warnings'].append(metrics['recorded_subtotal']['note'])
        require(len(models) <= 1 and (not models or models == {meta.get('model')}), 'Mixed/mismatched logged models: invalid experiment')
        inventory = run['imports'] = import_summary(path, metrics, log.state == 'ok', log if run['configuration']['m5_enabled'] else None)
        for field in ('inventory_warning', 'link_warning'):
            if inventory.get(field):
                run['warnings'].append(inventory[field])
        run['values']['agent_imports'] = inventory['agent_imports']
        if meta['fuzzer'] == 'afl':
            require(not inventory['agent_imports'], 'Unexpected agent imports in AFL run')
            require(log.state in ('missing', 'empty'), 'Unexpected LLM/agent data in AFL run')
            run['values'].update(C1_usd=0.0, normalized_C1_usd=0.0, C2_uncached=0, C2_cache_write=0, C2_cache_read=0,
                                 C2_output=0, total_tokens=0, C3_calls=0, C5_usd_per_hour=0.0, wait_fraction=0.0)
            run['cost_events'] = [[0.0, 0.0]]
        else:
            if log.state != 'ok' or not metrics or metrics['cost_usd'] is None:
                run['cost_errors'] += log.warnings + [metrics['cost_reason'] if metrics else 'B2 metrics unavailable']
            else:
                require(metrics['wait_sec'] / run['duration'] <= .05, 'Wait time exceeds 5%: invalid experiment under evaluation section 8')
                if metrics['confirmed_timeouts']:
                    run['timeout_sensitivity'] = metrics['timeout_sensitivity']
                    run['warnings'].append(f"{metrics['confirmed_timeouts']} confirmed timeout(s) included at recorded zero usage")
                tokens = metrics['tokens']
                run['values'].update(C1_usd=metrics['cost_usd'], normalized_C1_usd=metrics['normalized_cost_usd'],
                    imports_per_call=inventory['imports_per_call'], usd_per_import=inventory['usd_per_import'],
                    solved_calls=metrics['results']['solved'], unsolved_calls=metrics['results']['unsolved'],
                    error_calls=metrics['results']['error'], C2_uncached=tokens['uncached'],
                    C2_cache_write=tokens['cache_write'], C2_cache_read=tokens['cache_read'], C2_output=tokens['output'],
                    total_tokens=tokens['total'], C3_calls=metrics['calls'], C4_tokens_per_call=metrics['average_tokens_per_call'],
                    C5_usd_per_hour=metrics['cost_per_hour_usd'], C6_usd_per_solved=metrics['cost_per_solved_usd'],
                    P3_solved=metrics['solved_roadblocks'], wait_fraction=metrics['wait_sec'] / run['duration'],
                    call_error_rate=metrics['results']['error'] / metrics['calls'] if metrics['calls'] else None)
                try:
                    run['cost_events'] = cumulative_cost(log, meta, run['duration'])
                except ValueError as exc:
                    run['warnings'].append(str(exc))
        try:
            folder = coverage_path or path.with_name(path.name + '-coverage')
            curve, final, signature = b4_data(folder, run)
            if not signature['source_revision']:
                run['warnings'].append('Source revision absent from B4 report. Verify the instrumented build externally.')
            run.update(time_curve=curve, coverage_signature=signature, coverage_path=str(folder))
            run['values']['P1_branches'] = final
        except (OSError, ValueError, KeyError, TypeError, InvalidOperation) as exc:
            run['coverage_errors'].append(str(exc))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        run['errors'].append(str(exc))
        run['values'] = dict.fromkeys(METRICS)
        run['time_curve'], run['cost_events'] = [], None
    return run


def step_value(points, x):
    index = bisect_right([p[0] for p in points], x) - 1
    return points[index][1] if index >= 0 else None


def mean_curve(curves):
    """Fixed membership, right-continuous steps, intersection of time supports."""
    if not curves or any(not c for c in curves):
        return []
    lo, hi = max(c[0][0] for c in curves), min(c[-1][0] for c in curves)
    if lo > hi:
        return []
    times = sorted({lo, hi} | {p[0] for c in curves for p in c if lo <= p[0] <= hi})
    return [[t, mean(step_value(c, t) for c in curves)] for t in times]


def cost_curve(run):
    coverage, events = run['time_curve'], run['cost_events']
    if not coverage or events is None or run['values']['C1_usd'] is None:
        return []
    if run['meta']['fuzzer'] == 'afl':
        return [[0.0, coverage[-1][1]]]
    times = sorted({p[0] for p in coverage} | {p[0] for p in events if coverage[0][0] <= p[0] <= coverage[-1][0]})
    points = [[step_value(events, t), step_value(coverage, t)] for t in times]
    terminal = [run['values']['C1_usd'], coverage[-1][1]]
    if points[-1] != terminal:
        points.append(terminal)
    return points


def discover(roots):
    paths = set()
    for root in roots:
        require(root.is_dir(), f'Results directory does not exist: {root}')
        if (root / 'run_meta.json').exists():
            paths.add(root.resolve())
            continue
        for target in sorted(root.iterdir()):
            if not target.is_dir():
                continue
            for fuzzer in FUZZERS:
                group = target / fuzzer
                if group.is_dir():
                    paths.update(p.resolve() for p in group.iterdir() if p.is_dir() and (
                        p.name.isdigit() or re.fullmatch(r'm5_[0-9]{2}', p.name)
                        or (p / 'run_meta.json').is_file()))
    return sorted(paths)


# Only the archived series named in the 2026-12-15 decision is interchangeable.
# The review file is opt-in. It cannot authorize an arbitrary list of hashes.
AFL_FIRST = '4a91fb76c3bbe8c87eb940467fad534454ab3fd5'
AFL_LATER = '2ad51b252bce38cb0baecb649026c753cfeb04e0'
BASELINES = {'mujs': '3e539c495e72e915bbe5559a0f56cbcc098ec5bd',
             'jq': '9c8e3e842819bb2501a9483cbc5be47177ade607'}


def study_commit(target, fuzzer, rep):
    if fuzzer == 'afl':
        return AFL_LATER if target == 'mujs' and rep >= 4 else AFL_FIRST
    if fuzzer == 'hyllfuzz':
        return BASELINES[target]
    if fuzzer == 'smart':
        return MUJS_FIRST if target == 'mujs' and rep == 1 else SIZE_CAP


def apply_review(runs, review, final_study=False):
    """Only a supplied target-specific review can group listed clean commits."""
    for target, entry in review.items():
        require(isinstance(entry, dict) and isinstance(entry.get('approval'), str)
                and entry['approval'].strip(), 'Commit review requires an approval reference')
        commits = entry.get('commits')
        require(isinstance(commits, list) and len(commits) >= 2
                and all(isinstance(c, str) and len(c) == 40 and
                        all(ch in '0123456789abcdef' for ch in c) for c in commits)
                and len(commits) == len(set(commits)), 'List distinct full lowercase commit hashes')
        restart = target == 'mujs' and set(commits) == {MUJS_FIRST, SIZE_CAP}
        if final_study:
            if target == 'calc':
                allowed = {MUJS_FIRST, SIZE_CAP}
            else:
                require(target in BASELINES, 'Unreviewed final study target')
                allowed = {study_commit(target, arm, rep)
                           for arm in FUZZERS for rep in range(1, 6)}
            require(restart or set(commits) == allowed, 'Unreviewed final study commit list')
        for run in runs:
            cond = run['conditions']
            if not cond or cond['target'] != target:
                continue
            if cond['commit'] not in commits:
                run['warnings'].append('Commit outside supplied review; exact commit matching retained')
                continue
            if final_study and target != 'calc':
                arm = run['meta']['fuzzer']
                rep = run.get('evaluated_rep') or run['meta']['rep']
                if (restart and not run.get('evaluated_rep')) or cond['commit'] != study_commit(target, arm, rep):
                    run['warnings'].append('Commit review does not cover this arm/repetition')
                    continue
            cond['commit'] = 'reviewed:' + ','.join(sorted(commits))
            run['warnings'].append('Explicit commit comparability review: ' + entry['approval'])


def afl_comparison(groups, by_group):
    """Compare aggregate counts only. B4 summaries carry no branch identities."""
    afl = next((g for g in groups if g['fuzzer'] == 'afl'), None)
    for group in groups:
        if group['fuzzer'] == 'afl':
            continue
        item = group['afl_comparison'] = dict(delta_branches=None, E2=None,
            basis='Difference of mean covered branch counts, not a set difference',
            n_afl=afl['metrics']['P1_branches']['n'] if afl else 0,
            n=group['metrics']['P1_branches']['n'])
        if not (afl and group['coverage_signature'] and
                group['coverage_signature'] == afl['coverage_signature']):
            item['reason'] = 'Missing AFL or incompatible B4 evidence'
            continue
        delta = group['metrics']['P1_branches']['mean'] - afl['metrics']['P1_branches']['mean']
        item['delta_branches'] = delta
        costs = [r['values']['C1_usd'] for r in by_group[group['label']]
                 if r['values']['P1_branches'] is not None]
        if costs and None not in costs and mean(costs) > 0:
            item['E2'] = delta / mean(costs)
        else:
            item['reason'] = 'Matching C1 unavailable or zero'


def analyze(paths, associations=None, demo=False, duration_tolerance_sec=None, final_study=False,
            reviewed_commits=None):
    associations = associations or {}
    runs = [load_run(p, associations.get(p), demo, duration_tolerance_sec, final_study) for p in paths]
    warnings = ['Five repetitions have limited power; a nonsignificant p-value is not evidence of equivalence.',
                'Check source/build revision and legacy replay timeouts manually where absent. M5 and pacing effects cannot be separated.']
    if demo:
        warnings.append('SYNTHETIC / DEMONSTRATION ANALYSIS: not evidence from real jq experiments.')
    if reviewed_commits:
        apply_review(runs, reviewed_commits, final_study)
    grouped = defaultdict(list)
    identities = defaultdict(list)
    for run in runs:
        if 'synthetic' in run:
            # A changed duration, method or commit cannot turn a copy into a new run.
            identities[(run['synthetic'], run['meta']['run_id'])].append(run)
    for duplicate in identities.values():
        if len(duplicate) > 1:
            for run in duplicate:
                run['errors'].append('Duplicate run identity; all copies excluded to avoid pseudoreplication')
                run['values'] = dict.fromkeys(METRICS)
                run['time_curve'], run['cost_events'] = [], None
    condition_values = {key: {canonical(r['conditions'][key]) for r in runs if r['conditions']}
                        for key in (*CONDITIONS, 'actual_duration_sec')}
    for key, values in condition_values.items():
        if len(values) > 1:
            warnings.append(f'Condition mismatch: {key}; separate cohorts, no pooled means or cross-cohort tests.')
    models = {r['meta']['model'] for r in runs if isinstance(r['meta'].get('model'), str)
              and r['meta'].get('fuzzer') in ('hyllfuzz', 'smart')}
    if len(models) > 1:
        warnings.append('Model mismatch: separate model groups; cross-model tests/criteria suppressed.')
    for run in runs:
        if run['conditions'] is not None and not run['errors']:
            grouped[canonical(run['conditions'])].append(run)
    cohorts, comparisons = [], []
    for i, (condition_key, members) in enumerate(sorted(grouped.items()), 1):
        cohort = {'id': f'C{i}', 'conditions': json.loads(condition_key), 'groups': []}
        by_group = defaultdict(list)
        for run in members:
            run['cohort'] = cohort['id']
            by_group[run['group']].append(run)
        for label, samples in sorted(by_group.items()):
            p1_samples = [r for r in samples if r['values']['P1_branches'] is not None]
            signatures = {canonical(r['coverage_signature']) for r in p1_samples}
            if len(signatures) > 1:
                for run in p1_samples:
                    run['coverage_errors'].append('B4 conditions/denominator differ within group; P1 excluded from aggregation')
                    run['values']['P1_branches'], run['time_curve'] = None, []
                p1_samples = []
            stats = {metric: describe([r['values'][metric] for r in samples if r['values'][metric] is not None], extended=True) for metric in METRICS}
            group = {'label': label, 'fuzzer': samples[0]['meta']['fuzzer'], 'model': samples[0]['meta'].get('model'),
                     'repetitions_found': len(samples), 'metrics': stats,
                     'coverage_signature': p1_samples[0]['coverage_signature'] if p1_samples else None,
                     'time_mean': mean_curve([r['time_curve'] for r in p1_samples]),
                     'paired_curve_n': sum(bool(r['time_curve']) and r['cost_events'] is not None and r['values']['C1_usd'] is not None for r in p1_samples),
                     'run_paths': [r['path'] for r in samples]}
            if p1_samples and not group['time_mean']:
                warnings.append(f'{cohort["id"]} {label}: no common observed interval; mean time curve omitted.')
            if any(stats[k]['n'] < 5 for k in ('C1_usd', 'P1_branches')):
                warnings.append(f'{cohort["id"]} {label}: fewer than five valid repetitions for at least one primary metric.')
            cohort['groups'].append(group)
        groups = cohort['groups']
        afl_comparison(groups, by_group)
        pairs = [(a, b) for a in groups for b in groups if
                 (a['fuzzer'] == 'smart' and b['fuzzer'] in ('hyllfuzz', 'afl'))
                 or (a['fuzzer'] == 'hyllfuzz' and b['fuzzer'] == 'afl')]
        if not any(g['fuzzer'] == 'hyllfuzz' for g in groups):
            pairs += [(a, {'label': 'hyllfuzz (missing)', 'fuzzer': 'hyllfuzz',
                           'model': a['model'], 'coverage_signature': None})
                      for a in groups if a['fuzzer'] == 'smart']
        for a, b in pairs:
            comparison = {'cohort': cohort['id'], 'first': a['label'], 'second': b['label'], 'metrics': {}, 'goals': {}, 'relative_means': {}}
            for metric in METRICS:
                first = [r['values'][metric] for r in by_group[a['label']] if r['values'][metric] is not None]
                second = [r['values'][metric] for r in by_group[b['label']] if r['values'][metric] is not None]
                compatible = (a['fuzzer'] == 'afl' or b['fuzzer'] == 'afl' or a['model'] == b['model'])
                if metric == 'P1_branches':
                    compatible = compatible and a['coverage_signature'] is not None and a['coverage_signature'] == b['coverage_signature']
                if metric in (*COSTS, 'total_tokens', 'P1_branches'):
                    comparison['relative_means'][metric] = relative_summary(first, second, compatible)
                comparison['metrics'][metric] = (mann_whitney(first, second, metric in ('P1_branches', 'P3_solved', 'agent_imports', 'imports_per_call', 'solved_calls')) if compatible
                    else {'n_first': len(first), 'n_second': len(second), 'p_two_sided': None, 'a12': None,
                          'reason': 'Incompatible model or B4 measurement conditions'})
                test = comparison['metrics'][metric]
                p = test['p_two_sided']
                test.update(significant_at_005=p < .05 if p is not None else None,
                            incomplete_sample=min(len(first), len(second)) < 5)
                if a['fuzzer'] == 'smart' and b['fuzzer'] == 'hyllfuzz' and metric in (*COSTS, 'P1_branches'):
                    verdict = assess(first, second, metric, compatible)
                    verdict['incomplete_sample'] = test['incomplete_sample']
                    if metric == 'normalized_C1_usd':
                        comparison['normalized_goal'] = verdict
                    else:
                        comparison['goals'][metric] = verdict
                    if metric == 'C1_usd':
                        def scenario(label):
                            return [(r.get('timeout_sensitivity', {}) or {}).get('hypothetical_usd')
                                    if 'timeout_sensitivity' in r else r['values'][metric]
                                    for r in by_group[label] if r['values'][metric] is not None]
                        x, y = scenario(a['label']), scenario(b['label'])
                        if None not in x + y and any('timeout_sensitivity' in r for label in (a['label'], b['label']) for r in by_group[label]):
                            comparison['timeout_sensitivity'] = dict(
                                goal=assess(x, y, metric, compatible), relative=relative_summary(x, y, compatible))
            comparisons.append(comparison)
        cohorts.append(cohort)
    for run in runs:
        run['cost_curve'] = cost_curve(run)
        for field in ('errors', 'cost_errors', 'coverage_errors', 'warnings'):
            warnings.extend(f'{run["path"]} [{field}]: {message}' for message in run[field] if message)
    return {'data_kind': 'demonstration' if demo else 'experimental_archive_unverified', 'price_date': PRICE_DATE,
            'pricing': policy_info(), 'commit_review': reviewed_commits,
            'duration_tolerance_sec': duration_tolerance_sec,
            'policies': {'final_study_filter': final_study, 'planned_repetitions': 5,
                         'alpha_two_sided': 0.05, 'minimum_repetitions_for_comparison': 2, 'exact_permutation_limit': MAX_PERMUTATIONS,
                         'time_mean': 'Right-continuous previous value; common observed interval; fixed membership; no extrapolation.',
                         'cost_curve': 'Estimated by call completion ts, not file order or actual billing time; terminal point uses final C1/P1.',
                         'interpretation': 'Independent unpaired runs; descriptive targets; no multiplicity adjustment; p>0.05 is not equivalence.'},
            'runs': runs, 'cohorts': cohorts, 'comparisons': comparisons, 'warnings': warnings}


def svg_chart(report, kind):
    colors = ('#1767a6', '#007e65', '#8651b5', '#c46b11', '#b33755', '#526477')
    labels = sorted({g['label'] for c in report['cohorts'] for g in c['groups']})
    palette = {label: colors[i % len(colors)] for i, label in enumerate(labels)}
    panels = []
    lookup = {r['path']: r for r in report['runs']}
    for cohort in report['cohorts']:
        by_signature = defaultdict(list)
        for group in cohort['groups']:
            field = 'time_curve' if kind == 'time' else 'cost_curve'
            if group['coverage_signature'] is not None and any(lookup[p][field] for p in group['run_paths']):
                by_signature[canonical(group['coverage_signature'])].append(group)
        for groups in by_signature.values():
            panels.append((cohort, groups))
    width, panel_height = 1200, max(570, 150 + 70 * max((len(g) for _, g in panels), default=1))
    height = 150 + panel_height * max(1, len(panels))
    title = 'Time - branch coverage' if kind == 'time' else 'API equivalent cost - branch coverage'
    x_label = 'Elapsed time (seconds)' if kind == 'time' else 'Cumulative API equivalent cost (USD)'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             f'<title>{title}</title><desc>{escape(report["policies"]["time_mean" if kind == "time" else "cost_curve"])}</desc>',
             '<rect width="100%" height="100%" fill="white"/>',
             '<style>text{font-family:Arial,sans-serif;fill:#1c2c3c}.tick{font-size:14px}.legend{font-size:14px}</style>']
    def text(x, y, value, size=16, extra=''):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" {extra}>{escape(str(value))}</text>')
    text(70, 40, title, 27, 'font-weight="bold"')
    text(70, 70, 'SYNTHETIC DEMONSTRATION - not real experiment results' if report['data_kind'] == 'demonstration'
         else 'Artifact-based comparison - inspect exclusions and experimental conditions', 16)
    text(70, 98, 'Thin: individual runs. Thick: fixed-membership mean on common observed interval.' if kind == 'time'
         else 'Estimated timing from call ts. Thin: runs. Large markers: paired final means. AFL: cost-zero baseline.', 15)
    if not panels:
        text(120, 230, 'No sampled gcovr P1 series available.' if any(r['values']['P1_branches'] is not None
             for r in report['runs']) else 'No valid gcovr P1 measurements available.', 22)
    for panel, (cohort, groups) in enumerate(panels):
        top = 150 + panel * panel_height
        series = []
        for j, group in enumerate(groups):
            color = palette[group['label']]
            members = [lookup[p] for p in group['run_paths'] if lookup[p]['time_curve']]
            if kind == 'cost':
                members = [r for r in members if r['cost_curve']]
            for run in members:
                series.append((run['time_curve' if kind == 'time' else 'cost_curve'], color, False))
            if kind == 'time' and group['time_mean']:
                series.append((group['time_mean'], color, True))
            elif kind == 'cost' and members:
                series.append(([[mean(r['values']['C1_usd'] for r in members), mean(r['values']['P1_branches'] for r in members)]], color, True))
        xs = [p[0] for points, _, _ in series for p in points]
        ys = [p[1] for points, _, _ in series for p in points]
        xmax, ymax = max(xs, default=1) or 1, max(ys, default=1) or 1
        left, right, ytop, bottom = 100, 810, top + 60, top + 430
        def xy(point):
            return left + point[0] / xmax * (right - left), bottom - point[1] / (ymax * 1.08) * (bottom - ytop)
        text(left, top + 10, f'{cohort["id"]}: {cohort["conditions"]["target"]} | duration {cohort["conditions"]["actual_duration_sec"]:g}s | denominator {groups[0]["coverage_signature"]["branch_total"]}', 18)
        for tick in range(6):
            x = left + (right - left) * tick / 5
            y = bottom - (bottom - ytop) * tick / 5
            parts.append(f'<path d="M {x} {ytop} V {bottom} M {left} {y} H {right}" stroke="#dce3e9" fill="none"/>')
            text(x, bottom + 25, f'{xmax * tick / 5:.4g}', 14, 'text-anchor="middle"')
            text(left - 12, y + 5, f'{ymax * 1.08 * tick / 5:.4g}', 14, 'text-anchor="end"')
        text((left + right) / 2, bottom + 65, x_label, 17, 'text-anchor="middle"')
        text(30, (ytop + bottom) / 2, 'Covered branches (gcovr P1)', 17,
             f'transform="rotate(-90 30 {(ytop + bottom) / 2})" text-anchor="middle"')
        for points, color, aggregate in series:
            coords = [xy(p) for p in points]
            if len(coords) == 1:
                x, y = coords[0]
                parts.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{6 if aggregate else 3}" fill="{color}" opacity="{1 if aggregate else .45}"/>')
            elif coords:
                d = f'M {coords[0][0]:.3f} {coords[0][1]:.3f}'
                for x, y in coords[1:]:
                    d += f' H {x:.3f} V {y:.3f}'
                parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{3.5 if aggregate else 1.8}" opacity="{1 if aggregate else .35}"/>')
        for j, group in enumerate(groups):
            color, y = palette[group['label']], ytop + j * 70
            parts.append(f'<path d="M 845 {y} H 875" stroke="{color}" stroke-width="4"/>')
            # Long model IDs get a separate line so they cannot cross the plot.
            label, _, model = group['label'].partition(' / ')
            text(885, y + 5, label, 14)
            if model:
                text(845, y + 25, model, 12)
            text(845, y + 45, f'n(C1)={group["metrics"]["C1_usd"]["n"]}; n(P1)={group["metrics"]["P1_branches"]["n"]}; paired={group["paired_curve_n"]}', 13)
        if not series:
            text(240, top + 220, 'No valid paired cost/P1 curves.', 20)
    parts.append('</svg>')
    return '\n'.join(parts)


def write_outputs(report, destination):
    destination.mkdir(parents=True, exist_ok=False)
    (destination / 'statistics.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    with (destination / 'summary.csv').open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['data_kind', 'kind', 'cohort', 'group', 'run_path', 'metric', 'value', 'n', 'mean', 'median', 'sample_variance', 'min', 'max', 'reason'])
        for run in report['runs']:
            for metric in METRICS:
                reason = run['errors'] + (run['coverage_errors'] if metric == 'P1_branches' else run['cost_errors'])
                writer.writerow([report['data_kind'], 'run', run.get('cohort', ''), run['group'], run['path'], metric, run['values'][metric], '', '', '', '', '', '', '; '.join(str(r) for r in reason if r)])
        for cohort in report['cohorts']:
            for group in cohort['groups']:
                for metric, values in group['metrics'].items():
                    writer.writerow([report['data_kind'], 'group', cohort['id'], group['label'], '', metric, '', *(values[k] for k in ('n', 'mean', 'median', 'sample_variance', 'min', 'max')), ''])
    for kind in ('time', 'cost'):
        (destination / f'{kind}_coverage.svg').write_text(svg_chart(report, kind), encoding='utf-8')
    (destination / 'warnings.txt').write_text('\n'.join(report['warnings']) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', nargs='+', type=Path, help='Results roots or explicit run directories')
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--coverage', action='append', default=[], metavar='RUN=REPORT_DIR')
    parser.add_argument('--submission', action='store_true', help='Add report tables and read-only archive checks')
    parser.add_argument('--png', action='store_true', help='Optional presentation PNGs using Matplotlib')
    parser.add_argument('--reviewed-commits', type=Path,
                        help='Explicit per-target commit sets with an existing team approval reference')
    parser.add_argument('--final-study', action='store_true', help='Select 14400s jq/MuJS repetitions and calc case 01, baselines and M5-only Smart')
    parser.add_argument('--demo', action='store_true', help='Allow synthetic inputs; label all output as demonstration')
    parser.add_argument('--duration-tolerance-sec', type=float, help='Explicit nonnegative completion overhead tolerance; no official default')
    args = parser.parse_args(argv)
    try:
        associations = {}
        for value in args.coverage:
            run, sep, folder = value.partition('=')
            require(sep and run and folder, '--coverage requires RUN=REPORT_DIR')
            key = Path(run).resolve()
            require(key not in associations, 'Duplicate coverage association')
            associations[key] = Path(folder).resolve()
        roots = [p.resolve() for p in args.results]
        paths = discover(roots)
        require(paths, 'No experiment run directories found')
        require(set(associations) <= set(paths), 'Coverage association does not match a selected run')
        destination = args.output_dir.resolve()
        require(not args.output_dir.exists() and not args.output_dir.is_symlink(), 'Output directory already exists')
        protected = roots + paths + list(associations.values()) + [p.with_name(p.name + '-coverage') for p in paths]
        require(not any(destination.is_relative_to(p) for p in protected), 'Output directory must be outside input roots and reports')
        require(args.duration_tolerance_sec is None or number(args.duration_tolerance_sec), "Invalid duration tolerance")
        review = obj(args.reviewed_commits) if args.reviewed_commits else None
        report = analyze(paths, associations, args.demo, args.duration_tolerance_sec, args.final_study, review)
        write_outputs(report, destination)
        if args.submission:
            from eval.submission import write_submission
            write_submission(report, destination)
        if args.png:
            try:
                from eval.presentation import export
                index = export(report, destination, submission=args.submission)
                print(f"PNG export: {sum((destination / 'figures' / n).exists() for n in index)} files. Inspect figures/index.json for omissions.")
            except Exception as exc:
                message = f'Optional PNG export failed: {exc}'
                print(message, file=sys.stderr)
                with (destination / 'warnings.txt').open('a', encoding='utf-8') as stream:
                    stream.write(message + '\n')
        valid = sum(r['values']['C1_usd'] is not None or r['values']['P1_branches'] is not None for r in report['runs'])
        print(f'Analyzed {len(paths)} runs; {valid} have a valid primary metric. Output: {destination}')
        print('Inspect warnings.txt and per-metric sample counts before interpreting comparisons.')
        return 0 if valid else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'B6 error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
