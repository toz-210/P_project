"""
Records LLM calls and skip/defer decisions in llm_calls.jsonl, one JSON object
per line, in the format of project_docs/log_format.md.

A call whose generated seed was saved is kept pending until its result is
known: AFL imports the seed (`sync:agent,src:<id>` in the master queue) ->
solved, or the result timeout passes -> unsolved. Failed calls are written at
once with result "error". Every line is flushed as soon as it is written.

A pending call may carry an `on_result(result)` callback (method 2 counts
failures with it). It runs after the record is written and outside this
module's lock, and it is not called for calls flushed when the run ends.
"""
import datetime
import json
import logging
import os
import threading
import time
from typing import Callable, Optional

FIELDS = ("ts", "elapsed_sec", "run_id", "roadblock", "decision", "reason", "model",
          "input_tokens", "output_tokens", "prompt_lines", "latency_sec", "wait_sec",
          "result", "new_edges", "cache_write_tokens", "cache_read_tokens", "context_level")

_lock = threading.RLock()
_log_path: Optional[str] = None
_run_id: Optional[str] = None
_source_code_dir: Optional[str] = None
_fuzzer_stats: Optional[str] = None
_agent_start_time: float = time.time()
_fuzzer_start_time: Optional[float] = None
# agent seed id -> (record, wall time the call ended, on_result callback or None)
_pending: dict = {}
# other seeds of the same call (method 5 queues several) -> the seed id in _pending
_alias: dict = {}
# seed id in _pending -> its other seeds
_group: dict = {}


def init(log_path: str, run_id: str, source_code_dir: Optional[str] = None,
         fuzzer_stats: Optional[str] = None, agent_start_time: Optional[float] = None) -> None:
    global _log_path, _run_id, _source_code_dir, _fuzzer_stats, _agent_start_time, _fuzzer_start_time
    with _lock:
        _log_path = log_path
        _run_id = run_id
        _source_code_dir = source_code_dir
        _fuzzer_stats = fuzzer_stats
        _agent_start_time = agent_start_time if agent_start_time is not None else time.time()
        _fuzzer_start_time = None
        _pending.clear()
        _alias.clear()
        _group.clear()


def _start_time() -> float:
    """
    Start of the run: `start_time` in AFL's fuzzer_stats, or the agent's start
    when that file cannot be read (yet).
    """
    global _fuzzer_start_time
    if _fuzzer_start_time is None and _fuzzer_stats:
        try:
            with open(_fuzzer_stats, "r") as f:
                for line in f:
                    if line.startswith("start_time"):
                        _fuzzer_start_time = float(line.split(":", 1)[1].strip())
                        break
        except (OSError, ValueError):
            pass
    return _fuzzer_start_time if _fuzzer_start_time is not None else _agent_start_time


def roadblock_from_cond_key(cond_key: Optional[str]) -> Optional[str]:
    """
    `/abs/src/dir/file.c:123` -> `file.c:123` relative to the source code dir.
    """
    if not cond_key:
        return None
    path, sep, line = cond_key.rpartition(":")
    if not sep:
        return cond_key
    if _source_code_dir and os.path.isabs(path):
        root = os.path.abspath(_source_code_dir)
        if os.path.commonpath([root, os.path.abspath(path)]) == root:
            path = os.path.relpath(path, root)
    return f"{path}:{line}"


def make_record(roadblock: Optional[str], decision: str, reason: Optional[str],
                event_time: Optional[float] = None, **values) -> dict:
    """
    A record with every field present: missing numbers are 0, missing text is null.
    `event_time` (wall clock) gives ts and elapsed_sec: the end of the call, or
    the moment of a skip/defer decision.
    """
    event_time = time.time() if event_time is None else event_time
    record = {
        "ts": datetime.datetime.fromtimestamp(event_time).astimezone().isoformat(timespec="milliseconds"),
        "elapsed_sec": round(max(0.0, event_time - _start_time()), 3),
        "run_id": _run_id,
        "roadblock": roadblock,
        "decision": decision,
        "reason": reason,
        "model": None,
        "input_tokens": 0,
        "output_tokens": 0,
        "prompt_lines": 0,
        "latency_sec": 0,
        "wait_sec": 0,
        "result": None,
        "new_edges": 0,
        "cache_write_tokens": 0,
        "cache_read_tokens": 0,
        # method 2's context level; null while method 2 is off
        "context_level": None,
    }
    for key, value in values.items():
        if key not in record:
            raise KeyError(f"unknown llm_calls.jsonl field: {key}")
        if value is not None:
            record[key] = value
    return record


def write_record(record: dict) -> None:
    """
    Append one record and flush it. A failure to write is logged, never raised.
    """
    with _lock:
        if not _log_path:
            logging.warning("llm_calls.jsonl is not initialised; record dropped")
            return
        try:
            with open(_log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({k: record.get(k) for k in FIELDS}, ensure_ascii=False) + "\n")
                f.flush()
        except OSError as e:
            logging.error(f"Failed to write llm_calls.jsonl: {e}")


def add_pending(seed_id: int, record: dict, call_end_time: Optional[float] = None,
                on_result: Optional[Callable[[str], None]] = None,
                extra_seed_ids: tuple = ()) -> None:
    """
    Keep a call whose seed `id:<seed_id>` was saved until AFL's verdict is known.
    `extra_seed_ids`: other seeds the same call saved; AFL importing any of
    them settles the call, once.
    """
    with _lock:
        _pending[int(seed_id)] = (record, time.time() if call_end_time is None else call_end_time,
                                  on_result)
        extra = [int(s) for s in extra_seed_ids]
        if extra:
            _group[int(seed_id)] = extra
            for s in extra:
                _alias[s] = int(seed_id)


def _pop_pending(seed_id: int):
    """Remove and return the pending entry of seed_id's call (lock held)."""
    entry = _pending.pop(seed_id, None)
    for s in _group.pop(seed_id, []):
        _alias.pop(s, None)
    return entry


def _notify(callbacks: list) -> None:
    for on_result, result in callbacks:
        try:
            on_result(result)
        except Exception as e:
            logging.error(f"Result callback failed: {e}")


def pending_count() -> int:
    with _lock:
        return len(_pending)


def resolve_imported(seed_id: int, imported_at: Optional[float] = None,
                     timeout_sec: Optional[float] = None) -> bool:
    """
    AFL imported agent seed `id:<seed_id>`. The call is solved if the import
    happened within the result timeout, otherwise unsolved. Returns whether a
    pending call was found.
    """
    with _lock:
        seed_id = _alias.get(int(seed_id), int(seed_id))
        entry = _pop_pending(seed_id)
        if entry is None:
            return False
        record, call_end_time, on_result = entry
        late = (timeout_sec is not None and imported_at is not None
                and imported_at - call_end_time > timeout_sec)
        record["result"] = "unsolved" if late else "solved"
        write_record(record)
    if on_result is not None:
        _notify([(on_result, record["result"])])
    return True


def expire_pending(timeout_sec: float, now: Optional[float] = None) -> int:
    """
    Record pending calls older than `timeout_sec` as unsolved. Returns how many.
    """
    now = time.time() if now is None else now
    callbacks = []
    with _lock:
        expired = [sid for sid, (_, end, _) in _pending.items() if now - end > timeout_sec]
        for sid in sorted(expired):
            record, _, on_result = _pop_pending(sid)
            record["result"] = "unsolved"
            write_record(record)
            if on_result is not None:
                callbacks.append((on_result, "unsolved"))
    _notify(callbacks)
    return len(expired)


def flush_pending() -> int:
    """
    Record every pending call as unsolved (the run is ending). Returns how many.
    """
    with _lock:
        count = len(_pending)
        for sid in sorted(_pending):
            record = _pending[sid][0]
            record["result"] = "unsolved"
            write_record(record)
        _pending.clear()
        _alias.clear()
        _group.clear()
        return count
