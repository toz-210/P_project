"""Tolerant readers for existing experiment artifacts. No producer changes."""
import csv
import io
import json
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from .log_reader import number, read_log, timestamp, unique_object
from .monitor import crash_list, live_calls
from .metrics import verify_timeouts, summarize
from .imports import configuration, import_summary, named_m5_rep


def read_text(path, warnings, optional=False):
    try:
        text = path.read_text(encoding='utf-8')
        if not text.strip():
            warnings.append(f'{path.name}: file empty')
        return text
    except (OSError, UnicodeError) as exc:
        if not optional or path.exists():
            warnings.append(f'{path.name}: unavailable ({type(exc).__name__})')
        return ''


def read_object(path, warnings):
    raw = read_text(path, warnings)
    if not raw:
        return {}
    try:
        obj = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(obj, dict):
            raise ValueError('expected object')
        # Reject non-standard JSON numbers, including in nested metadata.
        json.dumps(obj, allow_nan=False)
        return obj
    except (ValueError, TypeError, RecursionError):
        warnings.append(f'{path.name}: invalid JSON object')
        return {}


def time_value(value):
    try:
        return timestamp(value)
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def numeric(value):
    try:
        result = float(value)
        return result if number(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def execution_status(root, meta, warnings, *, status=None):
    """Read B5 diagnostics without requiring B5 code or rewriting producer data."""
    start, end = time_value(meta.get('start_ts')), time_value(meta.get('end_ts'))
    completed = start is not None and end is not None and end > start
    if 'exit_code' in meta and (type(meta['exit_code']) is not int or meta['exit_code'] != 0):
        warnings.append('Invalid or nonzero exit code in run metadata')
        return 'failed', 'check exit'
    planned = meta.get('duration_sec')
    early = completed and number(planned) and end - start < planned
    state = 'incomplete' if early else ('completed' if completed else 'snapshot')
    if early:
        warnings.append('run_meta.json: ended before requested duration; not a completed experiment')
    if status is None:
        path = root.parent / '.runner' / f'{root.name}.json'
        if not path.exists():
            return state, 'absent'
        status = read_object(path, warnings)
    elif status is False:
        return state, 'absent'
    value = status.get('status')
    rep = named_m5_rep(root, meta) or meta.get('rep')
    if not meta and value != 'succeeded' and root.name.isdigit():
        rep = int(root.name)
    if value not in ('running', 'succeeded', 'failed', 'interrupted') or type(status.get('rep')) is not int or status.get('rep') != rep:
        warnings.append('B5 status is invalid or does not match the repetition')
        return 'unknown', 'invalid'
    if value != 'succeeded':
        warnings.append(f'B5 execution status: {value}; not a completed experiment')
        return value, value
    if (not completed or early or type(status.get('exit_code')) is not int or status['exit_code'] != 0
            or type(status.get('launcher_exit_code')) is not int or status['launcher_exit_code'] != 0
            or time_value(status.get('ended_at')) is None):
        warnings.append('B5 success record has inconsistent completion evidence')
        return 'unknown', 'invalid'
    return 'completed', value


def check_measurement_origin(manifest, total, run_dir):
    if manifest.get('final_only') is True:
        versions = manifest.get('tool_versions')
        notes = manifest.get('gcno_sha256')
        if (not isinstance(versions, dict) or not isinstance(notes, dict) or not notes
                or not isinstance(manifest.get('target_args'), list)
                or not all(isinstance(v, str) and v.strip() for v in (
                    manifest.get('binary_sha256'), versions.get('gcov'), versions.get('gcovr'), *notes.values()))):
            raise ValueError('B4 final-only build or tool provenance missing')
    baseline = manifest.get('baseline_branch_total', total)
    if type(baseline) is not int or baseline != total:
        raise ValueError('B4 baseline denominator differs from final report')
    if run_dir is not None and manifest.get('queue_times_sha256'):
        tsv = run_dir / 'queue_times.tsv'
        if tsv.exists() and sha256(tsv.read_bytes()).hexdigest() != manifest['queue_times_sha256']:
            raise ValueError('B4 queue timestamp digest mismatch')


def read_p1(report_path, meta, warnings, run_dir=None):
    """Accept final B4 artifacts together, never a raw/partial gcovr report alone."""
    try:
        errors = []
        report = read_object(report_path, errors)
        manifest = read_object(report_path.parent / 'measurement.json', errors)
        if errors:
            raise ValueError('; '.join(errors))
        covered, total = report.get('branch_covered'), report.get('branch_total')
        if not (type(covered) is int and type(total) is int and 0 <= covered <= total and total > 0
                and isinstance(report.get('gcovr/summary_format_version'), str) and report['gcovr/summary_format_version']
                and number(report.get('branch_percent'))
                and abs(report['branch_percent'] - 100 * covered / total) <= .11):
            raise ValueError('invalid gcovr summary counts/percentage')
        check_measurement_origin(manifest, total, run_dir)
        if (manifest.get('status') != 'complete' or manifest.get('errors')
                or not meta.get('run_id') or manifest.get('run_id') != meta['run_id']
                or time_value(meta.get('start_ts')) is None
                or time_value(manifest.get('start_ts')) != time_value(meta['start_ts'])):
            raise ValueError('B4 measurement incomplete or run identity/start mismatch')
        final_only = manifest.get('final_only', False)
        if type(final_only) is not bool:
            raise ValueError('invalid B4 final-only flag')
        last = None
        with (report_path.parent / 'coverage.csv').open(encoding='utf-8', newline='') as stream:
            for row in csv.DictReader(stream):
                elapsed = Decimal(row['elapsed_sec'])
                count, denominator, seeds, accepted = (int(row[k]) for k in
                    ('branch_covered', 'branch_total', 'seeds_processed', 'seeds_with_data'))
                pct = float(row['branch_percent'])
                end = time_value(meta.get('end_ts'))
                if (not elapsed.is_finite() or elapsed < 0 or
                        (end is not None and elapsed > Decimal(str(end - time_value(meta['start_ts'])))) or
                        not 0 <= count <= denominator or denominator != total or seeds < 1 or accepted != seeds
                        or row['reliable'] != 'true' or row['is_final'] not in ('true', 'false')
                        or not number(pct) or abs(pct - 100 * count / total) >= 1e-6):
                    raise ValueError('invalid or unreliable B4 CSV row')
                if last and (final_only or elapsed <= last[0] or count < last[1] or seeds <= last[2] or last[3] != 'false'):
                    raise ValueError('B4 CSV is not cumulative or final row is misplaced')
                last = elapsed, count, seeds, row['is_final']
        seeds = manifest.get('seeds')
        if (not last or last[1] != covered or last[3] != 'true' or not isinstance(seeds, list)
                or len(seeds) != last[2] or not all(isinstance(s, dict) and s.get('accepted') is True for s in seeds)):
            raise ValueError('B4 final CSV/JSON/seed diagnostics disagree')
        return {'covered': covered, 'total': total, 'percent': covered / total * 100, 'source': str(report_path)}
    except (OSError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
        warnings.append(f'P1 unavailable: {exc}')
        return None


def synthetic_run(path, meta):
    return meta.get('synthetic') is True or 'fixtures' in path.parts or any(
        word in str(meta.get(key, '')).lower() for key in ('machine', 'seed_dir')
        for word in ('fixture', 'synthetic'))


def read_run(directory, gcov_report=None):
    root = Path(directory)
    warnings = []
    meta = read_object(root / 'run_meta.json', warnings)
    invalid_identity = (root / 'run_meta.json').exists() and (
        not isinstance(meta.get('run_id'), str) or not meta['run_id']
        or (meta.get('model') is not None and
            (not isinstance(meta['model'], str) or not meta['model'])))
    if invalid_identity:
        warnings.append('Invalid associated metadata. Monetary metrics suppressed.')
    if isinstance(meta.get('methods'), dict):
        meta['methods'].setdefault('m5', False)  # In-memory compatibility only.
    for key in ('run_id', 'target', 'fuzzer', 'model', 'start_ts', 'end_ts', 'commit', 'base_fuzzer', 'machine', 'seed_dir'):
        if key in meta and meta[key] is not None and not isinstance(meta[key], str):
            warnings.append(f'run_meta.json: {key} must be a string')
            meta[key] = None
    stats = {}
    for line in read_text(root / 'master/fuzzer_stats', warnings).splitlines():
        key, sep, value = line.partition(':')
        if sep:
            stats[key.strip()] = value.strip()
        elif line.strip():
            warnings.append('fuzzer_stats: malformed line ignored')
    start = time_value(meta.get('start_ts'))
    end = time_value(meta.get('end_ts'))
    duration = None
    sidecar = root.parent / '.runner' / (root.name + '.json')
    runner = read_object(sidecar, warnings) if sidecar.exists() else False
    state, runner_status = execution_status(root, meta, warnings, status=runner)
    runner = runner or {}
    if start is not None and end is not None and end >= start:
        duration = end - start
    else:
        first = numeric(stats.get('start_time'))
        last = numeric(stats.get('last_update'))
        if first is not None and last is not None and last >= first:
            duration = last - first
        if meta.get('end_ts') is not None:
            warnings.append('run_meta.json: invalid completed-run timestamps')
    if start is None:
        start = numeric(stats.get('start_time'))
    plot = []
    raw = read_text(root / 'master/plot_data', warnings)
    try:
        for line, row in enumerate(csv.DictReader(io.StringIO(raw.lstrip('# ')), skipinitialspace=True), 2):
            when = numeric(row.get('unix_time'))
            bitmap = numeric((row.get('map_size') or '').strip().removesuffix('%'))
            if when is None or bitmap is None or bitmap > 100 or start is None or when < start:
                warnings.append(f'plot_data:{line}: invalid time or bitmap coverage')
                continue
            plot.append({'elapsed_sec': when - start, 'bitmap_percent': bitmap})
    except csv.Error:
        warnings.append('plot_data: malformed CSV')
    plot.sort(key=lambda row: row['elapsed_sec'])
    queue = []
    raw = read_text(root / 'queue_times.tsv', warnings)
    try:
        for line, row in enumerate(csv.DictReader(io.StringIO(raw), delimiter='\t'), 2):
            mtime = numeric(row.get('mtime'))
            if not row.get('name') or mtime is None:
                warnings.append(f'queue_times.tsv:{line}: invalid name or mtime')
                continue
            queue.append({'name': row['name'], 'mtime': mtime})
    except csv.Error:
        warnings.append('queue_times.tsv: malformed TSV')
    queue.sort(key=lambda row: row['mtime'])
    pending = state == 'running' or (state == 'snapshot' and start is not None and end is None)
    log = read_log(root / 'agent/llm_calls.jsonl', running=pending)
    if not (meta.get('fuzzer') == 'afl' and log.state == 'missing'):
        warnings.extend(log.warnings)
    from .method_analysis import analyze_methods
    log = verify_timeouts(log, root, meta)
    metrics = summarize(replace(log, state='partial') if invalid_identity else log,
                        meta.get('run_id'), meta.get('model'))
    methods_analysis = analyze_methods(log, duration if state == 'completed' else None,
                                       bool(metrics and metrics['cost_usd'] is not None))
    if metrics and metrics['cost_reason']:
        warnings.append(metrics['cost_reason'])
    if len({r['run_id'] for r in log.records}) > 1:
        warnings.append('Log aggregates contain multiple run IDs; do not compare this run.')
    p1 = None
    automatic = root.with_name(root.name + '-coverage') / 'gcovr-summary.json'
    candidate = Path(gcov_report) if gcov_report is not None else automatic
    if gcov_report is not None or candidate.parent.exists():
        p1 = read_p1(candidate, meta, warnings, root)
        if p1 is not None and state != 'completed':
            warnings.append('P1 excluded from comparison: experiment is not completed')
            p1 = None
    bitmap = numeric((stats.get('bitmap_cvg') or '').removesuffix('%'))
    if bitmap is not None and bitmap > 100:
        bitmap = None
    preliminary = not named_m5_rep(root, meta) and (not root.name.isdigit() or int(root.name) == 0)
    inventory = import_summary(root, metrics, log.state == 'ok' and not invalid_identity and
                               all(not meta.get('run_id') or r['run_id'] == meta['run_id'] for r in log.records),
                               log if configuration(meta)['m5_enabled'] else None)
    if inventory.get('link_warning'):
        warnings.append(inventory['link_warning'])
    if metrics and metrics['recorded_subtotal']:
        warnings.append(metrics['recorded_subtotal']['note'])
    if not (root / 'run_meta.json').exists() and root.parent.name in ('smart','afl','hyllfuzz'):
        meta.update(target=root.parent.parent.name, fuzzer=root.parent.name,
                    rep=root.name, inferred_path=True)
    live = live_calls(root, start, duration, meta, log, metrics, inventory)
    crashes = crash_list(root, start, meta.get('target') == 'calc')
    return {'live': live, 'crashes': crashes, 'imports': inventory, 'configuration': configuration(meta, runner.get('reproducibility')),
            'synthetic': synthetic_run(root, meta), 'preliminary': preliminary, 'reproducibility': runner.get('reproducibility'), 'meta': meta, 'state': state, 'runner_status': runner_status, 'duration_sec': duration,
            'stats': stats, 'bitmap_percent': bitmap if bitmap is not None else (plot[-1]['bitmap_percent'] if plot else None),
            'plot': plot, 'queue': queue, 'log_state': log.state, 'metrics': metrics,
            'p1': p1, 'method_analysis': methods_analysis, 'warnings': warnings}
