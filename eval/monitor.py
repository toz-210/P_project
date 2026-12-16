"""Read-only B3 display data. B1/B2 and B6 continue to use validated JSONL."""
import json
import os
import re
import stat

from .imports import seed_ids
from .log_reader import number, timestamp, unique_object
from .metrics import timeout_meta
from .pricing import estimate, MODEL, PRICES


def bounded(path, limit):
    """Read at most limit bytes from a regular, non-linked directory entry."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('unsafe entry')
        return stream.read(limit), info


def crash_list(root, start, calc):
    folder = root / 'master/crashes'
    if folder.is_symlink() or folder.parent.is_symlink():
        return None
    try:
        files = sorted(p for p in folder.iterdir() if re.fullmatch(r'id:\d+(?:,.*)?', p.name)
                       and not p.is_symlink() and p.is_file() and p.stat().st_nlink == 1)
        items = []
        for path in files[-100:]:
            data, info = bounded(path, 512)
            when = info.st_mtime
            text = data.decode('utf-8', errors='replace')
            readable = calc and all(ch.isprintable() or ch in '\r\n\t' for ch in text) and '�' not in text
            items.append(dict(name=path.name, epoch=when, size=info.st_size,
                              elapsed_sec=when-start if start is not None and when >= start else None,
                              truncated=info.st_size > len(data), encoding='UTF-8' if readable else 'HEX',
                              preview=text if readable else data.hex(' ')))
        return dict(count=len(files), items=items)
    except (OSError, ValueError):
        return None


def usage(detail):
    # Unlike JSONL, the raw CLI input field EXCLUDES both cache components.
    u = detail.get('usage')
    keys = ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')
    if not isinstance(u, dict):
        return None
    if not u and timeout_meta(detail):
        # A raw empty response cannot prove zero usage without the JSONL record.
        return None
    if not all(type(u.get(k)) is int and 0 <= u[k] < 2**53 for k in keys):
        return None
    return dict(zip(('uncached','cache_write','cache_read','output'), (u[k] for k in keys)))


def live_calls(root, start, duration, meta, log, metrics, inventory):
    folder = root / 'agent/llm_io'
    if folder.is_symlink() or folder.parent.is_symlink():
        return {'source': 'partial', 'partial': True}
    files = sorted(folder.glob('call_*_meta.json'))
    if not files:
        fallback = {'source': 'jsonl'}
        if inventory.get('agent_imports') is not None:
            fallback['cov_inputs'], fallback['cov_calls'] = cov_counts(root, {})
        return fallback
    owners, records, seen = {}, [], set()
    missing, linked = 0, True
    verified = {timestamp(r['ts']) for r in log.records
                if (r['run_id'], r['ts']) in log.confirmed_timeouts}
    for file in files:
        try:
            raw, info = bounded(file, 262144)
            d = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
            i, end = d['call_id'], d['end_time']
            if (len(raw) != info.st_size or type(i) is not int or i < 1 or i in seen
                    or file.name != f'call_{i:06d}_meta.json' or not number(end)
                    or (start is not None and end < start)):
                raise ValueError('ambiguous identity')
            seen.add(i)
            tokens = usage(d)
            known = d.get('model') == MODEL and meta.get('model') in (None, MODEL)
            if timeout_meta(d) and any(abs(end - t) <= .00101 for t in verified):
                tokens, known = dict.fromkeys(PRICES, 0), True
            records.append((end, i, tokens, known))
            try:
                for seed in seed_ids(d):
                    if seed in owners:
                        linked = False
                    owners[seed] = i
            except ValueError:
                linked = False
        except (OSError, KeyError, TypeError, ValueError, RecursionError, OverflowError):
            missing += 1
    complete = bool(records) and not missing and len(seen) == max(seen)
    totals = dict.fromkeys(PRICES, 0)
    points = []
    priced = complete
    for end, _, tokens, known in sorted(records):
        if tokens is None:
            complete = False
        priced = priced and known and complete
        if tokens:
            for k in PRICES:
                totals[k] += tokens[k]
        if priced and start is not None:
            points.append(dict(elapsed_sec=end-start, usd=estimate(totals, 'project_5m')))
    totals.update(input=sum(totals[k] for k in ('uncached','cache_write','cache_read')),
                  total=sum(totals.values()))
    calls = len(records) or None
    cost = estimate(totals, 'project_5m') if priced else None
    cov_inputs, cov_calls = (cov_counts(root, owners if linked else {})
                             if inventory.get('agent_imports') is not None else (None, None))
    mismatch = (bool(meta.get('end_ts')) and metrics is not None and
                (metrics['calls'] != calls or metrics['tokens'] != totals or metrics['cost_usd'] != cost))
    return dict(source='meta', partial=not priced, missing=missing, mismatch=mismatch,
                calls=calls, tokens=totals if complete else None, cost_usd=cost,
                average_tokens_per_call=totals['total']/calls if complete else None,
                cost_per_hour_usd=cost*3600/duration if duration and priced else None,
                curve=points if priced else [], cov_calls=cov_calls, cov_inputs=cov_inputs)


def cov_counts(root, owners):
    try:
        src = [int(m[1]) for f in (root/'master/queue').iterdir()
               if (m := re.match(r'^id:\d+,sync:agent,src:(\d+)(?:,|$)', f.name))
               and '+cov' in f.name.split(',') and not f.is_symlink() and f.is_file()]
        if len(set(src)) == len(src):
            calls = len({owners[s] for s in src}) if set(src) <= owners.keys() else None
            return len(src), calls
    except OSError:
        pass
    return None, None
