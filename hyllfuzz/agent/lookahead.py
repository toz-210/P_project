"""
Method 4 (project_docs/design_lookahead.md): show, with a roadblock, the code
that follows its branch location in the same function, and ask for an input
that also passes the checks there. A roadblock tends to have more roadblocks
right behind it; these are not conditions yet (no input reaches them), so each
would otherwise cost its own call after its own plateau.

The code after the branch is cut from the source file: from the line after
the condition to the end of the enclosing function (where the brace depth
counted from the top of the file returns to 0, ignoring comments, strings and
characters), at most LOOKAHEAD_LINES lines.
It is appended to the slice under a marker comment; the prompt gets one
extra sentence (PROMPT_SENTENCE). With method 4 off nothing changes.
"""
import logging
import re
from typing import Optional

import globals

MARKER = "/* CODE AFTER THE BRANCH LOCATION (not reached yet) */"
PROMPT_SENTENCE = ("First make the input satisfy the assertion. If possible, make it also "
                   "pass the checks in the code after the branch location, shown at the end "
                   "of the sliced code.\n")

_NOISE = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|//[^\n]*')


def enabled() -> bool:
    return bool(globals.lookahead)


def max_lines(context_level: Optional[int]) -> int:
    if context_level is None:
        return globals.LOOKAHEAD_LINES[1]
    return globals.LOOKAHEAD_LINES[min(context_level, len(globals.LOOKAHEAD_LINES) - 1)]


def _braces(lines: list) -> list:
    """
    Per line, the brace depth change, ignoring comments, strings and chars.
    """
    text = "\n".join(lines)
    # block comments may span lines: blank them but keep the newlines
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    out = []
    for line in text.split("\n"):
        line = _NOISE.sub(" ", line)
        out.append(line.count("{") - line.count("}"))
    return out


def code_after(source_path: str, line_no: int, limit: int) -> Optional[str]:
    """
    Lines after `line_no` (1-based) to the end of its function, at most `limit`.
    None if the file cannot be read or nothing follows.
    """
    try:
        with open(source_path, "r", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError as e:
        logging.error(f"Lookahead cannot read {source_path}: {e}")
        return None
    index = line_no - 1
    if not 0 <= index < len(lines) - 1:
        return None
    deltas = _braces(lines)
    # nesting depth after the condition line, counted from the top of the file:
    # the enclosing function ends where it falls back to 0
    depth = sum(deltas[:index + 1])
    out = []
    for i in range(index + 1, len(lines)):
        if len(out) >= limit:
            break
        out.append(lines[i])
        depth += deltas[i]
        if depth <= 0:
            break
    text = "\n".join(out).rstrip()
    return text or None


def append_to_slice(sliced_code_path: str, cond_key: str,
                    context_level: Optional[int] = None) -> bool:
    """
    Append the code after the roadblock's branch to the slice file.
    Returns whether anything was appended.
    """
    path, _, line = cond_key.rpartition(":")
    if not line.isdigit():
        return False
    code = code_after(path, int(line), max_lines(context_level))
    if not code:
        return False
    with open(sliced_code_path, "a") as f:
        f.write(f"\n{MARKER}\n{code}\n")
    return True
