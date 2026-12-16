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

The program is code written by the LLM and is not trusted
(project_docs/security_review.md). It runs in a separate Python process
(`python3 -I`) in a temporary directory with a minimal environment, a time
limit, CPU, memory, file-size and process-count limits, and its own process
group, which is killed when the time is up. With GEN_SANDBOX="bwrap" (the
default) it also runs inside bubblewrap: no network, a read-only file system,
the home directory, /tmp and /run hidden, and its own PID namespace. Without
a working bubblewrap the program is not run.

Generated inputs over MAX_GEN_INPUT_BYTES are not queued (admit()): one large
input can hold afl-fuzz in its deterministic stages for hours (incidents.md).
"""
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from typing import Callable, Optional

import globals
import input_probe
import llm_log

# <agent out>/OVERSIZE_LOG: one JSON line per generated input dropped by admit()
OVERSIZE_LOG = "oversize_dropped.jsonl"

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
    if not isinstance(data, bytes):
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


def _user_processes() -> int:
    """
    Processes the current user runs now (Linux); 0 if unknown.
    """
    uid, n = os.getuid(), 0
    try:
        for name in os.listdir("/proc"):
            if name.isdigit():
                try:
                    n += os.stat("/proc/" + name).st_uid == uid
                except OSError:
                    pass
    except OSError:
        return 0
    return n


def _limits(nproc: int = 0):
    """
    Resource limits set in the child before it runs the program.
    """
    try:
        import resource
        t = globals.GEN_TIMEOUT_SEC
        resource.setrlimit(resource.RLIMIT_CPU, (t, t + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20, 64 << 20))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if sys.platform.startswith("linux"):
            resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
            if nproc > 0:
                resource.setrlimit(resource.RLIMIT_NPROC, (nproc, nproc))
    except Exception:
        pass


def _under(path: str, dirs: list) -> bool:
    path = os.path.realpath(path)
    return any(path == d or path.startswith(d.rstrip("/") + "/") for d in dirs)


def bwrap_command(work: str, bwrap: str = "bwrap") -> list:
    """
    The bubblewrap prefix that runs a command with `work` as the only writable
    place: the root file system read-only, the home directory, /tmp, /var/tmp
    and /run replaced by empty tmpfs (so login files and results cannot be
    read), every namespace unshared (no network, own PID namespace), a new
    session, and the sandbox killed if the agent dies.
    """
    home = os.path.realpath(os.path.expanduser("~"))
    hidden = [d for d in (home, "/tmp", "/var/tmp", "/run") if d != "/"]
    cmd = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for d in hidden:
        if os.path.isdir(d):
            cmd += ["--tmpfs", d]
    # keep the Python interpreter visible if it lives under a hidden directory
    shown = []
    for p in (sys.prefix, sys.base_prefix):
        p = os.path.realpath(p)
        if _under(p, hidden) and p not in shown:
            shown.append(p)
            cmd += ["--ro-bind", p, p]
    cmd += ["--bind", work, work, "--chdir", work,
            "--unshare-all", "--die-with-parent", "--new-session", "--"]
    return cmd


_bwrap_problem: list = []   # [problem or None] once bubblewrap was tried


def sandbox_problem(mode: Optional[str] = None) -> Optional[str]:
    """
    Why generator programs cannot run under `mode` (default GEN_SANDBOX), or
    None if they can. bubblewrap is tried once (cached) on a trivial command.
    """
    mode = globals.GEN_SANDBOX if mode is None else mode
    if mode == "none":
        return None
    if mode != "bwrap":
        return f"unknown GEN_SANDBOX value {mode!r}"
    if _bwrap_problem:
        return _bwrap_problem[0]
    problem = None
    bwrap = shutil.which("bwrap")
    if not sys.platform.startswith("linux"):
        problem = "bubblewrap needs Linux"
    elif bwrap is None:
        problem = "bubblewrap (bwrap) is not installed"
    else:
        work = tempfile.mkdtemp(prefix="gen_check_")
        try:
            proc = subprocess.run(bwrap_command(work, bwrap) + ["/bin/true"],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, timeout=30)
            if proc.returncode != 0:
                problem = ("bubblewrap does not work here: "
                           + proc.stderr.decode(errors="replace").strip()[-300:])
        except (OSError, subprocess.SubprocessError) as e:
            problem = f"bubblewrap does not work here: {e}"
        finally:
            shutil.rmtree(work, ignore_errors=True)
    _bwrap_problem[:] = [problem]
    return problem


def _kill_group(pgid: int) -> None:
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_program(code: str, count: Optional[int] = None, seed: int = 0,
                sandbox: Optional[str] = None) -> list:
    """
    Run generate(rng) `count` times in a separate process; returns the distinct
    inputs it produced (possibly none). Never raises. `sandbox` overrides
    GEN_SANDBOX ("bwrap" or "none").
    """
    count = globals.GEN_INPUTS if count is None else count
    mode = globals.GEN_SANDBOX if sandbox is None else sandbox
    problem = sandbox_problem(mode)
    if problem:
        logging.error(f"Generator not run: {problem}")
        return []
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
        command = [sys.executable, "-I", runner, program, out_dir, str(count), str(seed),
                   str(globals.GEN_MAX_INPUT_BYTES)]
        if mode == "bwrap":
            command = bwrap_command(work, shutil.which("bwrap") or "bwrap") + command
        nproc = _user_processes() + globals.GEN_MAX_PROCS \
            if sys.platform.startswith("linux") else 0
        try:
            proc = subprocess.Popen(
                command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True,
                preexec_fn=(lambda: _limits(nproc)) if os.name == "posix" else None)
        except OSError as e:
            logging.error(f"Cannot run the generator: {e}")
            return []
        try:
            _, err = proc.communicate(timeout=globals.GEN_TIMEOUT_SEC)
            if proc.returncode != 0:
                logging.info(f"Generator exited with {proc.returncode}: "
                             f"{err.decode(errors='replace')[-300:]}")
        except subprocess.TimeoutExpired:
            logging.info("Generator timed out; keeping the inputs written so far")
            _kill_group(proc.pid)
            proc.communicate()
        finally:
            # whatever the program started in its group goes too
            _kill_group(proc.pid)
        inputs = []
        for name in sorted(os.listdir(out_dir)):
            path = os.path.join(out_dir, name)
            size = os.path.getsize(path)
            if size > globals.MAX_GEN_INPUT_BYTES:
                data = Oversize.of_file(path, size)   # never loaded: admit() drops and logs it
            else:
                with open(path, "rb") as f:
                    data = f.read()
            if data not in inputs:
                inputs.append(data)
        return inputs
    finally:
        shutil.rmtree(work, ignore_errors=True)


class Oversize:
    """
    A generated input over MAX_GEN_INPUT_BYTES, kept only as its size and a
    hash, so that repeats of one input count once, as normal inputs do.
    """

    def __init__(self, size: int, digest: str = ""):
        self.size = size
        self.digest = digest

    @classmethod
    def of_file(cls, path: str, size: int) -> "Oversize":
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        return cls(size, h.hexdigest())

    def __eq__(self, other) -> bool:
        return isinstance(other, Oversize) and bool(self.digest) and self.digest == other.digest

    def __hash__(self) -> int:
        return hash(self.digest)

    def __len__(self) -> int:
        return self.size


def admit(data, cond_key: Optional[str], call_id: Optional[int]) -> bool:
    """
    Whether a generated input may go to the agent queue: at most
    MAX_GEN_INPUT_BYTES. A larger one is dropped whole, never cut, and logged
    in <agent out>/oversize_dropped.jsonl. Method 5 only: the baseline's single
    inputs never pass here.
    """
    size = len(data)
    if size <= globals.MAX_GEN_INPUT_BYTES:
        return True
    name = "call_%06d.py" % call_id if call_id is not None else None
    logging.warning(f"Dropped a {size}-byte generated input for {cond_key} "
                    f"(limit {globals.MAX_GEN_INPUT_BYTES})")
    if globals.agent_output_dir:
        record = {
            "ts": datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "roadblock": llm_log.roadblock_from_cond_key(cond_key),
            "generator": name,
            "size": size,
        }
        try:
            with open(os.path.join(globals.agent_output_dir, OVERSIZE_LOG), "a") as f:
                f.write(json.dumps(record) + "\n")
        except OSError as e:
            logging.error(f"Cannot record a dropped input: {e}")
    return False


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
        add coverage when it syncs them. Oversize inputs are in the list as
        Oversize objects; the caller passes each input through admit().
        """
        self.program = extract_program(response)
        if self.program is None:
            logging.error("No generator program found in the response")
            return []
        inputs = run_program(self.program)
        self.generated = len(inputs)
        logging.info(f"Generator produced {len(inputs)} distinct inputs for {self.cond_key}")
        return inputs

    def answer(self, response: str, call_id: Optional[int] = None) -> Optional[bytes]:
        self.program = extract_program(response)
        if self.program is None:
            logging.error("No generator program found in the response")
            return None
        inputs = run_program(self.program)
        self.generated = len(inputs)
        logging.info(f"Generator produced {len(inputs)} distinct inputs for {self.cond_key}")
        # only an input that may be queued is checked and chosen
        inputs = [d for d in inputs if admit(d, self.cond_key, call_id)]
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
