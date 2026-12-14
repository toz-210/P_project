"""Read the shared JSONL interface without importing the fuzzer."""
from dataclasses import dataclass, field
from datetime import datetime
import json
import math
from pathlib import Path
import re

FIELDS = ('ts elapsed_sec run_id roadblock decision reason model input_tokens '
          'output_tokens prompt_lines latency_sec wait_sec result new_edges '
          'cache_write_tokens cache_read_tokens context_level').split()
INTEGER_FIELDS = ('input_tokens', 'output_tokens', 'prompt_lines', 'new_edges',
                  'cache_write_tokens', 'cache_read_tokens')


@dataclass
class LogRead:
    records: list
    warnings: list
    state: str
    rejected_records: int = 0
    repeated_records: int = 0
    missing_context_usage: dict = field(default_factory=dict)
    confirmed_timeouts: frozenset = frozenset()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON field: {key}')
        result[key] = value
    return result


def timestamp(value):
    """Return an aware ISO-8601 timestamp; reject ambiguous local times."""
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('timestamp must include a timezone')
    return dt.timestamp()


def number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def record_errors(record):
    """Return field-level diagnostics usable by a future validation CLI."""
    if not isinstance(record, dict):
        return ['expected a JSON object']
    missing = [key for key in FIELDS if key not in record]
    if missing:
        return ['missing fields: ' + ', '.join(missing)]
    errors = []
    try:
        timestamp(record['ts'])
    except (ValueError, TypeError, AttributeError, OverflowError):
        errors.append('ts must be an ISO-8601 timestamp with timezone')
    for key in INTEGER_FIELDS:
        if type(record[key]) is not int or not number(record[key]):
            errors.append(f'{key} must be a non-negative integer')
    for key in ('elapsed_sec', 'latency_sec', 'wait_sec'):
        if not number(record[key]):
            errors.append(f'{key} must be a finite non-negative number')
    if not isinstance(record['run_id'], str) or not record['run_id']:
        errors.append('run_id must be a non-empty string')
    if not isinstance(record['roadblock'], str) or not re.fullmatch(r'.+:\d+', record['roadblock']):
        errors.append('roadblock must use file:line format')
    if record['decision'] not in ('call', 'dict', 'skip', 'defer'):
        errors.append('decision must be call, dict, skip or defer')
    if record['reason'] not in (None, 'stalled', 'input_independent', 'repeated_fail'):
        errors.append('unknown reason')
    if record['context_level'] is not None and (type(record['context_level']) is not int or record['context_level'] not in (0, 1, 2)):
        errors.append('context_level must be null, 0, 1 or 2')
    if all(type(record[k]) is int for k in ('input_tokens', 'cache_write_tokens', 'cache_read_tokens')):
        if record['cache_write_tokens'] + record['cache_read_tokens'] > record['input_tokens']:
            errors.append('cache tokens exceed input_tokens')
    if record['decision'] == 'call':
        if not isinstance(record['model'], str) or not record['model']:
            errors.append('call requires a model')
        if record['result'] not in ('solved', 'unsolved', 'error'):
            errors.append('call requires solved, unsolved or error result')
    elif record['decision'] == 'dict':
        if any(record[k] is not None for k in ('model', 'context_level')):
            errors.append('dict model and context_level must be null')
        if record['result'] not in ('solved', 'unsolved', 'error'):
            errors.append('dict requires a result')
        if any(record[k] != 0 for k in (*INTEGER_FIELDS, 'latency_sec', 'wait_sec')):
            errors.append('dict tokens, latency, wait and new_edges must be zero')
    elif record['decision'] in ('skip', 'defer'):
        if any(record[k] is not None for k in ('model', 'result', 'context_level')):
            errors.append('non-call model, result and context_level must be null')
        if any(record[k] != 0 for k in (*INTEGER_FIELDS, 'latency_sec', 'wait_sec')):
            errors.append('non-call tokens, latency, wait and new_edges must be zero')
    return errors


def read_log(path, running=False):
    path = Path(path)
    warnings, records = [], []
    expected_run_id = None
    first_run_line = None
    seen = {}
    rejected = 0
    repeated = 0
    missing_context = {}
    try:
        with path.open('rb') as stream:
            for line_number, raw in enumerate(stream, 1):
                try:
                    record = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
                    errors = record_errors(record)
                    # Isolate recognizable pre-context calls without admitting them to C1-C6.
                    if (isinstance(record, dict) and record.get('decision') == 'call'
                            and 'context_level' not in record
                            and not record_errors(dict(record, context_level=None))):
                        counts = missing_context.setdefault(record['run_id'], {
                            'calls': 0, 'input_tokens': 0, 'output_tokens': 0, 'cost_usd': None})
                        counts['calls'] += 1
                        counts['input_tokens'] += record['input_tokens']
                        counts['output_tokens'] += record['output_tokens']
                except UnicodeError as exc:
                    errors = [f'invalid UTF-8: {exc}']
                except (ValueError, RecursionError) as exc:
                    errors = [f'invalid JSON: {exc}']
                if errors:
                    rejected += 1
                    classification = 'possibly in-flight trailing record; not validated: ' if running and not raw.endswith(b'\n') else ''
                    warnings.append(f'{path.name}:{line_number}: ' + classification + '; '.join(errors))
                    continue
                fingerprint = json.dumps(record, sort_keys=True, separators=(',', ':'))
                if fingerprint in seen:
                    repeated += 1
                    if record['decision'] == 'call':
                        warnings.append(f'{path.name}:{line_number}: repeated identical call from line {seen[fingerprint]}; identity ambiguous, pricing unavailable')
                else:
                    seen[fingerprint] = line_number
                if expected_run_id is None:
                    expected_run_id, first_run_line = record['run_id'], line_number
                elif record['run_id'] != expected_run_id:
                    warnings.append(
                        f'{path.name}:{line_number}: run_id {record["run_id"]!r} differs '
                        f'from {expected_run_id!r} on line {first_run_line}')
                records.append(record)
    except FileNotFoundError:
        return LogRead([], [f'{path.name}: file missing'], 'missing')
    except OSError as exc:
        return LogRead([], [f'{path.name}: cannot read ({exc.strerror})'], 'unavailable')
    records.sort(key=lambda row: timestamp(row['ts']))
    state = 'partial' if warnings else ('ok' if records else 'empty')
    if state == 'empty':
        warnings.append(f'{path.name}: file empty')
    return LogRead(records, warnings, state, rejected, repeated, missing_context)
