"""
Script to run both the fuzzer and the agent.
"""

# Pre-requisites:
# - instrument the tested subject with `afl-clang-fast` and `AutoTrace`

# Steps:
# Parameters:
# - input_dir: input directory
# - output_dir: output directory
# - afl_binary: binary path with afl instrumentation
# - agent_binary: binary path with AutoTrace instrumentation
# - source_code_dir: directory of the source code
# - args: arguments to the binary
# - fuzzer: fuzzer path (AFL++ afl-fuzz; the original AFL 2.57b also works)
# - agent: agent path
# - cmplog_binary: optional, AFL++ CmpLog build of the subject (`afl-fuzz -c`)
# Execution:
# 1. start the fuzzer, in parallel,
# 2. start the agent


import argparse
import os
import subprocess
import signal
import sys
from time import sleep

fuzzer_process = None
agent_process = None

# AFL++ lets a -M main node import other instances' seeds at most every
# AFL_SYNC_TIME / 2 minutes (default 20 -> 10 min). Agent seeds must be imported
# well within the agent's result timeout (600 s), so sync every 30 s unless the
# caller sets it. AFL 2.57b ignores the variable.
DEFAULT_AFL_SYNC_TIME_MIN = "1"


def fuzzer_command(fuzzer, input_dir, output_dir, subject, args, cmplog_binary=None):
    """
    fuzzer -M master -m none [-c cmplog_binary] -i input_dir -o output_dir -- subject args
    """
    command = [fuzzer, "-M", "master", "-m", "none"]
    if cmplog_binary:
        command += ["-c", cmplog_binary]
    command += ["-i", input_dir, "-o", output_dir, "--", subject]
    if args:
        command += args.split(" ")
    return command


def fuzzer_env(base=None):
    env = dict(os.environ if base is None else base)
    env.setdefault("AFL_SYNC_TIME", DEFAULT_AFL_SYNC_TIME_MIN)
    return env


class FuzzerWrapper:
    def __init__(self, input_dir, output_dir, subject, args, fuzzer, cmplog_binary=None):
        self.input_dir = input_dir
        self.output_dir = output_dir
        self.subject = subject
        self.args = args
        self.fuzzer = fuzzer
        self.cmplog_binary = cmplog_binary

    def start(self):
        print("Starting fuzzer ...")
        # execute the command with the arguments without blocking:
        #   fuzzer -M master -m none [-c cmplog] -i input_dir -o output_dir -- subject args
        global fuzzer_process
        fuzzer_process = subprocess.Popen(
            fuzzer_command(self.fuzzer, self.input_dir, self.output_dir, self.subject,
                           self.args, self.cmplog_binary),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=fuzzer_env())


class SlaverWrapper:
    def __init__(self, input_dir, output_dir, subject, args, fuzzer):
        self.input_dir = input_dir
        self.output_dir = output_dir
        self.subject = subject
        self.args = args
        self.fuzzer = fuzzer

    def start(self):
        print("Starting fuzzer ...")
        # execute the command with the arguments without blocking:
        #   fuzzer -M master -i input_dir -o output_dir -- subject args
        global fuzzer_process
        if self.args is None or self.args == "":
            fuzzer_process = subprocess.Popen([self.fuzzer, "-S", "slaver", "-i", self.input_dir,
                                               "-o", self.output_dir, "--", self.subject], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            args_list = self.args.split(" ")
            fuzzer_process = subprocess.Popen([self.fuzzer, "-S", "slaver", "-i", self.input_dir,
                                               "-o", self.output_dir, "--", self.subject] + args_list, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class AgentWrapper:
    def __init__(self, output_dir, subject_name, subject_binary, source_code_dir, args, agent_dir, save_llm_io=False,
                 run_id=None):
        self.output_dir = output_dir
        self.save_llm_io = save_llm_io
        self.subject_name = subject_name
        self.subject_binary = subject_binary
        self.source_code_dir = source_code_dir
        self.args = args
        self.agent_dir = agent_dir
        self.run_id = run_id

    def start(self):
        # seed queue for the agent
        agent_out_dir = os.path.join(self.output_dir, "agent")
        agent_seed_queue = os.path.join(agent_out_dir, "queue")
        try:
            os.mkdir(agent_out_dir)
        except FileExistsError:
            pass
        try:
            os.mkdir(agent_seed_queue)
        except FileExistsError:
            pass

        # fuzzer related: in default, the output dir for the fuzzer is in `master`
        fuzzer_seed_queue = os.path.join(self.output_dir, "master", "queue")
        fuzzer_stats = os.path.join(self.output_dir, "master", "fuzzer_stats")

        # agent related:
        agent = os.path.join(self.agent_dir, "main.py")
        analyzer = os.path.join(self.agent_dir, "AutoBug", "autobug")

        # execute the command with the arguments without blocking:
        #   python3 agent --fuzzer_seed_queue fuzzer_seed_queue
        #                 --fuzzer_stats fuzzer_stats
        #                 --agent_out_dir agent_out_dir
        #                 --subject subject
        #                 --source_code_dir source_code_dir
        #                 --args args
        #                 --analyzer analyzer
        global agent_process
        if self.args is None or self.args == "":
            command = ["python3", agent, "--fuzzer_seed_queue", fuzzer_seed_queue,
                       "--fuzzer_stats", fuzzer_stats, "--agent_out_dir", agent_out_dir, "--subject_name", self.subject_name,
                       "--subject_binary", self.subject_binary, "--source_code_dir", self.source_code_dir,
                       "--analyzer", analyzer]
        else:
            command = ["python3", agent, "--fuzzer_seed_queue", fuzzer_seed_queue,
                       "--fuzzer_stats", fuzzer_stats, "--agent_out_dir", agent_out_dir, "--subject_name", self.subject_name,
                       "--subject_binary", self.subject_binary, "--source_code_dir", self.source_code_dir,
                       "--args=" + self.args, "--analyzer", analyzer]
        if self.save_llm_io:
            command += ["--llm_io_dir", os.path.join(agent_out_dir, "llm_io")]
        if self.run_id:
            command += ["--run_id", self.run_id]
        agent_process = subprocess.Popen(command)


def signal_handler(sig, frame):
    global fuzzer_process
    global agent_process

    if fuzzer_process is not None:
        fuzzer_process.terminate()
        fuzzer_process.wait()
    if agent_process is not None:
        agent_process.terminate()
        agent_process.wait()
    print("\nSignal received, stopping the fuzzer and the agent...")
    sys.exit(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hybrid fuzzer")
    parser.add_argument('-i', '--input_dir', required=True,
                        help="Initial seed directory")
    parser.add_argument('-o', '--output_dir', required=True,
                        help="Output directory")
    parser.add_argument('-n', '--subject_name',
                        required=True, help="Name of the subject")
    parser.add_argument('-s', '--afl_subject', required=True,
                        help="Subject binary with AFL instrumentation")
    parser.add_argument('-b', '--agent_subject', required=False, default=None,
                        help="Subject binary with agent instrumentation")
    parser.add_argument('-c', '--source_code_dir', required=False, default=None,
                        help="Directory of the source code")
    parser.add_argument('-r', '--args', required=False, default=None,
                        help="Arguments to the binary for AFL running")
    parser.add_argument('-f', '--fuzzer', required=True,
                        help="The path to the fuzzer")
    parser.add_argument('-a', '--agent_dir', required=True,
                        help="The path to the agent")
    parser.add_argument('--cmplog_binary', required=False, default=None,
                        help="AFL++ CmpLog build of the subject; enables CmpLog (afl-fuzz -c)")
    parser.add_argument('--no_agent', action='store_true',
                        help="Run the fuzzer alone, without the LLM agent (the `afl` group)")
    parser.add_argument('--run_id', required=False, default=None,
                        help="run_id for llm_calls.jsonl (default: name of the output dir)")
    parser.add_argument('--save_llm_io', action='store_true',
                        help="Save the full prompt and response of every LLM call into <output_dir>/agent/llm_io/")
    args = parser.parse_args()
    if not args.no_agent and not (args.agent_subject and args.source_code_dir):
        parser.error("--agent_subject and --source_code_dir are required unless --no_agent is set")

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # start the fuzzer
    fuzzer = FuzzerWrapper(args.input_dir, args.output_dir,
                           args.afl_subject, args.args, args.fuzzer, args.cmplog_binary)
    fuzzer.start()

    if args.no_agent:
        # poll instead of wait(): the signal handler calls wait() itself, and a
        # handler interrupting Popen.wait() would deadlock on its internal lock
        while fuzzer_process.poll() is None:
            sleep(1)
        sys.exit(fuzzer_process.returncode)

    sleep(10)

    # slaver = SlaverWrapper(args.input_dir, args.output_dir,
    #                        args.afl_subject, args.args, args.fuzzer)
    # slaver.start()

    # start the agent
    agent = AgentWrapper(args.output_dir, args.subject_name, args.agent_subject,
                         args.source_code_dir, args.args, args.agent_dir, args.save_llm_io,
                         args.run_id)
    agent.start()

    signal.pause()
