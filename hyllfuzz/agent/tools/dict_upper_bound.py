"""
Estimate how much method 1 (the dictionary stage) could replace the LLM, from
a run that saved its LLM prompts and answers (run.py --save_llm_io, or
SAVE_LLM_IO=1 scripts/run_one.sh hyllfuzz ...).

For each call whose answer AFL imported (solved), check whether the answer
contains a constant of the slice that the seed did not contain. That share is
an upper bound of the roadblocks the dictionary stage could solve: the LLM may
also have changed other bytes, and the stage has to guess where to put the
constant.

    python3 hyllfuzz/agent/tools/dict_upper_bound.py <out_dir> [--verbose]
"""
import argparse
import ast
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dict_stage  # noqa: E402

SLICE_START = "The sliced code is as follows:\n```"
SEED_START = "The provided input is as follows:\n```"


def _between(text: str, start: str, end: str):
    i = text.find(start)
    if i < 0:
        return None
    i += len(start)
    j = text.find(end, i)
    return text[i:j] if j >= 0 else None


def _as_bytes(text):
    if text is None:
        return None
    try:
        value = ast.literal_eval(text)
    except Exception:
        return text.encode("utf-8", "replace")
    if isinstance(value, str):
        return value.encode("utf-8", "replace")
    return value if isinstance(value, bytes) else None


def new_constants(slice_text: str, seed: bytes, answer: bytes) -> list:
    """
    Slice constants found in the answer but not in the seed. Numbers count in
    decimal text or as raw bytes of 2 or more bytes; strings of 2 or more bytes.
    """
    found = []
    for kind, value in dict_stage.extract_constants(slice_text, limit=10 ** 6):
        forms = dict_stage.encodings(kind, value)
        forms = [f for f in forms if len(f) >= 2]
        if any(f in answer and f not in seed for f in forms):
            found.append((kind, value))
    return found


def imported_seed_ids(out_dir: str) -> set:
    ids = set()
    for name in os.listdir(os.path.join(out_dir, "master", "queue")):
        m = re.search(r"sync:agent,src:(\d+)", name)
        if m:
            ids.add(int(m.group(1)))
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("out_dir")
    parser.add_argument("--verbose", action="store_true")
    a = parser.parse_args()

    io_dir = os.path.join(a.out_dir, "agent", "llm_io")
    metas = sorted(glob.glob(os.path.join(io_dir, "call_*_meta.json")))
    if not metas:
        sys.exit(f"no saved calls in {io_dir}: run with --save_llm_io (or SAVE_LLM_IO=1)")
    try:
        imported = imported_seed_ids(a.out_dir)
    except OSError:
        print("warning: no master/queue; solved calls cannot be told apart", file=sys.stderr)
        imported = set()

    calls = answered = solved = solved_with_const = answered_with_const = 0
    for meta_path in metas:
        calls += 1
        prefix = meta_path[:-len("_meta.json")]
        with open(meta_path) as f:
            meta = json.load(f)
        if "agent_seed_id" not in meta:
            continue
        answered += 1
        try:
            with open(prefix + "_prompt.txt", errors="replace") as f:
                prompt_text = f.read()
            with open(prefix + "_response.txt", errors="replace") as f:
                response = f.read()
        except OSError:
            continue
        slice_text = _between(prompt_text, SLICE_START, "```\n\n") or ""
        seed = _as_bytes(_between(prompt_text, SEED_START, "```\n\n")) or b""
        answer = _as_bytes(_between(response, "```my_answer: ", "```")) or b""
        consts = new_constants(slice_text, seed, answer)
        is_solved = meta["agent_seed_id"] in imported
        solved += is_solved
        answered_with_const += bool(consts)
        solved_with_const += bool(consts) and is_solved
        if a.verbose:
            print(f"call {meta.get('call_id')}: {meta.get('solving_target')} "
                  f"{'solved' if is_solved else 'unsolved'}, new constants: "
                  f"{[v for _, v in consts][:5]}")

    def pct(x, n):
        return f"{100.0 * x / n:.1f}%" if n else "n/a"
    print(f"saved calls: {calls}, with an input: {answered}, solved: {solved}")
    print(f"inputs using a new slice constant: {answered_with_const} ({pct(answered_with_const, answered)})")
    print(f"solved calls using a new slice constant: {solved_with_const} "
          f"({pct(solved_with_const, solved)} of solved) <- upper bound for method 1")


if __name__ == "__main__":
    main()
