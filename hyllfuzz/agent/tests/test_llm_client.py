"""
Unit tests for the claude -p client and the llm_calls.jsonl log.
The CLI is never run: subprocess.run is replaced with fake outputs.

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import globals  # noqa: E402
import llm_client  # noqa: E402
import llm_log  # noqa: E402
import prompt  # noqa: E402

SUCCESS = {
    "type": "result", "subtype": "success", "is_error": False,
    "result": "```my_answer: b'ABC'```", "stop_reason": "end_turn",
    "api_error_status": None, "duration_ms": 1200,
    "usage": {"input_tokens": 10, "cache_creation_input_tokens": 600,
              "cache_read_input_tokens": 30, "output_tokens": 7,
              "service_tier": "standard"},
    "modelUsage": {"claude-sonnet-5-5": {"inputTokens": 10}},
}


def completed(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(args=["claude"], returncode=returncode,
                                       stdout=stdout, stderr=stderr)


def as_json(**overrides):
    data = dict(SUCCESS)
    data.update(overrides)
    return json.dumps(data)


class CallLLMTest(unittest.TestCase):

    def setUp(self):
        llm_client._cooldown_until = 0.0

    def call(self, fake=None, side_effect=None, **kwargs):
        with mock.patch.object(llm_client.subprocess, "run",
                               return_value=fake, side_effect=side_effect) as run:
            result = llm_client.call_llm("SYSTEM", "USER", cooldown_sec=0, **kwargs)
        return result, run

    def test_success_returns_text_full_usage_and_latency(self):
        result, run = self.call(completed(as_json()))
        self.assertTrue(result.ok)
        self.assertEqual(result.text, "```my_answer: b'ABC'```")
        self.assertEqual(result.usage, SUCCESS["usage"])
        self.assertEqual(result.model, "claude-sonnet-5-5")
        self.assertGreaterEqual(result.latency_sec, 0)
        self.assertEqual(llm_client.total_input_tokens(result.usage), 640)
        self.assertEqual(llm_client.output_tokens(result.usage), 7)
        self.assertEqual(llm_client.cache_write_tokens(result.usage), 600)
        self.assertEqual(llm_client.cache_read_tokens(result.usage), 30)

    def test_cache_tokens_default_to_zero(self):
        self.assertEqual(llm_client.cache_write_tokens({}), 0)
        self.assertEqual(llm_client.cache_read_tokens({"cache_read_input_tokens": None}), 0)
        self.assertEqual(llm_client.cache_write_tokens(None), 0)

    def test_command_uses_no_tools_and_an_empty_temp_dir(self):
        seen = {}

        def fake_run(cmd, **kwargs):
            seen["cmd"] = cmd
            seen["cwd"] = kwargs["cwd"]
            seen["listing"] = os.listdir(kwargs["cwd"])
            seen["input"] = kwargs["input"]
            return completed(as_json())

        result, _ = self.call(side_effect=fake_run)
        self.assertTrue(result.ok)
        cmd = seen["cmd"]
        self.assertEqual(cmd[:4], ["claude", "-p", "--output-format", "json"])
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], "SYSTEM")
        self.assertEqual(cmd[cmd.index("--model") + 1], globals.llm_model)
        for flag in ("--safe-mode", "--strict-mcp-config",
                     "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, cmd)
        self.assertEqual(seen["listing"], [])
        self.assertFalse(os.path.exists(seen["cwd"]))
        self.assertEqual(seen["input"], "USER")

    def test_empty_response(self):
        result, _ = self.call(completed(as_json(result="   ")))
        self.assertEqual(result.error_kind, llm_client.ERROR_EMPTY)
        self.assertEqual(llm_client.total_input_tokens(result.usage), 640)

    def test_empty_stdout(self):
        result, _ = self.call(completed(""))
        self.assertEqual(result.error_kind, llm_client.ERROR_EMPTY)

    def test_json_parse_failure(self):
        result, _ = self.call(completed("this is not json {"))
        self.assertEqual(result.error_kind, llm_client.ERROR_JSON)
        self.assertIsNone(result.text)

    def test_json_that_is_not_an_object(self):
        result, _ = self.call(completed("[1, 2, 3]"))
        self.assertEqual(result.error_kind, llm_client.ERROR_JSON)

    def test_timeout(self):
        result, _ = self.call(side_effect=subprocess.TimeoutExpired("claude", 5),
                              timeout_sec=5)
        self.assertEqual(result.error_kind, llm_client.ERROR_TIMEOUT)
        self.assertEqual(result.usage, {})

    def test_rate_limit_reported_in_json(self):
        result, _ = self.call(completed(as_json(
            is_error=True, subtype="success", api_error_status=429,
            result="API Error: 429 rate_limit_error"), returncode=1))
        self.assertEqual(result.error_kind, llm_client.ERROR_RATE_LIMIT)

    def test_usage_limit_message_without_status(self):
        result, _ = self.call(completed(as_json(
            is_error=True, api_error_status=None,
            result="Claude AI usage limit reached|1767225600")))
        self.assertEqual(result.error_kind, llm_client.ERROR_RATE_LIMIT)

    def test_rate_limit_in_stderr_only(self):
        result, _ = self.call(completed("", stderr="Error: 429 Too Many Requests",
                                        returncode=1))
        self.assertEqual(result.error_kind, llm_client.ERROR_RATE_LIMIT)

    def test_other_cli_error(self):
        result, _ = self.call(completed("", stderr="Invalid API key", returncode=1))
        self.assertEqual(result.error_kind, llm_client.ERROR_CLI)

    def test_cli_not_installed(self):
        result, _ = self.call(side_effect=FileNotFoundError("claude"))
        self.assertEqual(result.error_kind, llm_client.ERROR_CLI)

    def test_rate_limit_starts_a_cooldown_reported_as_wait_sec(self):
        limited = completed(as_json(is_error=True, api_error_status=429,
                                    result="rate limit"), returncode=1)
        with mock.patch.object(llm_client.subprocess, "run", return_value=limited):
            first = llm_client.call_llm("S", "U", cooldown_sec=30)
        self.assertEqual(first.wait_sec, 0.0)
        with mock.patch.object(llm_client.subprocess, "run", return_value=completed(as_json())), \
                mock.patch.object(llm_client.time, "sleep") as sleep:
            second = llm_client.call_llm("S", "U", cooldown_sec=30)
        self.assertTrue(second.ok)
        sleep.assert_called_once()
        self.assertGreater(second.wait_sec, 25)


class GenerateInputTest(unittest.TestCase):
    """
    The whole path: prompt.generate_input_to_cond -> llm_calls.jsonl.
    """

    def setUp(self):
        llm_client._cooldown_until = 0.0
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.src_dir = os.path.join(root, "src")
        self.queue = os.path.join(root, "out", "agent", "queue")
        os.makedirs(self.src_dir)
        os.makedirs(self.queue)
        self.log_path = os.path.join(root, "out", "agent", "llm_calls.jsonl")
        llm_log.init(self.log_path, run_id="out", source_code_dir=self.src_dir)

        self.slice = os.path.join(root, "SLICED_CODE.c")
        with open(self.slice, "w") as f:
            f.write("int main() {\n  assert(x == 1);\n}\n")
        self.seed = os.path.join(root, "seed")
        with open(self.seed, "wb") as f:
            f.write(b"xyz")

        self.saved = {name: getattr(globals, name) for name in
                      ("agent_seed_queue", "current_agent_input_id", "llm_io_dir", "agent_mode")}
        globals.agent_seed_queue = self.queue
        globals.current_agent_input_id = 0
        globals.llm_io_dir = ""
        globals.agent_mode = "running"
        self.cond_key = os.path.join(self.src_dir, "parse.c") + ":42"

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(globals, name, value)
        self.tmp.cleanup()

    def generate(self, fake=None, side_effect=None):
        with mock.patch.object(llm_client.subprocess, "run",
                               return_value=fake, side_effect=side_effect):
            return prompt.generate_input_to_cond(self.slice, self.seed, "target,1", 3,
                                                 self.cond_key)

    def records(self):
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(line) for line in f]

    def assert_one_error_record(self):
        records = self.records()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(set(record), set(llm_log.FIELDS))
        self.assertEqual(record["result"], "error")
        self.assertEqual(record["decision"], "call")
        self.assertEqual(record["reason"], "stalled")
        self.assertEqual(record["roadblock"], "parse.c:42")
        self.assertEqual(record["prompt_lines"], 3)
        self.assertEqual(record["new_edges"], 0)
        return record

    def test_each_failure_is_recorded_as_error_and_does_not_raise(self):
        cases = {
            "empty": dict(fake=completed(as_json(result=""))),
            "json": dict(fake=completed("not json")),
            "timeout": dict(side_effect=subprocess.TimeoutExpired("claude", 300)),
            "rate_limit": dict(fake=completed(as_json(is_error=True, api_error_status=429,
                                                      result="rate limit"), returncode=1)),
            "no_answer_block": dict(fake=completed(as_json(result="I cannot help with that."))),
        }
        for name, fake in cases.items():
            with self.subTest(name):
                llm_client._cooldown_until = 0.0
                if os.path.exists(self.log_path):
                    os.remove(self.log_path)
                self.assertFalse(self.generate(**fake))
                self.assertEqual(os.listdir(self.queue), [])
                self.assert_one_error_record()

    def test_failed_call_still_counts_its_tokens(self):
        self.generate(fake=completed(as_json(result="")))
        record = self.assert_one_error_record()
        self.assertEqual(record["input_tokens"], 640)
        self.assertEqual(record["cache_write_tokens"], 600)
        self.assertEqual(record["cache_read_tokens"], 30)
        self.assertEqual(record["output_tokens"], 7)
        self.assertIsNone(record["context_level"])

    def test_success_waits_for_afl_then_records_solved(self):
        self.assertTrue(self.generate(fake=completed(as_json())))
        self.assertEqual(os.listdir(self.queue), ["id:000000,target,1"])
        with open(os.path.join(self.queue, "id:000000,target,1"), "rb") as f:
            self.assertEqual(f.read(), b"ABC")
        self.assertEqual(self.records(), [])
        self.assertEqual(llm_log.pending_count(), 1)

        self.assertTrue(llm_log.resolve_imported(0, time.time(), 600))
        records = self.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["result"], "solved")
        self.assertEqual(records[0]["input_tokens"], 640)
        self.assertEqual(records[0]["cache_write_tokens"], 600)
        self.assertEqual(records[0]["cache_read_tokens"], 30)
        self.assertEqual(records[0]["model"], "claude-sonnet-5-5")
        self.assertEqual(llm_log.pending_count(), 0)

    def test_seed_not_imported_in_time_is_unsolved(self):
        self.generate(fake=completed(as_json()))
        self.assertEqual(llm_log.expire_pending(600, now=time.time() + 601), 1)
        self.assertEqual([r["result"] for r in self.records()], ["unsolved"])

    def test_late_import_is_unsolved(self):
        self.generate(fake=completed(as_json()))
        llm_log.resolve_imported(0, time.time() + 700, 600)
        self.assertEqual([r["result"] for r in self.records()], ["unsolved"])

    def test_pending_calls_are_unsolved_when_the_run_ends(self):
        self.generate(fake=completed(as_json()))
        self.assertEqual(llm_log.flush_pending(), 1)
        self.assertEqual([r["result"] for r in self.records()], ["unsolved"])


class LogFormatTest(unittest.TestCase):

    def test_roadblock_is_relative_to_the_source_dir(self):
        llm_log.init("/dev/null", "r", source_code_dir="/work/src")
        self.assertEqual(llm_log.roadblock_from_cond_key("/work/src/a/b.c:7"), "a/b.c:7")
        self.assertEqual(llm_log.roadblock_from_cond_key("/other/c.c:9"), "/other/c.c:9")
        self.assertIsNone(llm_log.roadblock_from_cond_key(None))

    def test_record_has_every_field_with_defaults(self):
        llm_log.init("/dev/null", "r")
        record = llm_log.make_record("f.c:1", "defer", "input_independent")
        self.assertEqual(tuple(record), llm_log.FIELDS)
        self.assertIsNone(record["model"])
        self.assertIsNone(record["result"])
        self.assertEqual(record["input_tokens"], 0)
        self.assertEqual(record["wait_sec"], 0)
        self.assertEqual(record["cache_write_tokens"], 0)
        self.assertEqual(record["cache_read_tokens"], 0)
        self.assertIsNone(record["context_level"])

    def test_written_line_has_the_new_fields_and_context_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "llm_calls.jsonl")
            llm_log.init(path, "r")
            llm_log.write_record(llm_log.make_record(
                "f.c:1", "call", "stalled", input_tokens=640,
                cache_write_tokens=600, cache_read_tokens=30, context_level=1))
            with open(path) as f:
                line = json.loads(f.readline())
        self.assertEqual(list(line), list(llm_log.FIELDS))
        self.assertEqual((line["cache_write_tokens"], line["cache_read_tokens"],
                          line["context_level"]), (600, 30, 1))

    def test_elapsed_is_measured_from_afl_start_time(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("start_time        : 1000\nlast_update       : 2000\n")
        try:
            llm_log.init("/dev/null", "r", fuzzer_stats=f.name)
            record = llm_log.make_record("f.c:1", "call", "stalled", event_time=1060.5)
            self.assertEqual(record["elapsed_sec"], 60.5)
        finally:
            os.remove(f.name)


if __name__ == "__main__":
    unittest.main()
