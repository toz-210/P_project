"""
Method 5 (project_docs/design_generator.md): ask the LLM for a small Python
program that generates inputs, instead of one input. The agent runs it to get
up to GEN_INPUTS varied inputs and queues all of them as agent seeds; AFL keeps
the ones that add coverage when it syncs them (GEN_QUEUE_ALL). One call still
writes one log line, settled by the first import of any of its seeds, so the
log format does not change. An offline check on 60 MuJS baseline prompts found
a new edge in 90% of the calls, against 35% for the original single input
(design_generator.md 7).

With GEN_QUEUE_ALL=0, or with method 2 on, the first version is used: run up to
GEN_CHECK_MAX inputs on the AutoTrace build and queue the first one that takes
an uncovered branch of the roadblock (or the first input if none does).

The program is code written by the LLM. It runs in a separate Python process
(`python3 -I`), in a temporary directory, with a minimal environment, a time
limit and, on Linux, CPU, memory and file-size limits. The network is not
blocked: run experiments in a VM or container.
"""
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, Optional

import globals
import input_probe

# replaces the two answer-format sentences of the original prompt
INSTRUCTION = (
    "Write a Python 3 program that generates new inputs based on the sliced code to satisfy "
    "the assertion. Please keep the same format with the given input. The program must define "
    "`generate(rng)`, which takes a `random.Random` and returns one input as bytes. It will be "
    "called many times with different seeds, so use `rng` to vary the parts of the input that "
    "may matter. Use only the Python standard library, and do not read files or use the network.\n"
    "Write your answer in the format: ```python\n<your program>\n```.\n\n"
)

ORIGINAL_INSTRUCTION = (
    "Generate a new input based on the sliced code to satisfy the assertion, and your answer "
    "should be the generated input. Please keep the same format with the given input.\n"
    "Write your answer in the consistent format: ```my_answer: <Put your answer here>```.\n\n"
)

RUNNER = r'''
import os, random, sys, traceback
sys.setrecursionlimit(10000)
program, out_dir, count, seed, max_bytes = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
namespace = {"__name__": "generator"}
with open(program) as f:
    code = f.read()
exec(compile(code, "generator.py", "exec"), namespace)
generate = namespace["generate"]
for i in range(count):
    try:
        data = generate(random.Random(seed + i))
    except Exception:
        traceback.print_exc(limit=1)
        continue
    if isinstance(data, str):
        data = data.encode("utf-8", "replace")
    if isinstance(data, (bytearray, memoryview)):
        data = bytes(data)
    if not isinstance(data, bytes) or len(data) > max_bytes:
        continue
    with open(os.path.join(out_dir, "%04d" % i), "wb") as f:
        f.write(data)
'''

_BLOCK = re.compile(r"```(?:python|py|python3)?[ \t]*\n(.*?)```", re.S)


def enabled() -> bool:
    return bool(globals.generator_mode)


def generator_prompt(original_prompt: str) -> str:
    """
    The original prompt with its answer instruction replaced (method 5).
    """
    if ORIGINAL_INSTRUCTION not in original_prompt:
        raise ValueError("original answer instruction not found in the prompt")
    return original_prompt.replace(ORIGINAL_INSTRUCTION, INSTRUCTION, 1)


def extract_program(response: str) -> Optional[str]:
    """
    The first code block of the response that defines generate(...).
    """
    for m in _BLOCK.finditer(response or ""):
        if re.search(r"^\s*def\s+generate\s*\(", m.group(1), re.M):
            return m.group(1)
    return None


def _limits():
    try:
        import resource
        t = globals.GEN_TIMEOUT_SEC
        resource.setrlimit(resource.RLIMIT_CPU, (t, t + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    except Exception:
        pass


def run_program(code: str, count: Optional[int] = None, seed: int = 0) -> list:
    """
    Run generate(rng) `count` times in a separate process; returns the distinct
    inputs it produced (possibly none). Never raises.
    """
    count = globals.GEN_INPUTS if count is None else count
    work = tempfile.mkdtemp(prefix="gen_")
    try:
        program = os.path.join(work, "generator.py")
        runner = os.path.join(work, "runner.py")
        out_dir = os.path.join(work, "out")
        os.makedirs(out_dir)
        with open(program, "w") as f:
            f.write(code)
        with open(runner, "w") as f:
            f.write(RUNNER)
        env = {"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "HOME": work}
        try:
            proc = subprocess.run(
                [sys.executable, "-I", runner, program, out_dir, str(count), str(seed),
                 str(globals.GEN_MAX_INPUT_BYTES)],
                cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, timeout=globals.GEN_TIMEOUT_SEC,
                preexec_fn=_limits if os.name == "posix" else None)
            if proc.returncode != 0:
                logging.info(f"Generator exited with {proc.returncode}: "
                             f"{proc.stderr.decode(errors='replace')[-300:]}")
        except subprocess.TimeoutExpired:
            logging.info("Generator timed out; keeping the inputs written so far")
        except OSError as e:
            logging.error(f"Cannot run the generator: {e}")
            return []
        inputs = []
        for name in sorted(os.listdir(out_dir)):
            with open(os.path.join(out_dir, name), "rb") as f:
                data = f.read()
            if data not in inputs:
                inputs.append(data)
        return inputs
    finally:
        shutil.rmtree(work, ignore_errors=True)


def choose(inputs: list, takes_new_branch: Callable[[bytes], bool]) -> Optional[bytes]:
    """
    The first of the first GEN_CHECK_MAX inputs that takes a new branch, else
    the first input; None if there are no inputs.
    """
    for data in inputs[:globals.GEN_CHECK_MAX]:
        try:
            if takes_new_branch(data):
                return data
        except Exception as e:
            logging.error(f"Checking a generated input failed: {e}")
            break
    return inputs[0] if inputs else None


class Answerer:
    """
    Turns an LLM response into the input to queue, for one roadblock.
    """

    def __init__(self, cond_key: str, analyzer: str, source_code_dir: str, subject: str, args):
        self.cond_key = cond_key
        self.key = input_probe.norm_key(cond_key)
        self.analyzer = analyzer
        self.source_code_dir = source_code_dir
        self.subject = subject
        self.args = args
        self.program: Optional[str] = None
        self.generated = 0

    def _covered(self) -> set:
        with globals.cond_status_lock:
            return {int(k) for k in globals.cond_status.get(self.cond_key, {}) if k.isdigit()}

    def takes_new_branch(self, data: bytes) -> bool:
        taken = input_probe.run_input(self.analyzer, self.source_code_dir, self.subject,
                                      self.args, data)
        branches = taken.get(self.key) if taken else None
        return bool(branches and set(branches) - self._covered())

    def answer_all(self, response: str) -> list:
        """
        Every distinct input the response's program generates, in order (queue
        all). Nothing runs on the AutoTrace build: AFL keeps the inputs that
        add coverage when it syncs them.
        """
        self.program = extract_program(response)
        if self.program is None:
            logging.error("No generator program found in the response")
            return []
        inputs = run_program(self.program)
        self.generated = len(inputs)
        logging.info(f"Generator produced {len(inputs)} distinct inputs for {self.cond_key}")
        return inputs

    def answer(self, response: str) -> Optional[bytes]:
        self.program = extract_program(response)
        if self.program is None:
            logging.error("No generator program found in the response")
            return None
        inputs = run_program(self.program)
        self.generated = len(inputs)
        logging.info(f"Generator produced {len(inputs)} distinct inputs for {self.cond_key}")
        return choose(inputs, self.takes_new_branch)

    def save_program(self, call_id: int) -> None:
        """
        Keep the program in <agent out>/generators/ (for analysis and later reuse).
        """
        if not self.program or not globals.agent_output_dir:
            return
        try:
            d = os.path.join(globals.agent_output_dir, "generators")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "call_%06d.py" % call_id), "w") as f:
                f.write(f"# roadblock: {self.cond_key}\n{self.program}")
        except OSError as e:
            logging.error(f"Cannot save the generator: {e}")
