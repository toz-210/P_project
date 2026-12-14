"""Optional B6 report tables and read-only diagnostics for closed archives."""
from collections import Counter
import csv
from decimal import Decimal
import json
from pathlib import Path
import re
from statistics import median

from .coverage import load_queue, MeasurementError
from .imports import call_metadata, count_imports, linked_queue
from .log_reader import LogRead, read_log, timestamp, unique_object
from .metrics import summarize
from .stats import describe, mann_whitney

DATA_ERRORS = (OSError, ValueError, TypeError, OverflowError, RecursionError, AttributeError)
INVENTORY_ERRORS = (MeasurementError,) + DATA_ERRORS


def dropped(path):
    """A drop record is neither a call nor an import. Absence proves no count."""
    sizes, generators, issues = [], set(), []
    try:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('not a regular log')
        with path.open('rb') as stream:
            for line, raw in enumerate(stream, 1):
                try:
                    row = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
                    if not isinstance(row, dict) or not isinstance(row.get('ts'), str):
                        raise ValueError('missing timestamp')
                    timestamp(row['ts'])
                    size = row.get('size')
                    if type(size) is not int or size <= 2048:
                        raise ValueError('expected size > 2048 bytes')
                    if not isinstance(row.get('roadblock'), str) or not row['roadblock'].strip():
                        raise ValueError('missing roadblock')
                    if not re.fullmatch(r'call_[0-9]{6}\.py', row.get('generator', '')):
                        raise ValueError('invalid generator name')
                    generators.add(row['generator'])
                    sizes.append(size)
                except DATA_ERRORS as exc:
                    label = 'incomplete tail' if not raw.endswith(b'\n') else 'invalid record'
                    issues.append(f'{line}: {label}: {exc}')
    except FileNotFoundError:
        return dict(state='absent', recorded=None)
    except (OSError, ValueError) as exc:
        return dict(state='unavailable', recorded=None, issues=[str(exc)])
    return dict(state='partial' if issues else 'present' if sizes else 'empty',
                recorded=len(sizes), generators=len(generators), bytes=describe(sizes), issues=issues)


def queue_check(root, log, meta):
    """Compare two timestamp origins without replacing the recorded result."""
    count, error = count_imports(root)
    if error:
        raise ValueError(error)
    evidence = {}
    result = linked_queue(root, log, count, evidence=evidence)
    calls = [row for row in log.records if row['decision'] == 'call']
    start, end = timestamp(meta['start_ts']), timestamp(meta['end_ts'])
    from_save, from_end, uncertain, boundary = set(), set(), set(), set()
    for i, finish, saved, imported in evidence.values():
        # Archive mtimes may have only whole-second precision.
        rounded = saved % 1_000_000_000 == 0 and saved // 1_000_000_000 == int(finish)
        if not (start <= saved / 1e9 <= imported / 1e9 <= end and
                start <= finish <= end and (saved / 1e9 >= finish or rounded)):
            uncertain.add(i)
            continue
        if imported - saved <= 600_000_000_000:
            from_save.add(i)
        if imported - saved in (0, 600_000_000_000):
            boundary.add(i)
        if 0 <= imported / 1e9 - finish <= 600:
            from_end.add(i)
    logged = {i for i, r in enumerate(calls, 1) if r['result'] == 'solved'}
    return dict(result, imported_inputs=count, logged_solved_calls=len(logged),
                within_600_from_saved_mtime=len(from_save),
                within_600_from_call_end=len(from_end),
                saved_mtime_only=sorted(from_save - logged),
                log_only=sorted(logged - from_save - uncertain),
                unknown_timing=sorted(uncertain - from_save), boundary_calls=sorted(boundary),
                distinct_roads_by_saved_mtime=len({calls[i-1]['roadblock'] for i in from_save}))


def sensitivity(root, log, subtotal):
    """Separate hypothetical median replacement, only for evidenced timeouts."""
    costs, timeouts = [], 0
    for _, row, detail in call_metadata(root, log):
        if row['model'] == 'sonnet':
            if detail.get('model') != 'sonnet' or not str(detail.get('error', '')).startswith('timeout:'):
                raise ValueError('unconfirmed timeout alias')
            timeouts += 1
        else:
            costs.append(summarize(LogRead([row], [], 'ok'))['cost_usd'])
    if not costs or timeouts != subtotal['zero_token_alias_errors']:
        raise ValueError('incomplete alias evidence')
    unit = median(Decimal(str(c)) for c in costs)
    return dict(recorded_usd=subtotal['usd'], confirmed_timeouts=timeouts,
                median_call_usd=float(unit),
                hypothetical_usd=float(Decimal(str(subtotal['usd'])) + timeouts * unit))


def crash_count(root):
    lines = (root / 'master/fuzzer_stats').read_text(encoding='utf-8').splitlines()
    values = [s.partition(':')[2].strip() for s in lines if s.partition(':')[0].strip() == 'unique_crashes']
    if len(values) != 1 or not values[0].isdecimal():
        raise ValueError('missing or ambiguous unique_crashes')
    return int(values[0])


def audit(run):
    root, meta = Path(run['path']), run['meta']
    out = dict(path=str(root), run_id=meta.get('run_id'), commit=meta.get('commit'),
               target=meta.get('target'), fuzzer=meta.get('fuzzer'), synthetic=run.get('synthetic'),
               evaluated_rep=run.get('evaluated_rep', meta.get('rep')), duration=run.get('duration'),
               model=meta.get('model'), methods=meta.get('methods'), cohort=run.get('cohort'),
               errors=run['errors'] + run['coverage_errors'] + run['cost_errors'], notes=[],
               dropped=dropped(root / 'agent/oversize_dropped.jsonl'))
    try:
        out['P6_afl_unique_crashes'] = crash_count(root)
    except DATA_ERRORS as exc:
        out['notes'].append(str(exc))
    try:
        _, seeds = load_queue(root, final_only=True)
        out['final_inventory'] = len(seeds)
        out['timed_inventory'] = all(t is not None for t, _, _ in seeds)
        if not out['timed_inventory']:
            out['notes'].append('No validated time series. Final inventory only.')
    except INVENTORY_ERRORS as exc:
        out['notes'].append(str(exc))
    if meta.get('target') == 'calc':
        out['notes'].append('Case study only. Check unique_crashes and supporting crash records separately.')
    if meta.get('fuzzer') not in ('hyllfuzz', 'smart'):
        return out
    log = read_log(root / 'agent/llm_calls.jsonl')
    if log.state != 'ok' or any(r['run_id'] != meta.get('run_id') for r in log.records):
        out['notes'].append('Log incomplete or run ID mismatch')
        return out
    if run.get('timeout_sensitivity'):
        out['timeout_sensitivity'] = run['timeout_sensitivity']
    if run.get('recorded_subtotal'):
        out['recorded_subtotal'] = run['recorded_subtotal']
        try:
            out['timeout_sensitivity'] = sensitivity(root, log, run['recorded_subtotal'])
        except DATA_ERRORS as exc:
            out['notes'].append(str(exc))
    if any(row['decision'] != 'call' for row in log.records):
        out['notes'].append('P4/P5 supplemental table limited to call-only logs')
        return out
    attempts, solved = Counter(), {}
    for row in log.records:
        road = row['roadblock']
        attempts[road] += 1
        if row['result'] == 'solved':
            solved.setdefault(road, attempts[road])
    out['C3_by_roadblock'] = dict(attempts)
    out['P4_unsolved_fraction'] = (len(attempts) - len(solved)) / len(attempts)
    if len({timestamp(r['ts']) for r in log.records}) == len(log.records):
        out['P5_first_logged_solve'] = dict(Counter(solved.values()))
    else:
        out['notes'].append('P5 unavailable: tied call times')
    try:
        if not out.get('final_inventory'):
            raise ValueError('final inventory not established')
        out['queue_check'] = queue_check(root, log, meta)
    except DATA_ERRORS as exc:
        out['notes'].append(f'Queue linkage unavailable: {exc}')
    return out


def write_submission(report, destination):
    """Render B6 samples and tests. Never pool calls as independent samples."""
    checks = {r['path']: audit(r) for r in report['runs']}
    runs = {r['path']: r for r in report['runs']}
    kind = report['data_kind']
    rows = []
    extra = ('P4_unsolved_fraction', 'P6_afl_unique_crashes')
    for cohort in report['cohorts']:
        cid = cohort['id']
        target = cohort['conditions']['target']
        groups = cohort['groups']
        pairs = [p for p in report['comparisons'] if p['cohort'] == cid]
        samples = {}
        for g in groups:
            for key in extra:
                samples[g['label'], key] = [checks[p][key] for p in g['run_paths'] if key in checks[p]]
        for g in groups:
            label = g['label']
            base = dict(target=target, cohort=cid, group=label)
            baseline = next((b for b in groups if g['fuzzer'] == 'smart'
                             and b['fuzzer'] == 'hyllfuzz' and b['model'] == g['model']), None)
            pair = next((p for p in pairs if p['first'] == label and
                         (p['second'] == baseline['label'] if baseline else p['second'].startswith('hyllfuzz'))), None)
            metrics = {k: v for k, v in g['metrics'].items() if re.match('[CP][1-6]_', k)}
            metrics.update({k: describe(samples[label, k]) for k in extra})
            for key, desc in metrics.items():
                test = {}
                if pair:
                    if key in extra and baseline:
                        test = mann_whitney(samples[label, key], samples[pair['second'], key], False)
                    else:
                        test = pair['metrics'].get(key, {'reason': 'No compatible baseline'})
                reasons = [test.get('reason')]
                for path in g['run_paths']:
                    r = runs[path]
                    if key == 'P1_branches':
                        reasons.extend(r['coverage_errors'])
                    elif key in extra:
                        if key not in checks[path]:
                            reasons.append('Supplement unavailable or inapplicable. See audit.json')
                    else:
                        reasons.extend(r['cost_errors'])
                if desc['n'] < 5:
                    reasons.append('Incomplete sample (n < 5)')
                if key.startswith('C6') and not desc['n']:
                    reasons.append('Requires priced calls and a nonzero logged P3')
                rows.append(dict(base, metric=key, **{k: desc[k] for k in ('n','mean','median','sample_variance')},
                                 baseline=pair['second'] if pair else None, n_baseline=test.get('n_second'),
                                 U=test.get('u_first'), p_two_sided=test.get('p_two_sided'), A12=test.get('a12'),
                                 reason=' | '.join(dict.fromkeys(s for s in reasons if s))))
            matched = (baseline and baseline['coverage_signature']
                       and baseline['coverage_signature'] == g['coverage_signature'])
            for path in g['run_paths']:
                r, check = runs[path], checks[path]
                if g['fuzzer'] == 'smart':
                    threshold = baseline['metrics']['P1_branches']['mean'] if matched else None
                    value = 'unmeasured'
                    if threshold is not None and r['time_curve']:
                        value = next((t for t, c in r['time_curve'] if c >= threshold), 'not reached')
                    rows.append(dict(base, run_id=r['meta']['run_id'], metric='P2_first_sample_sec',
                                     value=value, baseline_P1=threshold))
                if g['fuzzer'] != 'afl':
                    hist = check.get('P5_first_logged_solve')
                    rows.append(dict(base, run_id=r['meta']['run_id'], metric='P5_first_logged_solve',
                                     value=json.dumps(hist, sort_keys=True) if hist is not None else None))
    for r in runs.values():
        if r['errors']:
            rows.append(dict(target=r['meta'].get('target'), run_id=r['meta'].get('run_id'),
                             metric='excluded', source=r['path'], reason=' | '.join(r['errors'])))
    # Keep the full research table available independently of the talk scope.
    public = [r for r in rows if not r['metric'].startswith(('P3_', 'P4_', 'P5_', 'C6_'))
              and (not r['metric'].startswith('P6_') or r['target'] == 'calc')]
    for cohort in report['cohorts']:
        common = dict(target=cohort['conditions']['target'], cohort=cohort['id'])
        for g in cohort['groups']:
            group = dict(common, group=g['label'])
            delta = g.get('afl_comparison')
            if delta:
                for key in ('delta_branches', 'E2'):
                    public.append(dict(group, metric=key, value=delta[key], n=delta['n'],
                                       baseline='afl', n_baseline=delta['n_afl'],
                                       reason=delta.get('reason', delta['basis'])))
            for path in g['run_paths']:
                r = runs[path]
                if r['meta']['fuzzer'] == 'afl':
                    continue
                link = checks[path].get('queue_check', {})
                n, cost = link.get('cov_inputs'), r['values']['C1_usd']
                for key, value in [('cov_calls', link.get('cov_calls')), ('cov_inputs', n),
                                   ('usd_per_cov_input', cost/n if n and cost is not None else None)]:
                    public.append(dict(group, run_id=r['meta']['run_id'], metric=key, value=value))
        for pair in report['comparisons']:
            if pair['cohort'] != cohort['id'] or not pair['goals']:
                continue
            for key, field in [('C1_usd', 'reduction_percent'), ('P1_branches', 'retention_percent'),
                               ('timeout_sensitivity', 'reduction_percent')]:
                if key == 'timeout_sensitivity':
                    if key not in pair:
                        continue
                    goal, rel = pair[key]['goal'], pair[key]['relative']
                else:
                    goal, rel = pair['goals'][key], pair['relative_means'][key]
                public.append(dict(common, group=pair['first'], baseline=pair['second'], metric=key+'_'+field,
                                   value=rel[field], n=goal['n_smart'], n_baseline=goal['n_hyllfuzz'],
                                   reason=goal['status']+' | '+goal['reason']))
    for name, records in [('report.csv', rows), ('presentation.csv', public)]:
        with (destination / name).open('x', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames='data_kind target cohort group metric n mean median sample_variance baseline n_baseline U p_two_sided A12 run_id value baseline_P1 source reason'.split(), restval='N/A')
            writer.writeheader()
            for row in records:
                writer.writerow(dict(data_kind=kind, **{k:v for k,v in row.items() if v is not None}))
    payload = dict(data_kind=kind, runs=list(checks.values()),
                   note='Diagnostic evidence only. M5 may generate multiple inputs per call. One timely import suffices. Logged P3 and C6 are unchanged. Queue counts use archived mtimes. P6 uses the AFL unique_crashes counter. Root causes remain unverified.')
    (destination / 'audit.json').write_text(json.dumps(payload, indent=2, allow_nan=False) + '\n', encoding='utf-8')
