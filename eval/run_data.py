"""Tolerant readers for existing experiment artifacts. No producer changes."""
import csv
import io
import json
from pathlib import Path
from .log_reader import number, read_log, timestamp
from .metrics import summarize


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
        obj = json.loads(raw)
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


def read_run(directory, gcov_report=None):
    root = Path(directory)
    warnings = []
    meta = read_object(root / 'run_meta.json', warnings)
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
    state = 'snapshot'
    if start is not None and end is not None and end >= start:
        duration, state = end - start, 'completed'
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
    log = read_log(root / 'agent/llm_calls.jsonl')
    if not (meta.get('fuzzer') == 'afl' and log.state == 'missing'):
        warnings.extend(log.warnings)
    metrics = summarize(log, meta.get('run_id'), meta.get('model'))
    if metrics and metrics['cost_reason']:
        warnings.append(metrics['cost_reason'])
    if len({r['run_id'] for r in log.records}) > 1:
        warnings.append('Log aggregates contain multiple run IDs; do not compare this run.')
    p1 = None
    if gcov_report is not None:
        report = read_object(Path(gcov_report), warnings)
        covered, total = report.get('branch_covered'), report.get('branch_total')
        if (type(covered) is int and type(total) is int and 0 <= covered <= total and total > 0
                and report.get('gcovr/summary_format_version') is not None):
            p1 = {'covered': covered, 'total': total, 'percent': covered / total * 100,
                  'source': Path(gcov_report).name}
        else:
            warnings.append('gcovr: expected a summary JSON with valid branch_covered and branch_total')
    bitmap = numeric((stats.get('bitmap_cvg') or '').removesuffix('%'))
    if bitmap is not None and bitmap > 100:
        bitmap = None
    return {'meta': meta, 'state': state, 'duration_sec': duration,
            'stats': stats, 'bitmap_percent': bitmap if bitmap is not None else (plot[-1]['bitmap_percent'] if plot else None),
            'plot': plot, 'queue': queue, 'log_state': log.state, 'metrics': metrics,
            'p1': p1, 'warnings': warnings}
