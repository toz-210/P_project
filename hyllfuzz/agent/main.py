"""
The main driver for the fuzzer agent.
"""

import argparse
import atexit
import threading
import signal
import time
import generator
import task
import globals
import llm_log
import logging
import os

def may_solve(cur_time: float, last_start: float, last_end: float,
              every_n_seconds: float, min_interval: float) -> bool:
    """
    Whether the plateau monitor may start a solver round now (before checking
    that the fuzzer is stuck): `every_n_seconds` after the last round started,
    as in the original, and `min_interval` after it ended (method 5's pace;
    0 adds nothing).
    """
    return (cur_time - last_start > every_n_seconds
            and cur_time - last_end >= min_interval)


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
        self.last_solving_end = 0.0

    def if_fuzzer_stuck(self, cur_time) -> bool:
        # check whether the fuzzer gets stuck
        with open(self.fuzzer_stats, "r") as f:
            lines = f.readlines()
            for line in lines:
                if line.startswith("last_path"):
                    last_path_time = int(line.split(":")[1].strip())
                    if cur_time - last_path_time > globals.STUCK_THRESHOLD:
                        return True
                    break
        return False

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

        if globals.MIN_CALL_INTERVAL_SEC > 0:
            logging.info(f"At least {globals.MIN_CALL_INTERVAL_SEC:g}s between solver rounds")
        if globals.generator_mode:
            problem = generator.sandbox_problem()
            if problem:
                logging.error(f"Method 5 generator programs will not run: {problem}")
            else:
                logging.info(f"Generator programs run with sandbox: {globals.GEN_SANDBOX}")
        while not self.stop_event.is_set():
            cur_time = time.time()
            if may_solve(cur_time, self.last_solving_time, self.last_solving_end,
                         every_n_seconds, globals.MIN_CALL_INTERVAL_SEC) \
                    and self.if_fuzzer_stuck(cur_time):
                # start the solver
                self.solve_coverage_plateau()
                self.last_solving_time = cur_time
                self.last_solving_end = time.time()

            if globals.total_prompting_times > globals.MAX_PROMPT_TRIES:
                logging.info(
                    "Exceeding the maximum prompting times, stopping the agent ...")
                self.stop_event.set()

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
