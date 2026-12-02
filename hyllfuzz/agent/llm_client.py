"""
LLM client for the agent: calls the Claude Code CLI in non-interactive mode
(`claude -p --output-format json`) with no tools, from an empty temporary
directory.

The client never raises: every failure (empty response, unparsable output,
timeout, rate limit, CLI error) comes back as an LLMResult whose `error_kind`
is set, so the caller can record it and carry on.

It can be run on its own, without the fuzzer:
    python3 llm_client.py "Reply with OK"
"""
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

try:
    import globals as agent_globals
except ImportError:  # pragma: no cover - only when copied out of the agent dir
    agent_globals = None

ERROR_EMPTY = "empty"
ERROR_JSON = "json_parse"
ERROR_TIMEOUT = "timeout"
ERROR_RATE_LIMIT = "rate_limit"
ERROR_CLI = "cli_error"

_RATE_LIMIT_PATTERN = re.compile(
    r"rate[ _-]?limit|usage limit|limit reached|too many requests|\b429\b|overloaded",
    re.IGNORECASE)

# After a rate-limit error no call is sent before this monotonic time.
_cooldown_lock = threading.Lock()
_cooldown_until = 0.0


@dataclass
class LLMResult:
    """
    Outcome of one LLM call. `text` is the response body, `usage` the CLI's
    full usage object, `latency_sec` the time spent in the CLI and `wait_sec`
    the time spent waiting for a rate-limit cooldown before the call.
    """
    text: Optional[str]
    usage: dict = field(default_factory=dict)
    latency_sec: float = 0.0
    wait_sec: float = 0.0
    model: Optional[str] = None
    subtype: Optional[str] = None
    stop_reason: Optional[str] = None
    error_kind: Optional[str] = None
    error_message: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error_kind is None


def _setting(name: str, default):
    return getattr(agent_globals, name, default) if agent_globals else default


def build_command(cli: str, model: str, system_prompt: str) -> list:
    """
    The `claude -p` command line. The system prompt replaces Claude Code's
    default one; tools, user settings, CLAUDE.md, plugins, hooks, MCP servers
    and slash commands are turned off. The user prompt goes through stdin.
    """
    return [cli, "-p", "--output-format", "json",
            "--model", model,
            "--system-prompt", system_prompt,
            "--tools", "",
            "--safe-mode",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence"]


def total_input_tokens(usage: dict) -> int:
    """
    Input tokens the model read: plain input plus cache creation plus cache reads.
    """
    if not isinstance(usage, dict):
        return 0
    return sum(int(usage.get(key) or 0) for key in
               ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def cache_write_tokens(usage: dict) -> int:
    """
    Input tokens written to the prompt cache (`cache_creation_input_tokens`).
    """
    if not isinstance(usage, dict):
        return 0
    return int(usage.get("cache_creation_input_tokens") or 0)


def cache_read_tokens(usage: dict) -> int:
    """
    Input tokens read from the prompt cache (`cache_read_input_tokens`).
    """
    if not isinstance(usage, dict):
        return 0
    return int(usage.get("cache_read_input_tokens") or 0)


def output_tokens(usage: dict) -> int:
    if not isinstance(usage, dict):
        return 0
    return int(usage.get("output_tokens") or 0)


def _is_rate_limit(api_error_status, *messages) -> bool:
    if api_error_status in (429, "429"):
        return True
    return any(m and _RATE_LIMIT_PATTERN.search(m) for m in messages)


def parse_output(stdout: str, stderr: str, returncode: int,
                 latency_sec: float, requested_model: str) -> LLMResult:
    """
    Turn the CLI's output into an LLMResult.
    """
    stdout = stdout or ""
    stderr = stderr or ""

    if not stdout.strip():
        if returncode != 0:
            kind = ERROR_RATE_LIMIT if _is_rate_limit(None, stderr) else ERROR_CLI
            return LLMResult(None, latency_sec=latency_sec, model=requested_model,
                             error_kind=kind,
                             error_message=f"exit code {returncode}: {stderr.strip()[:500]}")
        return LLMResult(None, latency_sec=latency_sec, model=requested_model,
                         error_kind=ERROR_EMPTY, error_message="empty output from the CLI")

    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as e:
        if returncode != 0:
            kind = ERROR_RATE_LIMIT if _is_rate_limit(None, stdout, stderr) else ERROR_CLI
            return LLMResult(None, latency_sec=latency_sec, model=requested_model,
                             error_kind=kind,
                             error_message=f"exit code {returncode}: {(stderr or stdout).strip()[:500]}")
        return LLMResult(None, latency_sec=latency_sec, model=requested_model,
                         error_kind=ERROR_JSON, error_message=f"invalid JSON: {e}")

    if not isinstance(data, dict):
        return LLMResult(None, latency_sec=latency_sec, model=requested_model,
                         error_kind=ERROR_JSON, error_message="JSON output is not an object")

    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    model_usage = data.get("modelUsage")
    model = next(iter(model_usage), requested_model) if isinstance(
        model_usage, dict) and model_usage else requested_model
    text = data.get("result")
    result = LLMResult(text if isinstance(text, str) else None, usage=usage,
                       latency_sec=latency_sec, model=model,
                       subtype=data.get("subtype"), stop_reason=data.get("stop_reason"))

    if data.get("is_error") or returncode != 0:
        message = text if isinstance(text, str) and text else stderr.strip()
        result.error_kind = ERROR_RATE_LIMIT if _is_rate_limit(
            data.get("api_error_status"), message, stderr) else ERROR_CLI
        result.error_message = (message or f"exit code {returncode}")[:500]
    elif result.text is None or not result.text.strip():
        result.error_kind = ERROR_EMPTY
        result.error_message = "empty response"
    return result


def _wait_for_cooldown() -> float:
    with _cooldown_lock:
        remaining = _cooldown_until - time.monotonic()
    if remaining <= 0:
        return 0.0
    time.sleep(remaining)
    return remaining


def _start_cooldown(seconds: float) -> None:
    global _cooldown_until
    with _cooldown_lock:
        _cooldown_until = max(_cooldown_until, time.monotonic() + seconds)


def call_llm(system_prompt: str, user_prompt: str, model: Optional[str] = None,
             timeout_sec: Optional[float] = None, cli: Optional[str] = None,
             cooldown_sec: Optional[float] = None) -> LLMResult:
    """
    Send one prompt to the LLM and return the result. Never raises.
    """
    model = model or _setting("llm_model", "sonnet")
    timeout_sec = timeout_sec or _setting("llm_timeout_sec", 300)
    cli = cli or _setting("llm_cli", "claude")
    cooldown_sec = _setting("llm_rate_limit_cooldown_sec",
                            60) if cooldown_sec is None else cooldown_sec

    wait_sec = _wait_for_cooldown()
    command = build_command(cli, model, system_prompt)
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="llm_call_") as workdir:
            proc = subprocess.run(command, input=user_prompt, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace",
                                  timeout=timeout_sec, cwd=workdir)
        result = parse_output(proc.stdout, proc.stderr, proc.returncode,
                              time.monotonic() - start, model)
    except subprocess.TimeoutExpired:
        result = LLMResult(None, latency_sec=time.monotonic() - start, model=model,
                           error_kind=ERROR_TIMEOUT,
                           error_message=f"no response within {timeout_sec} s")
    except Exception as e:  # e.g. the CLI is not installed
        result = LLMResult(None, latency_sec=time.monotonic() - start, model=model,
                           error_kind=ERROR_CLI, error_message=repr(e))

    result.wait_sec = wait_sec
    if result.error_kind == ERROR_RATE_LIMIT and cooldown_sec > 0:
        _start_cooldown(cooldown_sec)
    return result


def _main(argv: list) -> int:
    if len(argv) < 2:
        print('usage: python3 llm_client.py "<prompt>" [system prompt]', file=sys.stderr)
        return 2
    system_prompt = argv[2] if len(argv) > 2 else "You are a helpful assistant."
    result = call_llm(system_prompt, argv[1])
    print(json.dumps({
        "ok": result.ok,
        "error_kind": result.error_kind,
        "error_message": result.error_message,
        "model": result.model,
        "latency_sec": round(result.latency_sec, 3),
        "wait_sec": round(result.wait_sec, 3),
        "input_tokens": total_input_tokens(result.usage),
        "cache_write_tokens": cache_write_tokens(result.usage),
        "cache_read_tokens": cache_read_tokens(result.usage),
        "output_tokens": output_tokens(result.usage),
        "text": result.text,
    }, ensure_ascii=False, indent=2))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
