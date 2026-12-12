"""Offline queue inventory and M5 configuration annotations."""
import re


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
        for entry in queue.iterdir():
            if entry.name == '.state' and entry.is_dir():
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


def import_summary(root, metrics, valid_log):
    count, reason = count_imports(root)
    calls = metrics['calls'] if valid_log and metrics else None
    cost = metrics['cost_usd'] if metrics else None
    return {'agent_imports': count, 'inventory_warning': reason,
            'imports_per_call': count / calls if calls and count is not None else None,
            'usd_per_import': cost / count if count and cost is not None else None,
            'exact_successes': None, 'incidental_successes': None,
            'interpretation': 'Direct sync:agent queue entries per recorded call are a run-level ratio, not a success rate. No call-to-input mapping or target verdict.'}
