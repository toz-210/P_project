"""
Task to process a single input, including slicing, prompting, and generating new inputs.
"""
import os
import globals
import llm_log
import dict_stage
import generator
import input_probe
import lookahead
import prompt
import roadblock_state
import utils
import logging
import subprocess
import time


class Cond_Tracker:
    def __init__(self, analyzer, source_code_dir, subject, args):

        # For tracing and slicing
        self.analyzer = analyzer
        self.source_code_dir = source_code_dir

        # Program related
        self.subject = subject
        self.args = args

    def track_cond(self, dumped_conds: str, seed_id: int):
        """
        Step 2: Maintain condition covered status.
        """
        # open and read each line in the dumped conds
        with open(dumped_conds, "r") as f:
            lines = f.readlines()
            for line in lines:
                # get condition_key, covered_branch, and total_branch
                # format of each line: cond_key [covered_branch]/total_branch
                cond_key, branch_status = line.strip().split(" ")
                covered_branch, total_branch = branch_status.split("/")
                # add the condition value to the cond_status and remove the condition if it is fully covered
                globals.add_cond_value(
                    cond_key, covered_branch, total_branch, seed_id)
                globals.shrink_cond_status(cond_key, total_branch)

        # remove the dumped conds
        os.remove(dumped_conds)

    def dump_cond(self, seed_path: str) -> str:
        """
        Step 1: Dump the execution trace.
        """
        # execute the command with blocking: subject args, and check whether the execution is successful
        dumped_trace = utils.dump_execution_trace(
            self.subject, self.args, seed_path)
        if dumped_trace is None:
            return None

        # dump the conds to the file: BRANCH.dump
        # execute the command: analyzer get-branch source_code_dir dumped_trace_path --output /dev/null
        command = [self.analyzer, "get-branch", self.source_code_dir,
                   dumped_trace, "--output", "/dev/null"]
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        # remove the dumped trace
        os.remove(dumped_trace)

        if result.returncode != 0:
            logging.error("Failed to dump the conds")
            return None

        current_path = os.getcwd()
        dumped_conds = os.path.join(current_path, "BRANCH.dump")
        return dumped_conds

    def analyze_seed_queue(self):
        new_seed_id = int(os.popen("ls %s | wc -l" %
                                   globals.fuzzer_seed_queue).read().strip())
        if new_seed_id == globals.last_checked_seed_id:
            return

        with open(globals.agent_tracker_stats, "a") as f:
            f.write(
                f"{globals.last_checked_seed_id},{new_seed_id},{time.time()}\n")

        for seed_id in range(globals.last_checked_seed_id, new_seed_id):
            seed_path = utils.retrive_seed(seed_id, globals.fuzzer_seed_queue)
            logging.debug("Analyzing seed %s" % seed_path)

            # Step 0: check whether the seed is from the agent
            # check whether the name contains "sync:agent"
            if "sync:agent" in seed_path:
                # get the src id: id:000136,sync:agent,src:000013
                src_id = seed_path.split(",")[2].split(":")[1]
                # the LLM call that produced this seed is solved (import within the result timeout)
                try:
                    imported_at = os.path.getmtime(seed_path)
                except OSError:
                    imported_at = None
                llm_log.resolve_imported(int(src_id), imported_at,
                                         globals.llm_result_timeout_sec)
                # get the src seed path
                src_seed_path = utils.retrive_seed(
                    int(src_id), globals.agent_seed_queue)
                # get the cond name from the src seed path: id:000008,<cond name>,6-7-8-2-4-3-1
                cond_name = src_seed_path.split(
                    ",")[1].replace("+", "/")
                reward = 1
                # method 5 queues several seeds per call: reward the call once
                if globals.claim_group_reward(int(src_id)):
                    logging.debug(
                        f"Update cond interestingness: {cond_name} with reward: {reward}")
                    globals.update_cond_interestingness(cond_name, reward)

            # Step 1: dump the execution trace
            dumped_conds = self.dump_cond(seed_path)
            logging.debug("Dumped conds to %s" % dumped_conds)

            if dumped_conds is None:
                continue

            # Step 2: track the condition in the trace
            self.track_cond(dumped_conds, seed_id)

        if globals.agent_mode != "running":
            globals.print_status()
        globals.set_last_checked_seed_id(new_seed_id)

    def run(self):
        """
        Run the task.
        """
        self.analyze_seed_queue()
        # LLM calls whose seed AFL has not imported in time are unsolved
        llm_log.expire_pending(globals.llm_result_timeout_sec)


class Cond_Solver:
    def __init__(self, analyzer, source_code_dir, subject, args):
        self.analyzer = analyzer
        self.source_code_dir = source_code_dir
        self.subject = subject
        self.args = args

    def collect_trace(self, seed_id: int) -> tuple:
        """
        Construct the trace based on the seed.
        """
        seed = utils.retrive_seed(seed_id, globals.fuzzer_seed_queue)
        logging.debug(f"Retrieved seed: {seed}")
        dumped_trace = utils.dump_execution_trace(
            self.subject, self.args, seed)
        return dumped_trace, seed

    def slice_code(self, execution_trace: str, cond_key: str, branch: list,
                   context_level: int = None) -> str:
        # execute the command: analyzer branch source_code_dir constructed_trace --output SLICED_CODE.c
        # and get the sliced code in the file of SLICED_CODE.c
        current_path = os.getcwd()
        sliced_code_path = os.path.join(current_path, "SLICED_CODE.c")
        if os.path.exists(sliced_code_path):
            os.remove(sliced_code_path)
        command = [self.analyzer, "flip-branch", self.source_code_dir, execution_trace,
                   "--target", cond_key, "--coverage", str(branch), "--output", sliced_code_path, "--comments"]
        if context_level is None:
            command += ["--window", "10"]
        else:
            # method 2: the slice size of the roadblock's context level
            command += roadblock_state.slice_args(context_level)
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode != 0:
            logging.error("Failed to slice the code")
            return None
        return sliced_code_path

    def solve_cond(self, cond_key: str, branch: list, seed_id: int, attempt=None) -> bool:
        """
        Slice trace and prompt the LLM to generate new inputs.
        Return whether the condition is solvable.
        `attempt` (method 2) sets the slice size and records how the call ended.
        """
        # Step 1: collect the execution trace: OBSERVED_TRACE.dump
        execution_trace, seed_path = self.collect_trace(seed_id)
        # Step 2: slice the code based on the trace and the branch
        start_time = time.time()
        sliced_code_path = self.slice_code(execution_trace, cond_key, branch,
                                           attempt.level if attempt is not None else None)
        if sliced_code_path is None:
            if attempt is not None:
                attempt.on_slice_failed()
            return False
        extra_instruction = None
        if lookahead.enabled():
            # method 4: show the checks right behind this one
            if lookahead.append_to_slice(sliced_code_path, cond_key,
                                         attempt.level if attempt is not None else None):
                extra_instruction = lookahead.PROMPT_SENTENCE

        # Step 3: prompt the LLM to generate new inputs

        # cond_key example: /home/ubuntu/hybrid-fuzzing/subjects/binutils-gdb-ori/gas/as.c:1259
        # branch example: [1, 2]
        # solving_target example: as.c:1259,1-2
        # solving_target = cond_key.split(
        #     "/")[-1] + "," + "-".join(map(str, branch))

        # solving_target: replace the slash with semicolon
        solving_target = cond_key.replace(
            "/", "+") + "," + "-".join(map(str, branch))

        # number of lines of the sliced code put into the prompt
        sliced_code_lines = utils.count_lines(sliced_code_path)
        logging.info(
            f"Prompting for {solving_target} with {sliced_code_lines} lines of sliced code")

        res = prompt.generate_input_to_cond(
            sliced_code_path, seed_path, solving_target, sliced_code_lines, cond_key,
            attempt=attempt, extra_instruction=extra_instruction,
            answerer=generator.Answerer(cond_key, self.analyzer, self.source_code_dir,
                                        self.subject, self.args) if generator.enabled() else None)
        globals.incre_total_prompting_times()
        cut_time = time.time()
        duration = cut_time - start_time
        with open(globals.agent_solver_stats, "a") as f:
            f.write(
                f"{globals.total_prompting_times},{start_time},{cut_time},{duration},{solving_target},{seed_id},{res},{sliced_code_lines}\n")
        return res

    def select_cond(self, excluded: set = None) -> str:
        """
        Select a condition.
        `excluded` (method 2): conditions not to select. With method 3 on,
        deferred (input-independent) conditions are selected only when no
        other condition is left.
        """
        # Original design: model the conditon selection as a multi-armed bandit problem.
        # However, as there are so many conditions, adjusting the probability for each arm is time-consuming.
        # Therefore, we use a simple random selection for now. We will introduce some smart selection strategies in the future.
        excluded = set(excluded or ())
        if dict_stage.enabled():
            # method 1: a dictionary seed is waiting for AFL's verdict
            excluded |= dict_stage.excluded()
        if input_probe.enabled():
            cond = globals.select_interesting_cond(globals.COND_SELECTION_ALGO.FAVOR,
                                                   excluded=excluded | input_probe.deferred())
            if cond is not None:
                return cond
        return globals.select_interesting_cond(globals.COND_SELECTION_ALGO.FAVOR,
                                               excluded=excluded or None)

    def defer_if_input_independent(self, cond_key: str, seed_id) -> bool:
        """
        Method 3: check a roadblock once, before its first LLM call. True if it
        was deferred now (the caller ends the round without calling the LLM).
        """
        if not input_probe.enabled() or input_probe.is_checked(cond_key):
            return False
        seed_path = utils.retrive_seed(int(seed_id), globals.fuzzer_seed_queue)
        return input_probe.check(cond_key, seed_path, self.analyzer, self.source_code_dir,
                                 self.subject, self.args)

    def try_dictionary(self, cond_key: str, branch: list, seed_id) -> bool:
        """
        Method 1: the no-cost stage, once per roadblock, before its first LLM
        call. True if a candidate that flips the branch was queued (the caller
        ends the round without calling the LLM).
        """
        if not dict_stage.enabled() or dict_stage.is_tried(cond_key):
            return False
        execution_trace, seed_path = self.collect_trace(int(seed_id))
        if execution_trace is None:
            return False
        # the original slice (window 10 with declarations), whatever method 2 uses
        sliced_code_path = self.slice_code(execution_trace, cond_key, branch)
        if sliced_code_path is None:
            return False
        with open(sliced_code_path, "r", errors="replace") as f:
            slice_text = f.read()
        with globals.cond_status_lock:
            covered = {int(k) for k in globals.cond_status.get(cond_key, {}) if k.isdigit()}
        solving_target = cond_key.replace("/", "+") + "," + "-".join(map(str, branch))

        def save_seed(data: bytes) -> int:
            seed_number = globals.current_agent_input_id
            prompt.save_input_to_agent_queue(data, solving_target)
            return seed_number
        return dict_stage.run_stage(cond_key, seed_path, slice_text, covered, self.analyzer,
                                    self.source_code_dir, self.subject, self.args, save_seed)

    def select_seed(self, cond_key: str, excluded_seeds: set) -> tuple:
        """
        Select a seed that covers the condition.
        """
        return globals.select_seed_to_cond(cond_key, excluded_seeds, globals.SEED_SELECTION_ALGO.RANDOM)

    def make_verifier(self, cond_key: str, seed_id):
        """
        Method 2's immediate verdict for one roadblock and seed: a function
        that runs a saved input on the AutoTrace build (input_probe.Prober,
        with the fast check) and returns whether it takes a branch of the
        roadblock outside those covered now (as dict_stage.find_flip). The
        seed is run once, on the first input. None when the verdict is off.
        """
        if not globals.M2_IMMEDIATE_VERDICT:
            return None
        seed_path = utils.retrive_seed(int(seed_id), globals.fuzzer_seed_queue)
        with globals.cond_status_lock:
            covered = {int(k) for k in globals.cond_status.get(cond_key, {}) if k.isdigit()}
        prober = input_probe.Prober(self.analyzer, self.source_code_dir, self.subject,
                                    self.args, cond_key)
        ready = []

        def verify(input_path: str) -> bool:
            if not ready:
                with open(seed_path, "rb") as f:
                    seed = f.read()
                # the seed reaches the condition and takes covered branches only
                prober.set_seed(seed, seed_taken=frozenset(covered))
                ready.append(True)
            with open(input_path, "rb") as f:
                data = f.read()
            taken = prober.taken(data)
            logging.info(f"Immediate verdict for {cond_key}: branches {sorted(taken or ())}, "
                         f"covered {sorted(covered)} ({prober.last_how})")
            return bool(taken and set(taken) - covered)
        return verify

    def run_escalating(self):
        """
        Method 2 (project_docs/design_context_escalation.md). Same steps as
        `run`, except:
          - roadblocks waiting for a result or skipped are not selected;
          - each call uses the roadblock's context level;
          - after an environment error the round ends (and calls pause);
          - a condition is not removed after failed answers: the attempt cap
            decides. It is still removed, as in the original, when no seed
            could even be sliced (no LLM call happened);
          - with the immediate verdict (globals.M2_IMMEDIATE_VERDICT), an input
            that does not flip the roadblock is a counted failure and the LLM
            is called again at once, on the same seed, one level up, until the
            roadblock flips, is skipped (attempt cap) or the call fails.
        """
        if roadblock_state.in_cooldown():
            return
        cond = self.select_cond(excluded=roadblock_state.excluded())
        logging.debug(f"Selected condition: {cond}")
        if cond is None:
            return

        excluded_seeds: set = set()
        tries = 0
        slice_failures = 0
        while tries < globals.MAX_SELECTION_TRIES:
            branch, seed_id = self.select_seed(cond, excluded_seeds)
            if seed_id is None or branch is None:
                break
            excluded_seeds.add(seed_id)
            if self.defer_if_input_independent(cond, seed_id):
                return
            if self.try_dictionary(cond, branch, seed_id):
                globals.update_cond_interestingness(cond, -1)
                return
            verifier = self.make_verifier(cond, seed_id)
            for _ in range(globals.MAX_ROADBLOCK_ATTEMPTS):
                attempt = roadblock_state.Attempt(cond, verifier=verifier)
                generated = self.solve_cond(cond, branch, int(seed_id), attempt)
                if attempt.outcome != "not_flipped" or roadblock_state.is_skipped(cond):
                    break
                # immediate verdict: not flipped; again on this seed, one level up
            if attempt.outcome == "not_flipped":
                return  # skipped after the cap (or the bound above was reached)
            if generated:
                globals.update_cond_interestingness(cond, -1)
                return  # Only solve one condition at a time
            tries += 1
            if attempt.outcome == "env_error" or roadblock_state.is_skipped(cond):
                return
            if attempt.outcome == "slice_failed":
                slice_failures += 1
        if tries > 0 and slice_failures == tries:
            globals.shrink_interesting_conds(cond)

    def run(self):
        """
        Run the task.
        """
        if roadblock_state.enabled():
            self.run_escalating()
            return
        # Concrete steps:
        # 1. select an interesting condition from `interesting_conds`
        # 2. select a seed that covers the condition
        # 3. slice the trace to get the input description --> flip the condition by assigning different values
        # 4. prompt the LLM to generate new inputs based on the input description:
        #    - ask the LLM to decide whether it is input-related branch or not
        #       - if yes, generate new inputs
        #       - if no, select another seed that covers the condition to double-check the input description
        #         - after trying several times (i.e., 3 times), if the input description is still not input-related, remove the condition
        # 5. add the new inputs to the seed queue
        # 6. repeat the steps until generating a seed and added into the seed corpus (The point to stop the loop)
        #
        # Note that, in some sense, how to handle the cases the current uncovered branch relies on
        # other execution paths? --delegate the task to the LLM
        # running in the solver directory
        # globals.load_status()

        while True:
            cond = self.select_cond()
            logging.debug(f"Selected condition: {cond}")
            if cond is None:
                # handle the case when there is no interesting condition
                break

            excluded_seeds: set = set()
            selected_seed_counter = 0
            while selected_seed_counter < globals.MAX_SELECTION_TRIES:
                branch, seed_id = self.select_seed(cond, excluded_seeds)
                logging.debug(
                    f"Selected seed: {seed_id} with branch: {branch}")
                if seed_id is None or branch is None:
                    # handle the case when there is no seed that covers the condition
                    break
                excluded_seeds.add(seed_id)
                if self.defer_if_input_independent(cond, seed_id):
                    return
                if self.try_dictionary(cond, branch, seed_id):
                    globals.update_cond_interestingness(cond, -1)
                    return
                if self.solve_cond(cond, branch, int(seed_id)):
                    reward = -1
                    globals.update_cond_interestingness(cond, reward)
                    return  # Only solve one condition at a time
                else:
                    selected_seed_counter += 1
                    if selected_seed_counter == globals.MAX_SELECTION_TRIES:
                        globals.shrink_interesting_conds(cond)
                        break
