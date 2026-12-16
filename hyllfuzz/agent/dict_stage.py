"""
Method 1: a no-cost stage before the LLM (project_docs/design_dictionary_stage.md).

For a roadblock, take the constants of its code slice (numbers, characters,
strings; those on the branch line first), put them into the seed at likely
places, run each candidate on the AutoTrace build (input_probe.run_input) and
keep the first one that takes a branch of the condition not covered so far.
That candidate goes to the agent queue like an LLM answer and is logged as
`decision: "dict"`; AFL's import decides solved/unsolved as for LLM calls. If
no candidate flips the branch, an unsolved `dict` line is written and the LLM
is called as before. Each roadblock gets this stage once.

Run alone (no fuzzer) to try it on one slice and seed:
    python3 dict_stage.py --slice SLICED_CODE.c --seed SEED [--show]
    python3 dict_stage.py --slice ... --seed ... --cond /src/f.c:42 \
        --analyzer AutoBug/autobug --source-dir SRC --subject BIN.autotrace [--args "@@"]
"""
import argparse
import logging
import re
import struct
import threading
import time
from typing import Optional

import globals
import input_probe
import llm_log

_lock = threading.Lock()
_tried: set = set()       # roadblocks that had the stage
_pending: set = set()     # roadblocks whose dict seed waits for AFL's verdict


def enabled() -> bool:
    return bool(globals.dictionary_stage)


def reset() -> None:
    with _lock:
        _tried.clear()
        _pending.clear()


def is_tried(cond_key: str) -> bool:
    with _lock:
        return cond_key in _tried


def excluded() -> set:
    with _lock:
        return set(_pending)


# ---------------------------------------------------------------- constants

_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
_CHAR = re.compile(r"'((?:[^'\\\n]|\\.){1,4})'")
_NUMBER = re.compile(r"(?<![\w.])(0[xX][0-9a-fA-F]+|\d+)[uUlL]*(?![\w.])")
_ESCAPES = {"n": 10, "t": 9, "r": 13, "0": 0, "a": 7, "b": 8, "f": 12, "v": 11,
            "\\": 92, "'": 39, '"': 34, "?": 63}


def _unescape(text: str) -> bytes:
    out = bytearray()
    i = 0
    while i < len(text):
        c = text[i]
        if c != "\\" or i + 1 >= len(text):
            out += c.encode("utf-8", "replace")
            i += 1
            continue
        n = text[i + 1]
        if n == "x":
            m = re.match(r"[0-9a-fA-F]{1,2}", text[i + 2:])
            if m:
                out.append(int(m.group(0), 16))
                i += 2 + len(m.group(0))
                continue
        m = re.match(r"[0-7]{1,3}", text[i + 1:])
        if m and n in "01234567":
            out.append(int(m.group(0), 8) & 0xFF)
            i += 1 + len(m.group(0))
            continue
        out.append(_ESCAPES.get(n, ord(n) & 0xFF))
        i += 2
    return bytes(out)


def extract_constants(slice_text: str, limit: Optional[int] = None) -> list:
    """
    Constants of a code slice as ("str", bytes) or ("int", int), without
    duplicates, those on the `/* BRANCH LOCATION */` line first. 0 and 1 are
    left out (they are everywhere and AFL finds them anyway).
    """
    limit = globals.DICT_MAX_CONSTANTS if limit is None else limit
    branch_lines = [l for l in slice_text.splitlines() if "BRANCH LOCATION" in l]
    code = _COMMENT.sub(" ", slice_text)
    branch_code = _COMMENT.sub(" ", "\n".join(branch_lines))
    found = []
    seen = set()

    def add(kind, value):
        if (kind, value) not in seen:
            seen.add((kind, value))
            found.append((kind, value))

    for text in (branch_code, code):
        for m in _STRING.finditer(text):
            value = _unescape(m.group(1))
            if 0 < len(value) <= 64:
                add("str", value)
        for m in _CHAR.finditer(text):
            value = _unescape(m.group(1))
            if len(value) == 1:
                add("str", value)
        stripped = _STRING.sub(" ", _CHAR.sub(" ", text))
        for m in _NUMBER.finditer(stripped):
            value = int(m.group(1), 16 if m.group(1)[:2].lower() == "0x" else 10)
            if value > 1 and value < 2 ** 64:
                add("int", value)
    return found[:limit]


def encodings(kind: str, value) -> list:
    """
    Byte forms of a constant: the string itself; for numbers the decimal text
    and little/big-endian raw bytes of the sizes the value fits in.
    """
    if kind == "str":
        return [value]
    forms = [str(value).encode()]
    for size, fmt in ((1, "B"), (2, "H"), (4, "I"), (8, "Q")):
        if value < 2 ** (8 * size):
            forms.append(struct.pack("<" + fmt, value))
            if size > 1:
                forms.append(struct.pack(">" + fmt, value))
    return forms


# ---------------------------------------------------------------- candidates

_TEXT_NUMBER = re.compile(rb"-?\d+")
_TEXT_WORD = re.compile(rb"[A-Za-z_][A-Za-z0-9_]*")
_TEXT_QUOTED = re.compile(rb'"([^"\n]*)"')
_TEXT_BOUNDARY = re.compile(rb"[\s,:;=\[\]{}()<>]")


def is_text(data: bytes) -> bool:
    if not data:
        return True
    printable = sum(32 <= b < 127 or b in (9, 10, 13) for b in data)
    return printable / len(data) >= 0.9


def _replace(data: bytes, start: int, end: int, new: bytes) -> bytes:
    return data[:start] + new + data[end:]


def placements(seed: bytes, kind: str, value, per_constant: int) -> list:
    """
    Candidate inputs for one constant, most likely first.
    Text seeds: replace an existing token of the same kind (numbers by the
    decimal text, words and quoted strings by the string), insert at token
    boundaries. Binary seeds: overwrite where the seed has the constant's first
    byte, overwrite at the start, insert at the start, append. Both: the
    constant alone.
    """
    out = []
    forms = encodings(kind, value)
    if is_text(seed):
        if kind == "int":
            for m in list(_TEXT_NUMBER.finditer(seed))[:3]:
                out.append(_replace(seed, m.start(), m.end(), forms[0]))
        else:
            for m in list(_TEXT_QUOTED.finditer(seed))[:2]:
                out.append(_replace(seed, m.start(1), m.end(1), value))
            for m in list(_TEXT_WORD.finditer(seed))[:2]:
                out.append(_replace(seed, m.start(), m.end(), value))
        text_form = forms[0]
        for m in list(_TEXT_BOUNDARY.finditer(seed))[:2]:
            out.append(seed[:m.end()] + text_form + seed[m.end():])
        out.append(text_form + seed)
        out.append(seed + text_form)
        out.append(text_form)
    else:
        for form in forms:
            for pos in [i for i, b in enumerate(seed) if b == form[0]][:2]:
                out.append(_replace(seed, pos, pos + len(form), form))
            out.append(form + seed[len(form):])
            out.append(form + seed)
            out.append(seed + form)
        out.append(forms[0])
    unique = []
    for c in out:
        if c != seed and c not in unique:
            unique.append(c)
    return unique[:per_constant]


def candidates(seed: bytes, constants: list, limit: Optional[int] = None) -> list:
    """
    Up to `limit` candidates, taking constants in turn so that every constant
    gets its best placements before any gets its later ones.
    """
    limit = globals.DICT_MAX_CANDIDATES if limit is None else limit
    per = [placements(seed, k, v, limit) for k, v in constants]
    out, seen = [], set()
    for rank in range(max((len(p) for p in per), default=0)):
        for p in per:
            if rank < len(p) and p[rank] not in seen:
                seen.add(p[rank])
                out.append(p[rank])
                if len(out) >= limit:
                    return out
    return out


# ---------------------------------------------------------------- the stage

def find_flip(cond_key: str, seed: bytes, slice_text: str, covered: set,
              analyzer: str, source_code_dir: str, subject: str, args,
              prober: Optional[input_probe.Prober] = None) -> tuple:
    """
    Returns (candidate or None, number of candidates run). A candidate flips
    the roadblock if it takes a branch of `cond_key` outside `covered`.
    """
    cands = candidates(seed, extract_constants(slice_text))
    if not cands:
        return None, 0
    prober = prober or input_probe.Prober(analyzer, source_code_dir, subject, args, cond_key)
    # The seed reaches the condition and its branches are among `covered`, so a
    # candidate that the fast check finds on the seed's path flips nothing new.
    prober.set_seed(seed, seed_taken=frozenset(covered))
    tried = 0
    for cand in cands:
        tried += 1
        branches = prober.taken(cand)
        if branches and set(branches) - set(covered):
            return cand, tried
    return None, tried


def run_stage(cond_key: str, seed_path: str, slice_text: str, covered: set,
              analyzer: str, source_code_dir: str, subject: str, args,
              save_seed) -> bool:
    """
    The stage for one roadblock, once. `save_seed(data) -> agent seed id`
    writes a candidate to the agent queue. Returns True if a candidate was
    queued (the caller ends the round without calling the LLM).
    """
    with _lock:
        if cond_key in _tried:
            return False
        _tried.add(cond_key)
    try:
        with open(seed_path, "rb") as f:
            seed = f.read()
    except OSError:
        seed = b""
    start = time.time()
    prober = input_probe.Prober(analyzer, source_code_dir, subject, args, cond_key)
    found, tried = find_flip(cond_key, seed, slice_text, covered, analyzer,
                             source_code_dir, subject, args, prober=prober)
    roadblock = llm_log.roadblock_from_cond_key(cond_key)
    logging.info(f"Dictionary stage for {cond_key}: {tried} candidates in "
                 f"{time.time() - start:.1f} s, {'flipped' if found else 'no flip'} "
                 f"({prober.summary()})")
    record = llm_log.make_record(roadblock, "dict", "stalled")
    if found is None:
        record["result"] = "unsolved"
        llm_log.write_record(record)
        return False
    seed_id = save_seed(found)
    with _lock:
        _pending.add(cond_key)

    def on_result(result, cond=cond_key):
        with _lock:
            _pending.discard(cond)
    llm_log.add_pending(seed_id, record, on_result=on_result)
    return True


def main():
    parser = argparse.ArgumentParser(description="Try method 1 on one slice and seed.")
    parser.add_argument("--slice", required=True, help="SLICED_CODE.c from autobug flip-branch")
    parser.add_argument("--seed", required=True)
    parser.add_argument("--show", action="store_true", help="print constants and candidates")
    parser.add_argument("--cond", help="cond_key (/abs/src/file.c:line) to run the candidates")
    parser.add_argument("--analyzer")
    parser.add_argument("--source-dir")
    parser.add_argument("--subject", help="AutoTrace build")
    parser.add_argument("--args", default=None, help='program arguments, "@@" for the file')
    a = parser.parse_args()
    with open(a.slice, errors="replace") as f:
        slice_text = f.read()
    with open(a.seed, "rb") as f:
        seed = f.read()
    constants = extract_constants(slice_text)
    cands = candidates(seed, constants)
    print(f"{len(constants)} constants, {len(cands)} candidates "
          f"({'text' if is_text(seed) else 'binary'} seed)")
    if a.show or not a.cond:
        for kind, value in constants:
            print(f"  {kind}: {value!r}")
        for c in cands:
            print(f"  candidate: {c[:80]!r}")
    if a.cond:
        base = input_probe.run_input(a.analyzer, a.source_dir, a.subject, a.args, seed)
        covered = (base or {}).get(input_probe.norm_key(a.cond), frozenset())
        print(f"seed takes {sorted(covered) or 'nothing'} at {a.cond}")
        found, tried = find_flip(a.cond, seed, slice_text, covered, a.analyzer,
                                 a.source_dir, a.subject, a.args)
        print(f"ran {tried} candidates: " + (f"FLIPPED with {found[:80]!r}" if found else "no flip"))


if __name__ == "__main__":
    main()
