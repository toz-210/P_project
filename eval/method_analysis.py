"""Descriptive recorded outcomes, never causal method-effect estimates."""
from collections import defaultdict
from statistics import mean, median
from dataclasses import replace
from .metrics import summarize
from .log_reader import timestamp, LogRead
from .usage_analysis import usage_analysis


def analyze_methods(log, duration_sec=None, pricing_allowed=True):
    run_ids = {r['run_id'] for r in log.records}
    if len(run_ids) > 1:
        result = analyze_methods(LogRead([], [], 'partial'), pricing_allowed=False)
        result['usage'] = usage_analysis(log, pricing_allowed=False)
        result['limitations'] += ' Mixed run IDs: pooled method diagnostics suppressed; inspect usage.runs.'
        return result
    rows = sorted(log.records, key=lambda r: timestamp(r['ts']))
    calls = [r for r in rows if r['decision'] == 'call']
    levels, roads = defaultdict(list), defaultdict(list)
    for row in calls:
        levels[str(row['context_level'])].append(row)
        roads[row['roadblock']].append(row)
    valid_cost = summarize(log)
    def group(items):
        value = summarize(replace(log, records=items))
        return {'calls': len(items), 'tokens': sum(r['input_tokens'] + r['output_tokens'] for r in items),
                'recorded_solved_rate': sum(r['result'] == 'solved' for r in items) / len(items) if items else None,
                'cost_usd': value['cost_usd'] if pricing_allowed and value and valid_cost and valid_cost['cost_usd'] is not None else None}
    deferred = {}
    for row in rows:
        if row['decision'] == 'defer':
            deferred.setdefault(row['roadblock'], row)
    followups = []
    for road, row in deferred.items():
        later = [r for r in calls if r['roadblock'] == road and timestamp(r['ts']) > timestamp(row['ts'])]
        followups.append({'roadblock': road, 'called': bool(later),
                          'recorded_solved': any(r['result'] == 'solved' for r in later),
                          'seconds_to_first_call_end': timestamp(later[0]['ts']) - timestamp(row['ts']) if later else None})
    dictionary = [r for r in rows if r['decision'] == 'dict']
    dict_solved = {r['roadblock'] for r in dictionary if r['result'] == 'solved'}
    called_roads = {r['roadblock'] for r in calls}
    return {'usage': usage_analysis(log, pricing_allowed), 'dictionary': {'attempts': len(dictionary), 'recorded_solved': len(dict_solved),
                           'solved_without_recorded_call': len(dict_solved - called_roads)},
            'deferred_called_fraction': sum(r['called'] for r in followups) / len(followups) if followups else None,
            'deferred_solved_fraction': sum(r['recorded_solved'] for r in followups) / len(followups) if followups else None,
            'context_levels': {k: group(v) for k, v in levels.items()},
            'roadblocks': {k: group(v) for k, v in roads.items()},
            'error_calls': group([r for r in calls if r['result'] == 'error']),
            'input_mean': mean([r['input_tokens'] for r in calls]) if calls else None,
            'input_median': median([r['input_tokens'] for r in calls]) if calls else None,
            'output_mean': mean([r['output_tokens'] for r in calls]) if calls else None,
            'output_median': median([r['output_tokens'] for r in calls]) if calls else None,
            'deferred': followups,
            'deferred_roadblocks': len(deferred),
            'deferred_called': sum(r['called'] for r in followups),
            'deferred_recorded_solved': sum(r['recorded_solved'] for r in followups),
            'not_called_in_available_log': sum(not r['called'] for r in followups),
            'tokens_per_hour': sum(r['input_tokens'] + r['output_tokens'] for r in calls) * 3600 / duration_sec if duration_sec else None,
            'limitations': 'Call-end timestamps and AFL-acceptance outcomes only; no causal savings, internal M2 verdicts or M3 misclassification inferred.'}
