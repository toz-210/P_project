"""
Readers for the files the base fuzzer writes, for both AFL++ (the base fuzzer
of the experiments) and the original AFL 2.57b (kept for the auxiliary
experiment):

- `fuzzer_stats`: `key : value` lines. AFL++ renamed some keys
  (`last_path` -> `last_find`, `paths_total` -> `corpus_count`, ...).
- queue file names: AFL 2.57b `id:000006,sync:agent,src:000000`,
  AFL++ `id:000006,sync:agent,src:000000,+cov`; entries found by the fuzzer
  itself carry `,time:<ms>,execs:<n>` in AFL++.
"""
import re
from typing import Optional

# AFL++ name first, then the AFL 2.57b name
_LAST_FIND_KEYS = ("last_find", "last_path")

_SYNC_SRC = re.compile(r"(?:^|,)sync:([^,]+),src:(\d+)(?:,|$)")


def read_fuzzer_stats(path: str) -> dict:
    """
    `fuzzer_stats` as a dict of strings. A missing or unreadable file gives {}.
    """
    stats = {}
    try:
        with open(path, "r", errors="replace") as f:
            for line in f:
                key, sep, value = line.partition(":")
                if sep:
                    stats[key.strip()] = value.strip()
    except OSError:
        pass
    return stats


def _int_value(stats: dict, keys) -> Optional[int]:
    for key in keys:
        try:
            return int(stats[key])
        except (KeyError, ValueError):
            continue
    return None


def last_find_time(stats: dict) -> Optional[int]:
    """
    Epoch seconds of the last new queue entry (`last_find`, or `last_path`
    in AFL 2.57b); None when the file does not have it yet.
    """
    return _int_value(stats, _LAST_FIND_KEYS)


def start_time(stats: dict) -> Optional[int]:
    """
    Epoch seconds when the fuzzer started (`start_time`, same in both).
    """
    return _int_value(stats, ("start_time",))


def sync_source(name: str, party: str = "agent") -> Optional[int]:
    """
    The id of the `party` seed that a synced queue entry came from:
    `id:000006,sync:agent,src:000003[,+cov]` -> 3. None for other entries.
    """
    match = _SYNC_SRC.search(name)
    if not match or match.group(1) != party:
        return None
    return int(match.group(2))
