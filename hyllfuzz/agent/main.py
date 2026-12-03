"""
The main driver for the fuzzer agent.
"""

import argparse
import atexit
import threading
import signal
import time
import task
import globals
import llm_log
import logging
import os

# Steps to run the fuzzer agent:
# 1. parser the arguments
# 2. start the agent
# 3. monitor whether the fuzzer gets stuck
# 4. if the fuzzer gets stuck, start the generator


class Agent:
    def __init__(self, fuzzer_seed_queue, fuzzer_stats, subject_name, subject_binary, source_code_dir, args, agent_out_dir, analyzer):
        # fuzzer related
        globals.set_fuzzer_seed_queue(fuzzer_seed_queue)
        self.fuzzer_stats = fuzzer_stats

        # program under test
        self.subject_name = subject_name
        globals.set_program_name(subject_name)
        self.subject_binary = subject_binary
        self.source_code_dir = source_code_dir
        self.args = args

        # assistants
        self.analyzer = analyzer

        # agent related
        self.agent_out_dir = agent_out_dir
        globals.set_agent_output_dir(agent_out_dir)

        agent_seed_queue = os.path.join(agent_out_dir, "queue")
        globals.set_agent_seed_queue(agent_seed_queue)

        agent_message_queue = os.path.join(agent_out_dir, "message")
        try:
            os.mkdir(agent_message_queue)
        except FileExistsError:
            pass
        globals.set_agent_message_queue(agent_message_queue)

        agent_solver_stats = os.path.join(
            self.agent_out_dir, "agent_solver_stats")
        globals.set_agent_solver_stats(agent_solver_stats)

        agent_tracker_stats = os.path.join(
            self.agent_out_dir, "agent_tracker_stats")
        globals.set_agent_tracker_stats(agent_tracker_stats)

        # thread handling
        self.stop_event = threading.Event()

        # analyzing the seed queue
        self.last_analysing_time = 0

        # solving the coverage plateau
        self.last_solving_time = time.time()

    def if_fuzzer_stuck(self, cur_time) -> bool:
        # check whether the fuzzer gets stuck
        # Fix (project_docs/decisions.md, 2026-12-03): AFL 2.57b reports
        # last_path 0 until it finds its first new path, which the original
        # read as "stuck since 1970" right after the start. Count from
        # start_time instead. A missing or partial fuzzer_stats is not stuck.
        values = {}
        try:
            with open(self.fuzzer_stats, "r") as f:
                for line in f:
                    key, sep, value = line.partition(":")
                    if sep:
                        values[key.strip()] = value.strip()
            last_path_time = int(values["last_path"])
            if last_path_time == 0:
                last_path_time = int(values["start_time"])
        except (OSError, KeyError, ValueError):
            return False
        return cur_time - last_path_time > globals.STUCK_THRESHOLD

    def solve_coverage_plateau(self):
        cond_solver = task.Cond_Solver(self.analyzer, self.source_code_dir,
                                       self.subject_binary, self.args)
        cond_solver.run()

    def monitor_coverage_plateau(self, every_n_seconds=6):
        logging.info("Monitoring the coverage plateau ...")

        # write header of solver stats: start_time, end_time, duration, target, result
        with open(globals.agent_solver_stats, "w") as f:
            f.write(
                "prompt_times, start_time, end_time, duration, target, seed_id, result, sliced_code_lines\n")

        while not self.stop_event.is_set():
            cur_time = time.time()
            if cur_time - self.last_solving_time > every_n_seconds and self.if_fuzzer_stuck(cur_time):
                # start the solver
                self.solve_coverage_plateau()
                self.last_solving_time = cur_time

            if globals.total_prompting_times > globals.MAX_PROMPT_TRIES:
                logging.info(
                    "Exceeding the maximum prompting times, stopping the agent ...")
                self.stop_event.set()
            # Fix (decisions.md, 2026-12-03): the original looped without
            # pausing and kept one CPU core busy next to the fuzzer
            self.stop_event.wait(globals.MONITOR_POLL_SEC)

    def start_cond_tracker(self):
        cond_tracker = task.Cond_Tracker(
            self.analyzer, self.source_code_dir, self.subject_binary, self.args)
        cond_tracker.run()

    def monitor_seed_queue(self, every_n_seconds=180):
        while not self.stop_event.is_set():
            cur_time = time.time()
            if cur_time - self.last_analysing_time > every_n_seconds:
                logging.info("Analyzing the seed queue ...")
                self.start_cond_tracker()
                self.last_analysing_time = cur_time
            self.stop_event.wait(globals.MONITOR_POLL_SEC)  # same fix as above

    def signal_handler(self):
        logging.info("\nSignal received, stopping the agent...")
        self.stop_event.set()

    def start(self):
        logging.info("Starting agent ...")

        signal.signal(signal.SIGINT, self.signal_handler)
        # signal.signal(signal.SIGTERM, self.signal_handler)

        # 1. start one thread to monitor the seed queue
        seed_monitor = threading.Thread(
            target=self.monitor_seed_queue, name="seed_monitor")
        seed_monitor.start()

        # 2. start one thread to monitor the coverage plateau
        plateau_monitor = threading.Thread(
            target=self.monitor_coverage_plateau, name="plateau_monitor")
        plateau_monitor.start()

        seed_monitor.join()
        plateau_monitor.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="The agent")

    # fuzzer related
    parser.add_argument('--fuzzer_seed_queue',
                        required=True, help="Seed queue for the fuzzer")
    parser.add_argument('--fuzzer_stats', required=True, help="Fuzzer stats")

    # program under test
    parser.add_argument('--subject_name', required=False, default=None,
                        help="Name of the subject")
    parser.add_argument('--subject_binary', required=True,
                        help="Binary of the subject")
    parser.add_argument('--source_code_dir', required=True,
                        help="Source code of the subject")
    parser.add_argument('--args', required=False, default=None,
                        help="Arguments to the binary")

    # agent related
    parser.add_argument('--agent_out_dir', required=True,
                        help="Output directory for the agent")
    parser.add_argument('--analyzer', required=True,
                        help="Path to the analyzer")
    parser.add_argument('--run_id', required=False, default=None,
                        help="run_id written to llm_calls.jsonl (default: name of the output dir)")
    parser.add_argument('--llm_io_dir', required=False, default=None,
                        help="If set, save the full prompt and response of every LLM call into this directory")
    args = parser.parse_args()

    # Set up logging
    globals.setup_logging()

    if args.llm_io_dir:
        os.makedirs(args.llm_io_dir, exist_ok=True)
        globals.set_llm_io_dir(args.llm_io_dir)
        logging.info(f"Saving LLM prompts/responses into {args.llm_io_dir}")

    # one line per LLM call in <agent_out_dir>/llm_calls.jsonl (project_docs/log_format.md)
    llm_log.init(os.path.join(args.agent_out_dir, "llm_calls.jsonl"),
                 run_id=args.run_id or os.path.basename(
                     os.path.dirname(os.path.abspath(args.agent_out_dir))),
                 source_code_dir=args.source_code_dir, fuzzer_stats=args.fuzzer_stats)
    logging.info(f"Smart methods: {sorted(globals.smart_methods) or 'none'}; "
                 f"context escalation (method 2): {'on' if globals.context_escalation else 'off'}")
    # calls still waiting for AFL's verdict when the agent ends are recorded as unsolved
    atexit.register(llm_log.flush_pending)

    def on_sigterm(signum, frame):
        llm_log.flush_pending()
        # then terminate the way the agent did before this handler existed
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)

    signal.signal(signal.SIGTERM, on_sigterm)

    # init the agent
    agent = Agent(args.fuzzer_seed_queue, args.fuzzer_stats, args.subject_name,
                  args.subject_binary, args.source_code_dir, args.args, args.agent_out_dir, args.analyzer)

    agent.start()
