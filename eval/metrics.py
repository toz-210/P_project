"""Shared B3 aggregation using evaluation_metrics.md, suitable for B1/B2 reuse."""
from collections import Counter, defaultdict
from .pricing import MODEL, PRICE_DATE, PRICES, estimate
from .log_reader import number

def summarize(log, expected_run_id=None, expected_model=None, duration_sec=None):
    records = log.records
    if not records:
        return None
    calls = [r for r in records if r['decision'] == 'call']
    tokens = {
        'input': sum(r['input_tokens'] for r in calls),
        'cache_write': sum(r['cache_write_tokens'] for r in calls),
        'cache_read': sum(r['cache_read_tokens'] for r in calls),
        'output': sum(r['output_tokens'] for r in calls),
    }
    tokens['uncached'] = tokens['input'] - tokens['cache_write'] - tokens['cache_read']
    tokens['total'] = tokens['input'] + tokens['output']
    models = {r['model'] for r in calls}
    run_ids = {r['run_id'] for r in records}
    cost_reason = None
    if log.state != 'ok':
        cost_reason = 'Incomplete log; cost is unavailable.'
    elif len(run_ids) != 1 or (expected_run_id and run_ids != {expected_run_id}):
        cost_reason = 'Mixed or mismatched run IDs; cost is unavailable.'
    elif len(models) > 1 or (models and expected_model and models != {expected_model}):
        cost_reason = 'Mixed or mismatched models; this run is invalid for cost comparison.'
    elif calls and models != {MODEL}:
        cost_reason = 'No configured price for this model.'
    cost = None if cost_reason else estimate(tokens, 'project_5m')
    # Preserve strict model checks. A token subtotal is not an alias resolution.
    alias_errors = [r for r in calls if r['model'] == 'sonnet']
    subtotal = None
    if (log.state == 'ok' and expected_run_id and run_ids == {expected_run_id}
            and expected_model == MODEL and models == {MODEL, 'sonnet'}
            and all(r['result'] == 'error' and r['input_tokens'] == r['output_tokens'] == 0
                    for r in alias_errors)):
        subtotal = {'usd': estimate(tokens, 'project_5m'), 'zero_token_alias_errors': len(alias_errors),
                    'note': 'Recorded tokens only. Unresolved sonnet errors prevent official comparison.'}
    results = Counter(r['result'] for r in calls)
    decisions = Counter(r['decision'] for r in records)
    solved = {(r['run_id'], r['roadblock']) for r in records if r['result'] == 'solved'}
    roadblocks = defaultdict(lambda: {'calls': 0, 'solved': 0, 'errors': 0, 'tokens': 0})
    levels = Counter()
    cumulative, count, total = [], 0, 0
    latency = []
    for row in records:
        if row['decision'] == 'call':
            count += 1
            used = row['input_tokens'] + row['output_tokens']
            total += used
            group = roadblocks[row['roadblock']]
            group['calls'] += 1
            group['tokens'] += used
            group['solved'] += row['result'] == 'solved'
            group['errors'] += row['result'] == 'error'
            levels[str(row['context_level']) if row['context_level'] is not None else 'disabled'] += 1
            latency.append({'ts': row['ts'], 'elapsed_sec': row['elapsed_sec'],
                            'seconds': row['latency_sec'], 'result': row['result']})
        cumulative.append({'ts': row['ts'], 'elapsed_sec': row['elapsed_sec'], 'calls': count, 'tokens': total})
    return {'recorded_subtotal': subtotal, 'records': len(records), 'calls': len(calls), 'tokens': tokens,
            'results': {key: results[key] for key in ('solved', 'unsolved', 'error')},
            'skip': decisions['skip'], 'defer': decisions['defer'],
            'dictionary': {'attempts': decisions['dict'], 'solved': sum(r['decision'] == 'dict' and r['result'] == 'solved' for r in records)},
            'solved_roadblocks': len(solved), 'cost_usd': cost, 'cost_reason': cost_reason,
            'normalized_cost_usd': None if cost_reason else estimate(tokens, 'normalized'),
            'price_date': PRICE_DATE, 'tokens_per_solved': tokens['total'] / len(solved) if solved else None,
            'average_tokens_per_call': tokens['total'] / len(calls) if calls else None,
            'cost_per_solved_usd': cost / len(solved) if cost is not None and solved else None,
            'cost_per_hour_usd': cost * 3600 / duration_sec
            if cost is not None and number(duration_sec) and duration_sec > 0 else None,
            'wait_sec': sum(r['wait_sec'] for r in calls), 'roadblocks': dict(roadblocks) if len(run_ids) == 1 else {},
            'context_levels': dict(levels), 'latency': latency, 'cumulative': cumulative}
