"""
Prompt Construction for AFL Agent
"""
import os
import logging
import json
import globals
import ast
import time
import llm_client
import llm_log

# Tactic-1: We split this task into simper sub-tasks to make it easier to solve.
# Tactic-2: Instruct the model to think before generating the input.
SYSTEM_PROMPT = """You are an expert in concolic testing, working with a variant of concolic execution. In this variant, a new input is generated based on the code sliced from the program and the provided input.

I will provide the sliced code and an input. The provided input can be in valid/broken format. Your task is to generate a new input that satisfies the assertion in the sliced code. The assertion is reached during execution with the provided input but is not satisfied.

Follow these steps to generate the new input: \n
1. Review the sliced code and the provided input. \n
2. Modify the input fields as needed or havoc the whole input to satisfy the assertion.\n
3. Generate a new input that satisfies the assertion. \n

Note that, your task is not to correct the input format, but to generate a new input that satisfies the assertion.
"""


def prepare_prompt(sliced_code_path: str, seed_path: str) -> str:
    """
    Prepare the prompt for the condition.
    """
    # read the seed content from the seed path
    with open(seed_path, "rb") as f:
        seed_content = f.read()
    with open(sliced_code_path, "r") as f:
        sliced_code = f.read()

    # Tactic-3: Format the model answer to make it machine-readable.
    # Write the answer in the format: "No" or "{answer: <Put Generated Input here>}"
    return (
        f"You are testing the program: {globals.program_name}.\n"
        "The following is the sliced code and the provided input. \n"
        "Generate a new input based on the sliced code to satisfy the assertion, and your answer should be the generated input. Please keep the same format with the given input.\n"
        "Write your answer in the consistent format: ```my_answer: <Put your answer here>```.\n\n"
        "The sliced code is as follows:\n"
        f"```{sliced_code}```\n\n"
        "The provided input is as follows:\n"
        f"```{seed_content}```\n\n"
    )


def save_input_to_agent_queue(input_content: bytes, solving_target: str):
    """
    Save the input to the agent queue. Returns the file's path (None if the
    input could not be written).
    """
    input_name = "id:" + \
        ("%d" % globals.current_agent_input_id).rjust(
            6, "0") + "," + solving_target
    input_path = os.path.join(globals.agent_seed_queue, input_name)

    # if input_content is bytes, write it directly
    if isinstance(input_content, bytes):
        with open(input_path, "wb") as f:
            f.write(input_content)
    elif isinstance(input_content, str):
        with open(input_path, "w") as f:
            f.write(input_content)
    else:
        logging.error("Unsupported input type")
        try:
            input_content_str = str(input_content)
        except Exception as e:
            logging.error(f"Failed to convert the input to string: {e}")
            return

        with open(input_path, "w") as f:
            f.write(input_content_str)

    globals.incre_current_agent_input_id()
    return input_path


def save_llm_io(messages: list, response_text, meta: dict) -> None:
    """
    Save the full prompt and response of one LLM call into `globals.llm_io_dir`.
    Files: call_<id>_prompt.txt, call_<id>_response.txt (if any), call_<id>_meta.json
    """
    if not globals.llm_io_dir:
        return
    try:
        os.makedirs(globals.llm_io_dir, exist_ok=True)
        prefix = os.path.join(globals.llm_io_dir,
                              "call_%06d" % meta["call_id"])
        with open(prefix + "_prompt.txt", "w") as f:
            for message in messages:
                f.write(f"===== {message['role']} =====\n")
                f.write(message["content"])
                f.write("\n")
        if response_text is not None:
            with open(prefix + "_response.txt", "w") as f:
                f.write(response_text)
        with open(prefix + "_meta.json", "w") as f:
            json.dump(meta, f, indent=4)
    except Exception as e:
        logging.error(f"Failed to save the LLM prompt/response: {e}")


def generate_input_to_cond(sliced_code_path: str, seed_path: str, solving_target: str,
                           sliced_code_lines: int = None, cond_key: str = None,
                           attempt=None, extra_instruction: str = None,
                           answerer=None) -> bool:
    """
    Generate the input based on the sliced code and the branch.
    `attempt` (method 2, roadblock_state.Attempt) gets the context level for the
    log and is told how each call ended; None keeps the original behaviour.
    `extra_instruction` (method 4) is appended to the original prompt text.
    `answerer` (method 5, generator.Answerer): the answer instruction asks for a
    generator program, and the answerer turns the response into the input.
    """
    roadblock = llm_log.roadblock_from_cond_key(cond_key)
    prompt = prepare_prompt(sliced_code_path, seed_path)
    if answerer is not None:
        import generator
        prompt = generator.generator_prompt(prompt)
    if extra_instruction:
        prompt += extra_instruction

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    if globals.agent_mode != "running":

        # save the messages to the json file for debugging
        messages_path = os.path.join(globals.agent_output_dir, "messages.json")
        with open(messages_path, "w") as f:
            json.dump(messages, f)

        # save the sliced code to the agent queue
        cur_sliced_code = ("%d" % globals.current_agent_input_id).rjust(
            6, "0") + "-" + solving_target + "-" + os.path.basename(seed_path) + ".c"
        cur_sliced_code_path = os.path.join(
            globals.agent_message_queue, cur_sliced_code)
        os.system(f"cp {sliced_code_path} {cur_sliced_code_path}")

    # run each prompt for multiple times
    res_list = []
    for run_times in range(globals.prompting_times):

        if run_times > globals.prompting_times // 2:
            if all(x == res_list[0] for x in res_list):
                return res_list[0]

        meta = {
            "call_id": globals.next_llm_call_id(),
            "solving_target": solving_target,
            "seed_path": seed_path,
            "sliced_code_path": sliced_code_path,
            "sliced_code_lines": sliced_code_lines,
            "model": globals.llm_model,
            # not supported by `claude -p`
            "temperature": None,
            "top_p": None,
            "max_tokens": None,
            "start_time": time.time(),
        }
        result = llm_client.call_llm(SYSTEM_PROMPT, prompt)
        meta["end_time"] = time.time()
        meta["model"] = result.model or globals.llm_model
        meta["finish_reason"] = result.subtype
        meta["stop_reason"] = result.stop_reason
        meta["latency_sec"] = result.latency_sec
        meta["wait_sec"] = result.wait_sec
        meta["usage"] = result.usage
        record = llm_log.make_record(
            roadblock, "call", "stalled", event_time=meta["end_time"],
            model=meta["model"],
            input_tokens=llm_client.total_input_tokens(result.usage),
            cache_write_tokens=llm_client.cache_write_tokens(result.usage),
            cache_read_tokens=llm_client.cache_read_tokens(result.usage),
            output_tokens=llm_client.output_tokens(result.usage),
            prompt_lines=sliced_code_lines,
            latency_sec=round(result.latency_sec, 3),
            wait_sec=round(result.wait_sec, 3),
            context_level=attempt.level if attempt is not None else None)

        if not result.ok:
            logging.error(
                f"Failed to generate the input: {result.error_kind}: {result.error_message}")
            meta["error"] = f"{result.error_kind}: {result.error_message}"
            save_llm_io(messages, result.text, meta)
            record["result"] = "error"
            llm_log.write_record(record)
            if attempt is not None:
                attempt.on_env_error(result.error_kind)
            res_list.append(False)
            continue
        save_llm_io(messages, result.text, meta)
        answer = result.text.strip()

        more_answers = []
        if answerer is not None:
            # method 5: run the generator program; queue all of its inputs, or
            # pick one (first version, and always with method 2's verdict)
            if globals.GEN_QUEUE_ALL and attempt is None:
                # size check right before queueing: oversize inputs are dropped
                # whole and logged (generator.admit, MAX_GEN_INPUT_BYTES)
                answers = [a for a in answerer.answer_all(answer)
                           if generator.admit(a, cond_key, meta["call_id"])]
                answer = answers[0] if answers else None
                more_answers = answers[1:]
            else:
                answer = answerer.answer(answer, meta["call_id"])
            answerer.save_program(meta["call_id"])
            if answer is None:
                record["result"] = "error"
                llm_log.write_record(record)
                if attempt is not None:
                    attempt.on_bad_answer()
                res_list.append(False)
                continue
        # Search the part ```answer: <Put Generated Input here>``` from the answer
        # and extract the generated input content if found
        elif "```my_answer: " not in answer:
            logging.error("No answer found in the response")
            record["result"] = "error"
            llm_log.write_record(record)
            if attempt is not None:
                attempt.on_bad_answer()
            res_list.append(False)
            continue
        else:
            answer = answer.split("```my_answer: ")[1].split("```")[0]
            # answer = eval(answer)
            try:
                answer = ast.literal_eval(answer)
                if isinstance(answer, str):
                    answer = bytes(answer, 'utf-8')
            except Exception as e:
                logging.error(f"Failed to evaluate the answer: {e}")

        if answer is None:
            record["result"] = "error"
            llm_log.write_record(record)
            if attempt is not None:
                attempt.on_bad_answer()
            res_list.append(False)
            continue
        # the seed is saved as id:<seed_id>; AFL names its import sync:agent,src:<seed_id>
        seed_id = globals.current_agent_input_id
        input_path = save_input_to_agent_queue(answer, solving_target)
        # method 5 (queue all): the call's other inputs, as seeds of one group
        extra_seed_ids = []
        for more in more_answers:
            more_id = globals.current_agent_input_id
            if save_input_to_agent_queue(more, solving_target):
                extra_seed_ids.append(more_id)
        if extra_seed_ids:
            globals.set_seed_group([seed_id] + extra_seed_ids)
        # method 2's immediate verdict: run the saved input now (None: not used)
        flipped = attempt.verify(input_path) if attempt is not None and input_path else None
        if globals.llm_io_dir:
            # lets tools match the saved call with AFL's import (sync:agent,src:<id>)
            meta["agent_seed_id"] = seed_id
            if extra_seed_ids:
                meta["agent_seed_ids"] = [seed_id] + extra_seed_ids
            if flipped is not None:
                meta["immediate_flipped"] = flipped
            save_llm_io(messages, result.text, meta)
        on_result = None
        if attempt is not None:
            if flipped is not None:
                attempt.on_verified(seed_id, flipped)
            else:
                attempt.on_generated(seed_id)
                on_result = (lambda res, sid=seed_id: attempt.on_result(sid, res))
        llm_log.add_pending(seed_id, record, meta["end_time"], on_result=on_result,
                            extra_seed_ids=extra_seed_ids)
        res_list.append(True)

    # return True if most of the prompting results is True
    return sum(res_list) > globals.prompting_times // 2
