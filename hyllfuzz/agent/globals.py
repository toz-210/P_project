"""
Values of global configuration variables for the AFL agent.
"""
import os
import random
import threading
import logging
from functools import wraps
import json

# the maximum time the fuzzer can be stuck before the generator is started in seconds
STUCK_THRESHOLD: int = 90
MAX_SELECTION_TRIES: int = 2
MAX_PROMPT_TRIES: int = 2000

# Model related: the LLM is called through the Claude Code CLI (`claude -p`).
# temperature, top_p and max_tokens cannot be set through `claude -p`.
llm_cli: str = "claude"
llm_model: str = "sonnet"
# timeout of one LLM call in seconds
llm_timeout_sec: int = 300
# after a rate-limit error, wait this long before sending the next call
llm_rate_limit_cooldown_sec: int = 60
# how long to wait for AFL to import an agent seed before recording the call as unsolved
llm_result_timeout_sec: int = 600
# the number of times to prompt the LLM to get reasonable inputs
prompting_times: int = 1

total_prompting_times: int = 0

# Smart Fuzzer methods, as given by scripts/run_one.sh (e.g. "m1,m2,m3,m4");
# empty for the original HyLLfuzz.
smart_methods: set = {m.strip() for m in os.environ.get("SMART_METHODS", "").split(",") if m.strip()}

# Method 2 (project_docs/design_context_escalation.md): start with a small slice
# and widen it after each counted failure; skip a roadblock after
# MAX_ROADBLOCK_ATTEMPTS counted failures. Off: the original slice and loop.
context_escalation: bool = "m2" in smart_methods
# autobug flip-branch options per level; level 1 is the original slice
CONTEXT_LEVELS: list = [
    {"window": 3, "context": False, "tokens": 300},
    {"window": 10, "context": True, "tokens": 1000},
    {"window": 20, "context": True, "tokens": 3000},
]
MAX_ROADBLOCK_ATTEMPTS: int = 5
# Immediate verdict (incidents.md 5-2, 6 item 7), only with method 2 on: run the
# LLM's input at once on the AutoTrace build (input_probe.Prober). If it takes a
# branch of the roadblock not yet covered, the attempt succeeded; otherwise it is
# a counted failure and the LLM is called again in the same round, on the same
# seed, one context level up, until the attempt cap. The input still goes to the
# agent queue and the log's `result` is still AFL's import. M2_IMMEDIATE_VERDICT=0
# in the environment brings back the wait for AFL's verdict.
M2_IMMEDIATE_VERDICT: bool = os.environ.get("M2_IMMEDIATE_VERDICT", "1") != "0"

# Method 3 (project_docs/design_input_independent.md): before the first LLM call
# for a roadblock, run PROBE_MUTANTS random byte mutants of the seed (each with
# 1..PROBE_MAX_BYTES bytes replaced). If at least PROBE_MIN_REACHED of them reach
# the condition and none takes other branches than the seed, defer it.
input_independence_check: bool = "m3" in smart_methods
PROBE_MUTANTS: int = 8
PROBE_MAX_BYTES: int = 8
PROBE_MIN_REACHED: int = 2
PROBE_EXEC_TIMEOUT_SEC: int = 10
# Rule of the method 3 check (project_docs/incidents.md 5-7):
#   "queue"   (default): run PROBE_QUEUE_SEEDS other seeds of AFL's queue (different
#             contents) and defer only if every one runs the condition line as many
#             times as the seed and with the same set of line signatures (the lines
#             right after it, as in the fast check). No get-branch.
#   "mutants" (the first rule, kept for comparison): random byte mutants of the seed
#             must take the seed's branches. Wrong on roadblocks, which random
#             mutations rarely flip by definition (5-7).
# PROBE_RULE=mutants in the environment selects the first rule.
PROBE_RULE: str = os.environ.get("PROBE_RULE", "queue")
PROBE_QUEUE_SEEDS: int = 8
PROBE_MAX_SEED_BYTES: int = 1 << 20     # larger queue entries are not used

# Fast branch check (project_docs/incidents.md 5-4), used only where methods 1
# and 3 run candidate inputs (input_probe.Prober): compare the lines that run
# right after the condition line in the candidate's trace with the seed's, and
# run `autobug get-branch` (about 90% of a probe's time) only on candidates
# whose lines differ. A candidate counts as "same" only when its set of
# signatures equals the seed's (incidents.md 5-5: a subset was wrong in 7 of 64
# runs). FAST_CHECK_LINES: how many following lines of the same function make
# up one signature. FAST_BRANCH_CHECK=0 in the environment turns it off (every
# candidate then goes through get-branch, as before).
FAST_BRANCH_CHECK: bool = os.environ.get("FAST_BRANCH_CHECK", "1") != "0"
FAST_CHECK_LINES: int = 3
# Trimmed trace (incidents.md 5-5, item 3), also only in input_probe.Prober:
# before `get-branch`, keep only the trace lines of the condition's source file.
# get-branch derives a condition's branches from the lines that run inside it,
# which are all in its own file, so the result for that condition is the same
# while get-branch reads far fewer lines and source files. TRIM_TRACE=0 in the
# environment turns it off.
TRIM_TRACE: bool = os.environ.get("TRIM_TRACE", "1") != "0"

# Method 1 (project_docs/design_dictionary_stage.md): before the first LLM call
# for a roadblock, try up to DICT_MAX_CANDIDATES inputs made from up to
# DICT_MAX_CONSTANTS constants of its slice; call the LLM only if none flips it.
dictionary_stage: bool = "m1" in smart_methods
DICT_MAX_CONSTANTS: int = 16
DICT_MAX_CANDIDATES: int = 32

# Method 4 (project_docs/design_lookahead.md): append the code after the branch
# (to the end of its function, at most LOOKAHEAD_LINES[level] lines; the middle
# value when method 2 is off) to the slice and add one sentence to the prompt.
lookahead: bool = "m4" in smart_methods
LOOKAHEAD_LINES: list = [30, 60, 120]

# Method 5 (project_docs/design_generator.md): ask for a generator program
# instead of one input and run it for GEN_INPUTS inputs.
generator_mode: bool = "m5" in smart_methods
GEN_INPUTS: int = 32
GEN_TIMEOUT_SEC: int = 20
# Largest generated input put in the agent queue; larger ones are dropped whole
# (cutting a JavaScript or JSON input breaks its syntax) and logged in
# <agent out>/oversize_dropped.jsonl. In mujs/smart/m5_02 a 65,645-byte input
# kept afl-fuzz -M in its deterministic stages for the last 142 minutes of the
# run (no new path, and AFL syncs agent seeds only between queue entries).
# Normal runs (hyllfuzz/03, smart/m5_01) had agent inputs of at most 878 and 662
# bytes; 2,048 is over twice that and over 30 times below the inputs that did
# harm. Deterministic stages grow with input size, so 2,048 bytes should bound
# one entry to about ten minutes (an estimate, not a measurement). Set from the
# data before the fix, without looking at runs made with it (decisions.md).
MAX_GEN_INPUT_BYTES: int = 2048
# Per-file cap enforced inside the generator subprocess (RUNNER): a single
# generated input larger than this is skipped there, before it ever reaches the
# queue admission above. Crude safety for the untrusted program; the queue-time
# drop (MAX_GEN_INPUT_BYTES) with its oversize_dropped.jsonl log is the cap the
# experiments measured.
GEN_MAX_INPUT_BYTES: int = 1 << 20
# How generator programs (code written by the LLM) are isolated
# (security_review.md). "bwrap": inside bubblewrap with no network, a read-only
# file system, the home directory and /tmp hidden, and its own PID namespace;
# if bubblewrap is missing or does not work, the program is not run and the
# call is logged as an error. "none": the earlier behavior (a plain subprocess),
# kept only to show that the sandbox does not change the generated inputs
# (tools/sandbox_equivalence.py). Any other value runs nothing.
GEN_SANDBOX: str = os.environ.get("GEN_SANDBOX", "bwrap")
# Processes a generator program may start beyond those the user already runs.
GEN_MAX_PROCS: int = 64
# Queue every distinct generated input; AFL keeps the ones that add coverage
# when it syncs them. GEN_QUEUE_ALL=0 restores the first version: check up to
# GEN_CHECK_MAX inputs on the AutoTrace build and queue one. With method 2 on,
# one input is always queued, since its verdict judges a single input.
GEN_QUEUE_ALL: bool = os.environ.get("GEN_QUEUE_ALL", "1") != "0"
GEN_CHECK_MAX: int = 16
# Seconds between the end of one solver round and the start of the next while
# the fuzzer is stuck. A method 5 call costs about twice as much as an original
# one but adds far more coverage, so method 5 spends that on fewer calls
# (design_generator.md 7). 0 keeps the original pace.
MIN_CALL_INTERVAL_SEC: float = float(
    os.environ.get("MIN_CALL_INTERVAL_SEC", "30" if generator_mode else "0"))

# Agent seeds saved from one call form a group; AFL importing any of them
# rewards the condition once (task.Cond_Tracker).
_seed_group: dict = {}
_rewarded_groups: set = set()
_seed_group_lock = threading.Lock()


def set_seed_group(seed_ids: list) -> None:
    with _seed_group_lock:
        for sid in seed_ids:
            _seed_group[int(sid)] = int(seed_ids[0])


def claim_group_reward(seed_id: int) -> bool:
    """
    Whether AFL importing agent seed `seed_id` should reward its condition:
    always for a seed outside a group, once per group otherwise.
    """
    with _seed_group_lock:
        group = _seed_group.get(int(seed_id))
        if group is None:
            return True
        if group in _rewarded_groups:
            return False
        _rewarded_groups.add(group)
        return True


def reset_seed_groups() -> None:
    with _seed_group_lock:
        _seed_group.clear()
        _rewarded_groups.clear()


def incre_total_prompting_times() -> None:
    global total_prompting_times
    total_prompting_times += 1


# Saving the full LLM prompt/response of every call (disabled when empty)
llm_io_dir: str = ""
# the id of the next LLM call to be saved
llm_call_id: int = 0


def set_llm_io_dir(io_dir: str) -> None:
    global llm_io_dir
    llm_io_dir = io_dir


def next_llm_call_id() -> int:
    global llm_call_id
    llm_call_id += 1
    return llm_call_id


# Logging related

# Define the colors for the log messages
class LogColors:
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    RESET = "\033[0m"


class ColoredFormatter(logging.Formatter):
    def format(self, record):
        thread_name = threading.current_thread().name
        if "seed_monitor" in thread_name:
            color = LogColors.BLUE
        elif "plateau_monitor" in thread_name:
            color = LogColors.YELLOW
        else:
            color = LogColors.CYAN

        message = super().format(record)
        return f"{color}{message}{LogColors.RESET}"


# agent mode: debugging, testing or running
agent_mode: str = "running"


def setup_logging():
    # logging.basicConfig(level=logging.DEBUG,
    #                     format="%(asctime)s - %(message)s")
    logger = logging.getLogger()
    if agent_mode == "debugging":
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(ColoredFormatter('[%(threadName)s] %(message)s'))
    logger.addHandler(handler)


# the subject under test
program_name: str = ""


def set_program_name(name: str) -> None:
    global program_name
    program_name = name


# the seed queue of the fuzzer
fuzzer_seed_queue: str = ""


def set_fuzzer_seed_queue(seed_queue: str) -> None:
    global fuzzer_seed_queue
    fuzzer_seed_queue = seed_queue


# output directory of the agent
agent_output_dir: str = ""


def set_agent_output_dir(output_dir: str) -> None:
    global agent_output_dir
    agent_output_dir = output_dir


# the seed queue of the agent
agent_seed_queue: str = ""


def set_agent_seed_queue(seed_queue: str) -> None:
    global agent_seed_queue
    agent_seed_queue = seed_queue


# the message queue of the agent
agent_message_queue: str = ""


def set_agent_message_queue(message_queue: str) -> None:
    global agent_message_queue
    agent_message_queue = message_queue


# the stats file of the solver
agent_solver_stats: str = ""


def set_agent_solver_stats(stats_file: str) -> None:
    global agent_solver_stats
    agent_solver_stats = stats_file


# the stats file of the tracker
agent_tracker_stats: str = ""


def set_agent_tracker_stats(stats_file: str) -> None:
    global agent_tracker_stats
    agent_tracker_stats = stats_file


# track the seed conditons until the last checked seed id
last_checked_seed_id: int = 0


def set_last_checked_seed_id(cur_seed_id: int) -> None:
    global last_checked_seed_id
    last_checked_seed_id = cur_seed_id


# the current input id generated by the agent
current_agent_input_id: int = 0


def incre_current_agent_input_id() -> None:
    global current_agent_input_id
    current_agent_input_id += 1


# Record coverage status for each seed: `map<cond, map<branch_key, set<seed_id>>>`
cond_status_lock = threading.Lock()
cond_status: dict = {}

# map: cond --> review
interest_cond_lock = threading.Lock()
interesting_conds: dict = {}

# including conds fully covered or not related to the input
never_interest_cond_lock = threading.Lock()
never_interesting_conds: set = set()


def synchronized(lock):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            with lock:
                return func(*args, **kwargs)
        return wrapper
    return decorator


# For debugging, print the status of the global variables
# @synchronized(cond_lock)
def print_status():
    global cond_status, interesting_conds, never_interesting_conds

    # write the globals status to the json file
    with open("cond_status.json", "w") as f:
        # convert the set to list
        cond_status_json = {}
        for k, v in cond_status.items():
            cond_status_json[k] = {}
            for k1, v1 in v.items():
                cond_status_json[k][k1] = list(v1)
        json.dump(cond_status_json, f, indent=4)

    with open("interesting_conds.json", "w") as f:
        json.dump(interesting_conds, f, indent=4)

    with open("never_interesting_conds.json", "w") as f:
        json.dump(list(never_interesting_conds), f, indent=4)


# For debugging, load the status of the global variables
# @synchronized(cond_lock)
def load_status():
    global cond_status, interesting_conds, never_interesting_conds

    with open("cond_status.json", "r") as f:
        cond_status_json = json.load(f)
        cond_status = {}
        for k, v in cond_status_json.items():
            cond_status[k] = {}
            for k1, v1 in v.items():
                cond_status[k][k1] = set(v1)

    with open("interesting_conds.json", "r") as f:
        interesting_conds = json.load(f)

    with open("never_interesting_conds.json", "r") as f:
        never_interesting_conds = set(json.load(f))


# @synchronized(cond_lock)
def add_cond_value(cond_key, covered_branch, total_branch, seed_id):
    global never_interesting_conds, cond_status, interesting_conds

    with never_interest_cond_lock:
        if cond_key in never_interesting_conds:
            return

    # if the element number of covered branches is equal to the total branches, the condition is fully covered
    if len(covered_branch[1:-1].split(',')) == int(total_branch):
        with never_interest_cond_lock:
            never_interesting_conds.add(cond_key)

        with interest_cond_lock:
            if cond_key in interesting_conds:
                del interesting_conds[cond_key]

        with cond_status_lock:
            if cond_key in cond_status:
                del cond_status[cond_key]
        return

    with cond_status_lock:
        if cond_key not in cond_status:
            cond_status[cond_key] = {}
            with interest_cond_lock:
                interesting_conds[cond_key] = 0

    for branch_key in covered_branch[1:-1].split(","):
        with cond_status_lock:
            if branch_key not in cond_status[cond_key]:
                cond_status[cond_key][branch_key] = set()
            cond_status[cond_key][branch_key].add(seed_id)


# @synchronized(cond_lock)
def shrink_cond_status(cond_key, total_branch):
    global never_interesting_conds, cond_status, interesting_conds

    with never_interest_cond_lock:
        if cond_key in never_interesting_conds:
            return

    # if the value of the condition is fully covered, remove the condition from the cond_status
    with cond_status_lock:
        if cond_key in cond_status and len(cond_status[cond_key]) == int(total_branch):
            # maintain never interesting conds based on whether the condition is fully covered
            del cond_status[cond_key]

            with never_interest_cond_lock:
                never_interesting_conds.add(cond_key)

            with interest_cond_lock:
                if cond_key in interesting_conds:  # safe checking
                    del interesting_conds[cond_key]


# @synchronized(cond_lock)
def shrink_interesting_conds(cond_key):
    with interest_cond_lock:
        global interesting_conds
        if cond_key in interesting_conds:
            del interesting_conds[cond_key]

    with cond_status_lock:
        global cond_status
        if cond_key in cond_status:
            del cond_status[cond_key]

    # maintain never interesting conds based on whether the condition is not related to the input
    with never_interest_cond_lock:
        global never_interesting_conds
        never_interesting_conds.add(cond_key)


# @synchronized(cond_lock)
def update_cond_interestingness(cond_key, reward):
    with interest_cond_lock:
        global interesting_conds
        if cond_key in interesting_conds:
            interesting_conds[cond_key] += reward
        else:
            # This case should not happen
            pass


class COND_SELECTION_ALGO:
    RANDOM = 0
    FAVOR = 1
    ROUND_ROBIN = 2


class SEED_SELECTION_ALGO:
    RANDOM = 0
    FAVOR = 1
    ROUND_ROBIN = 2


# @synchronized(cond_lock)
def select_interesting_cond(cond_selection_algo, excluded: set = None) -> str:
    # Comment: since the state selection is not stateful, we are hard to implement the smart selection strategies.
    # `excluded`: conditions not to select (method 2: waiting for a result or skipped)
    global interesting_conds
    if cond_selection_algo == COND_SELECTION_ALGO.RANDOM:
        with interest_cond_lock:
            candidates = [k for k in interesting_conds if not excluded or k not in excluded]
            if len(candidates) > 0:
                # randomly select one interesting condition
                return random.choice(candidates)
            else:
                return None
    elif cond_selection_algo == COND_SELECTION_ALGO.FAVOR:
        with interest_cond_lock:
            candidates = {k: v for k, v in interesting_conds.items()
                          if not excluded or k not in excluded}
            if len(candidates) > 0:
                # select the most interesting condition with the highest review
                # if there are multiple conditions with the same review, randomly select one
                max_review = max(candidates.values())
                max_review_conds = [
                    k for k, v in candidates.items() if v == max_review]
                return random.choice(max_review_conds)
            else:
                return None
    else:
        return None


# @synchronized(cond_lock)
def select_seed_to_cond(cond_key, excluded_seeds, seed_selection_algo) -> tuple:
    # TODO: we implement the random selection for now.
    # We will introduce some smart selection strategies in the future.
    global cond_status
    if seed_selection_algo == SEED_SELECTION_ALGO.RANDOM:
        with cond_status_lock:
            if cond_key in cond_status:
                # covered_branches = list(
                #     map(int, list(cond_status[cond_key].keys())))
                covered_branches = [
                    int(key) for key in cond_status[cond_key].keys() if key.isdigit()]
                if not covered_branches:
                    return None, None
                selected_covered_branch = random.choice(covered_branches)
                # select a seed that not in the excluded seeds
                available_choice = list(cond_status[cond_key][str(
                    selected_covered_branch)] - excluded_seeds)
                seed_id = random.choice(
                    available_choice) if available_choice else None
                return covered_branches, seed_id

            else:
                return None, None
    else:
        return None, None
