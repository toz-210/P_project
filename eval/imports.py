"""Offline queue inventory and M5 configuration annotations."""
import json
import os
import re

from .log_reader import number, timestamp, unique_object


def configuration(meta, provenance=None):
    methods = meta.get('methods')
    methods = methods if isinstance(methods, dict) else {}
    m5 = methods.get('m5') is True
    only = (meta.get('fuzzer') == 'smart' and m5 and
            all(methods.get('m' + str(i)) is False for i in range(1, 5))
            and not set(methods) - {'m1', 'm2', 'm3', 'm4', 'm5'})
    params = provenance.get('explicit_parameters') if isinstance(provenance, dict) else None
    override = params.get('MIN_CALL_INTERVAL_SEC') if isinstance(params, dict) else None
    return {'m5_only': only, 'm5_enabled': m5, 'interval_override': override,
            'inferred_default_sec': 30 if m5 and override is None else None,
            'observed_interval_sec': None}


def count_imports(root):
    if root is None:
        return None, 'No associated run directory'
    queue = root / 'master/queue'
    ids, names = set(), set()
    count = 0
    try:
        with os.scandir(queue) as entries:
            for entry in entries:
                if entry.name == '.state' and entry.is_dir(follow_symlinks=False):
                    continue
                match = re.match(r'^id:([0-9]+),', entry.name)
                if not match or entry.is_symlink() or not entry.is_file():
                    return None, 'Incomplete or nonstandard AFL queue inventory'
                if match[1] in ids:
                    return None, 'Duplicate AFL queue ID'
                ids.add(match[1])
                names.add(entry.name)
                suffix = entry.name[match.end():]
                if re.match(r'^sync:agent,src:[0-9]+(?:,|$)', suffix):
                    count += 1
                elif suffix.startswith('sync:agent,'):
                    return None, 'Malformed agent queue name'
        snapshot = root / 'queue_times.tsv'
        if snapshot.exists():
            rows = snapshot.read_text(encoding='utf-8').splitlines()
            listed = [row.split('\t', 1)[0] for row in rows[1:]]
            if (not rows or rows[0] != 'name\tmtime' or set(listed) != names or len(listed) != len(names)):
                return None, 'Queue inventory and timestamp snapshot disagree'
    except (OSError, UnicodeError):
        return None, 'AFL queue unavailable'
    if not ids:
        return None, 'Empty AFL queue'
    return count, None


def import_summary(root, metrics, valid_log, m5_log=None):
    count, reason = count_imports(root)
    calls = metrics['calls'] if valid_log and metrics else None
    cost = metrics['cost_usd'] if metrics else None
    result = {'agent_imports': count, 'inventory_warning': reason,
            'imports_per_call': count / calls if calls and count is not None else None,
            'usd_per_import': cost / count if count and cost is not None else None,
            'exact_successes': None, 'incidental_successes': None,
            'interpretation': 'Direct sync:agent queue entries per recorded call are a run-level ratio, not a success rate. No call-to-input mapping or target verdict.'}
    if m5_log and calls and count is not None:
        try:
            result['linked'] = linked_queue(root, m5_log, count)
            result['interpretation'] = 'Final queue associations only. No target verdict or change to logged P3.'
        except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            result['link_warning'] = f'M5 link data unavailable: {exc}'
    return result


def named_m5_rep(path, meta):
    """Only the named M5 series with corroborating producer identity is eligible."""
    match = re.fullmatch(r'm5_([0-9]{2})', path.name)
    if (match and path.parent.name == 'smart' and path.parent.parent.name == meta.get('target')
            and configuration(meta)['m5_only'] and 'rep' in meta and meta['rep'] is None
            and meta.get('run_id') == f"{meta['target']}-smart-{path.name}"):
        return int(match[1])
    return None


def call_metadata(root, log):
    """Match saved calls in completion order, independent of JSONL write order."""
    calls = [r for r in log.records if r['decision'] == 'call']
    files = sorted((root / 'agent/llm_io').glob('call_*_meta.json'))
    if len(files) != len(calls):
        raise ValueError('metadata count does not match calls')
    ends = [timestamp(r['ts']) for r in calls]
    if len(set(ends)) != len(ends):
        raise ValueError('ambiguous call timestamps')
    for index, (file, end, call) in enumerate(zip(files, ends, calls), 1):
        if file.is_symlink() or file.name != f'call_{index:06d}_meta.json':
            raise ValueError('unexpected call file')
        meta = json.loads(file.read_text(encoding='utf-8'), object_pairs_hook=unique_object)
        if (not isinstance(meta, dict) or type(meta.get('call_id')) is not int
                or meta['call_id'] != index or not number(meta.get('end_time'))
                or abs(meta['end_time'] - end) > .00101):
            raise ValueError('call identity or completion time mismatch')
        yield index, call, meta


def seed_ids(meta):
    """An explicit plural list takes precedence, including malformed lists."""
    if 'agent_seed_ids' in meta:
        ids = meta['agent_seed_ids']
        if (not isinstance(ids, list) or not ids or
                ('agent_seed_id' in meta and (type(meta['agent_seed_id']) is not int
                                              or meta['agent_seed_id'] != ids[0]))):
            raise ValueError('missing or inconsistent seed list')
    elif meta.get('agent_seed_id') is not None:
        ids = [meta['agent_seed_id']]
    else:
        return []
    if any(type(i) is not int or i < 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('invalid or repeated agent ID')
    return ids


def linked_queue(root, log, count, *, evidence=None):
    """Audit final queue IDs. Collect timestamps only for an offline review."""
    owners, ends = {}, {}
    for index, call, meta in call_metadata(root, log):
        if evidence is not None:
            ends[index] = meta['end_time']
        ids = seed_ids(meta)
        if not ids and call['result'] != 'error':
            raise ValueError('missing or inconsistent seed list')
        for seed in ids:
            if seed in owners:
                raise ValueError('invalid or repeated agent ID')
            owners[seed] = index
    queued = {}
    for file in (root / 'agent/queue').iterdir():
        match = re.match(r'^id:([0-9]+),', file.name)
        if not match or file.is_symlink() or not file.is_file() or int(match[1]) in queued:
            raise ValueError('ambiguous agent queue')
        queued[int(match[1])] = file
    if queued.keys() != owners.keys():
        raise ValueError('agent queue differs from metadata')
    imported, cov = set(), set()
    for file in (root / 'master/queue').iterdir():
        match = re.match(r'^id:[0-9]+,sync:agent,src:([0-9]+)(?:,|$)', file.name)
        if match:
            seed = int(match[1])
            if seed not in owners or seed in imported:
                raise ValueError('unknown or repeated source ID')
            imported.add(seed)
            if evidence is not None:
                owner = owners[seed]
                evidence[seed] = (owner, ends[owner], queued[seed].stat().st_mtime_ns, file.stat().st_mtime_ns)
            if '+cov' in file.name.split(','):
                cov.add(seed)
    if len(imported) != count:
        raise ValueError('queue changed during audit')
    return {'queued_ids': len(queued), 'import_calls': len({owners[i] for i in imported}),
            'cov_inputs': len(cov), 'cov_calls': len({owners[i] for i in cov})}
