"""Run-scoped descriptive usage; reuse the approved C1 pricing implementation."""
from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal
from math import ceil
from statistics import mean, median

from .metrics import summarize
from .log_reader import timestamp


def usage_analysis(log, pricing_allowed=True):
    """Never pool roadblocks across runs or repair invalid pricing by subsetting."""
    full = summarize(log)
    priced = bool(pricing_allowed and full and full['cost_usd'] is not None)
    by_run = defaultdict(list)
    for row in log.records:
        by_run[row['run_id']].append(row)
    runs = []
    for run_id, rows in sorted(by_run.items()):
        calls = [r for r in rows if r['decision'] == 'call']
        total = full['cost_usd'] if priced else None

        def group(items):
            m = summarize(replace(log, records=items))
            tokens = m['tokens'] if m else dict.fromkeys(
                ('input', 'output', 'total', 'uncached', 'cache_write', 'cache_read'), 0)
            cost = (m['cost_usd'] if m else 0.0) if priced else None
            inputs = [r['input_tokens'] for r in items]
            outputs = [r['output_tokens'] for r in items]
            used = [i + o for i, o in zip(inputs, outputs)]
            return {'calls': len(items), 'tokens': tokens, 'cost_usd': cost,
                    'cost_share': cost / total if cost is not None and total else None,
                    'input_mean': mean(inputs) if inputs else None,
                    'input_median': median(inputs) if inputs else None,
                    'output_mean': mean(outputs) if outputs else None,
                    'output_median': median(outputs) if outputs else None,
                    'total_mean': mean(used) if used else None,
                    'total_median': median(used) if used else None,
                    'results': {k: sum(r['result'] == k for r in items)
                                for k in ('solved', 'unsolved', 'error')}}

        road_calls, level_calls = defaultdict(list), defaultdict(list)
        for r in calls:
            road_calls[r['roadblock']].append(r)
            level_calls['null' if r['context_level'] is None else str(r['context_level'])].append(r)
        solved = {r['roadblock'] for r in rows if r['result'] == 'solved'}
        roads = []
        for road in sorted({r['roadblock'] for r in rows}):
            items = road_calls[road]
            levels = defaultdict(list)
            batches = defaultdict(list)
            for r in items:
                levels['null' if r['context_level'] is None else str(r['context_level'])].append(r)
                batches[timestamp(r['ts'])].append(r)
            total_used, total_cost, timeline = 0, Decimal(0), []
            for ts, batch in sorted(batches.items()):
                metrics = group(batch)
                total_used += metrics['tokens']['total']
                if priced:
                    total_cost += Decimal(str(metrics['cost_usd']))
                timeline.append({'call_end_epoch': ts, 'calls_at_timestamp': len(batch),
                                 'context_levels': sorted({'null' if r['context_level'] is None
                                                           else str(r['context_level']) for r in batch}),
                                 'cumulative_tokens': total_used,
                                 'cumulative_cost_usd': float(total_cost) if priced else None})
            roads.append({'run_id': run_id, 'roadblock': road, **group(items),
                          'recorded_solved': road in solved,
                          'additional_recorded_calls': max(0, len(items) - 1),
                          'levels': {k: group(v) for k, v in sorted(levels.items())},
                          'call_end_cumulative': timeline})
        ranked = sorted((r for r in roads if r['calls']),
                        key=lambda r: (-r['tokens']['total'], r['roadblock']))
        used = [r['tokens']['total'] for r in ranked]
        total_tokens = sum(used)
        def top(n):
            selected = ranked[:n]
            tokens = sum(r['tokens']['total'] for r in selected)
            return {'roadblocks': [{'roadblock': r['roadblock'], 'tokens': r['tokens']['total']}
                                   for r in selected], 'count': len(selected), 'tokens': tokens,
                    'token_share': tokens / total_tokens if total_tokens else None}
        known_levels = [{r['context_level'] for r in items if r['context_level'] is not None}
                        for items in road_calls.values() if items]
        eligible = sum(bool(s) for s in known_levels)
        multi = sum(len(s) > 1 for s in known_levels)
        runs.append({'run_id': run_id, 'totals': group(calls), 'roadblocks': roads,
                     'concentration': {'denominator': 'roadblocks with at least one recorded call',
                         'rounding': 'ceil(fraction * roadblock_count); ties by roadblock name',
                         'top_5': top(5), 'top_10': top(10),
                         'top_10_percent': top(ceil(len(ranked) * .1)),
                         'top_20_percent': top(ceil(len(ranked) * .2)),
                         'mean': mean(used) if used else None, 'median': median(used) if used else None,
                         'max': max(used) if used else None},
                     'call_count_distribution': dict(sorted(Counter(r['calls'] for r in ranked).items())),
                     'additional_call_distribution': dict(sorted(Counter(r['additional_recorded_calls'] for r in ranked).items())),
                     'roadblock_outcomes': {
                         'recorded_solved': group([r for r in calls if r['roadblock'] in solved]),
                         'no_recorded_solution': group([r for r in calls if r['roadblock'] not in solved])},
                     'error_calls': group([r for r in calls if r['result'] == 'error']),
                     'levels': {k: {**group(v), 'no_recorded_solution': group(
                         [r for r in v if r['roadblock'] not in solved])} for k, v in sorted(level_calls.items())},
                     'multiple_known_levels': {'roadblocks': multi, 'eligible_roadblocks': eligible,
                                               'fraction': multi / eligible if eligible else None},
                     'unpriced_calls': 0 if priced else len(calls),
                     'unpriced_tokens': 0 if priced else total_tokens})
    return {'state': 'complete' if log.state == 'ok' and len(by_run) == 1 else 'partial_or_unavailable',
            'pricing_available': priced, 'pricing_reason': None if priced else (
                full['cost_reason'] if full and full['cost_reason'] else 'Pricing unavailable or disabled by associated metadata'),
            'rejected_records': log.rejected_records, 'repeated_records': log.repeated_records,
            'rejected_record_tokens': None, 'runs': runs,
            'rejected_missing_context_calls_by_run': log.missing_context_usage,
            'limitations': [
                'API equivalent cost, not a subscription payment.',
                'Roadblock solution means any recorded call/dict solved (AFL acceptance), not proven target-branch success.',
                'Outcome categories partition calls by roadblock; error calls overlap those categories and must not be added again.',
                'Readable records only. No recorded solution is not proof of impossibility or a final verdict for a live/incomplete run.',
                'Call-end timestamp batches are not invocation/retry order; null context is unknown/disabled, never level 0.',
                'Missing required fields fail validation. Otherwise valid calls missing only context are reported separately without prices.',
                'Each input is one experiment. Mixed run IDs are separated for diagnostics and invalidate all pricing.']}
