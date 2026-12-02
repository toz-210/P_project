"""
Method 2: start each roadblock with a small code slice and widen it only after
failures; stop calling the LLM for a roadblock after a fixed number of failed
attempts (project_docs/design_context_escalation.md).

A roadblock is a condition key (`/abs/src/file.c:123`). Per roadblock we keep
the number of counted attempts, the context level of the next call, the agent
seeds still waiting for AFL's verdict, and whether it was skipped.

Outcomes of one call:
  - environment error (timeout, rate limit, CLI error, empty or broken CLI
    output): not counted, level unchanged, new calls pause for a cooldown
  - bad answer (no ```my_answer``` block or no usable input): counted, level + 1
  - input generated: pending until AFL imports it (solved: state reset) or the
    result timeout passes (unsolved: counted, level + 1)

The solver thread selects roadblocks and the tracker thread reports results,
so every access holds `_lock`. Log records are written after releasing it.
"""
import logging
import threading
import time
from typing import Optional

import globals
import llm_log

_lock = threading.Lock()
# cond_key -> _State
_states: dict = {}
# wall time until which no new call is started after an environment error
_cooldown_until: float = 0.0


class _State:
    __slots__ = ("attempts", "level", "pending", "skipped")

    def __init__(self):
        self.attempts = 0
        self.level = 0
        self.pending = set()
        self.skipped = False


def enabled() -> bool:
    return bool(globals.context_escalation)


def reset() -> None:
    """
    Forget every roadblock (tests).
    """
    global _cooldown_until
    with _lock:
        _states.clear()
        _cooldown_until = 0.0


def _state(cond_key: str) -> _State:
    state = _states.get(cond_key)
    if state is None:
        state = _states[cond_key] = _State()
    return state


def slice_args(level: int) -> list:
    """
    autobug flip-branch options for a context level.
    """
    spec = globals.CONTEXT_LEVELS[level]
    return ["--window", str(spec["window"]),
            "--context=" + ("true" if spec["context"] else "false"),
            "--tokens", str(spec["tokens"])]


def level_of(cond_key: str) -> int:
    with _lock:
        state = _states.get(cond_key)
        return state.level if state else 0


def attempts_of(cond_key: str) -> int:
    with _lock:
        state = _states.get(cond_key)
        return state.attempts if state else 0


def is_skipped(cond_key: str) -> bool:
    with _lock:
        state = _states.get(cond_key)
        return bool(state and state.skipped)


def excluded() -> set:
    """
    Roadblocks not to select now: waiting for a result, or skipped.
    """
    with _lock:
        return {k for k, s in _states.items() if s.pending or s.skipped}


def in_cooldown(now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    with _lock:
        return now < _cooldown_until


def _count_failure(cond_key: str) -> Optional[dict]:
    """
    One counted failure. Returns the skip record to write when the cap is
    reached (caller writes it after releasing the lock).
    """
    state = _state(cond_key)
    if state.skipped:
        return None
    state.attempts += 1
    state.level = min(state.level + 1, len(globals.CONTEXT_LEVELS) - 1)
    if state.attempts < globals.MAX_ROADBLOCK_ATTEMPTS:
        return None
    state.skipped = True
    logging.info(f"Skipping {cond_key} after {state.attempts} failed attempts")
    return llm_log.make_record(llm_log.roadblock_from_cond_key(cond_key),
                               "skip", "repeated_fail")


def _write(record: Optional[dict]) -> None:
    if record is not None:
        llm_log.write_record(record)


class Attempt:
    """
    One LLM attempt on a roadblock at the roadblock's current level. The prompt
    code reports what happened through the on_* methods; `outcome` keeps the
    last one ("slice_failed", "env_error", "bad_answer" or "generated").
    """

    def __init__(self, cond_key: str):
        self.cond_key = cond_key
        self.level = level_of(cond_key)
        self.outcome: Optional[str] = None

    def on_slice_failed(self) -> None:
        # no LLM call was made: nothing is counted
        self.outcome = "slice_failed"

    def on_env_error(self, kind: Optional[str] = None) -> None:
        global _cooldown_until
        self.outcome = "env_error"
        with _lock:
            _cooldown_until = max(_cooldown_until,
                                  time.time() + globals.llm_rate_limit_cooldown_sec)
        logging.info(f"LLM environment error ({kind}); not counted for {self.cond_key}")

    def on_bad_answer(self) -> None:
        self.outcome = "bad_answer"
        with _lock:
            record = _count_failure(self.cond_key)
        _write(record)

    def on_generated(self, seed_id: int) -> None:
        self.outcome = "generated"
        with _lock:
            _state(self.cond_key).pending.add(int(seed_id))

    def on_result(self, seed_id: int, result: str) -> None:
        """
        AFL's verdict on the seed `id:<seed_id>`: "solved" or "unsolved".
        """
        record = None
        with _lock:
            state = _state(self.cond_key)
            state.pending.discard(int(seed_id))
            if result == "solved":
                # a condition with branches left may be selected again: a new target
                state.attempts = 0
                state.level = 0
                state.skipped = False
            else:
                record = _count_failure(self.cond_key)
        _write(record)
