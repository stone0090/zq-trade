"""Run one blind inference. Only a fully validated final answer may escape."""

import json
import math
import os
import select
import selectors
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from decimal import Decimal


# Extra path protection for the child process, not full machine isolation.
_PROFILE = '''(version 1)(allow default)(deny file-read* file-write* (with errno ENOENT) (with no-log) (regex #"/AGENTS([.]override)?[.]md$") (regex #"/[.]codex/(memories(_v2)?|sessions|archived_sessions|skills|worktrees|prompts|plugins)(/|$)") (regex #"/[.]agents/skills(/|$)") (regex #"/[.]codex/(history[.]jsonl|session_index[.]jsonl)$") (regex #"/zq-trade(/|$)"))'''
_COMMAND = ("/usr/bin/sandbox-exec", "-p", _PROFILE, *shlex.split("""
codex exec --ignore-user-config --strict-config --ephemeral --sandbox read-only
--skip-git-repo-check -m gpt-6.3-astra
-c model_reasoning_effort=high -c project_doc_max_bytes=0
-c 'approval_policy="never"' -c 'web_search="disabled"'
-c 'history.persistence="none"' -c 'memories.use_memories=false'
-c 'memories.generate_memories=false' -c 'mcp_servers={}'
-c 'shell_environment_policy.inherit="none"' -c 'analytics.enabled=false'
-c 'feedback.enabled=false' -c 'check_for_update_on_startup=false'
-c 'skills.bundled.enabled=false'
--enable skip_host_skill_discovery --disable apps --disable hooks
--disable plugins --disable remote_plugin --disable memories --disable shell_tool
--disable unified_exec --disable shell_snapshot --disable browser_use
--disable computer_use --disable image_generation --disable multi_agent
--disable multi_agent_v2 --disable multi_agent_v2_dynamic_tools --disable code_mode
--disable view_image --disable sleep_tool --disable goals --disable in_app_browser
--disable in_app_local_automation --disable skill_mcp_dependency_install
--disable mcp_connection_sharing --disable workspace_dependencies
--disable standalone_web_search --disable daemon_auto_start --disable model_catalog_lookup
-c suppress_unstable_features_warning=true -c 'model_provider="blind_http"'
-c 'model_providers.blind_http={ name="OpenAI", wire_api="responses", requires_openai_auth=true, supports_websockets=false }'
--json --color never -
"""))
_INPUT_LIMIT = 1 << 20
_ANSWER_LIMIT = 64 << 10
_LINE_LIMIT = 512 << 10
_STREAM_LIMIT = 1 << 20
_REQUIRED = {"input_tokens", "output_tokens"}
_ALLOWED = _REQUIRED | {
    "cached_input_tokens", "reasoning_output_tokens", "cache_write_input_tokens",
}


class BlindRunnerError(Exception):
    """Redacted failure of input validation, execution, or output validation."""


def _reject(*_):
    raise BlindRunnerError("BLIND_RUNNER_ERROR")


def _require(ok):
    if not ok:
        _reject()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _validate_strings(value):
    if isinstance(value, str):
        _require("\0" not in value)
        value.encode("utf-8")  # Reject unpaired surrogates hidden by JSON escapes.
    elif isinstance(value, dict):
        for key, child in value.items():
            _validate_strings(key)
            _validate_strings(child)
    elif isinstance(value, list):
        for child in value:
            _validate_strings(child)


def _object(text, *, answer=False):
    value = json.loads(text, object_pairs_hook=_unique, parse_constant=_reject,
                       parse_float=Decimal, parse_int=Decimal if answer else int)
    _require(isinstance(value, dict))
    _validate_strings(value)
    return value


def _identifier(value):
    return isinstance(value, str) and value.strip()


def _event(index, line):
    event = _object(line.decode("utf-8"))
    if index == 0:
        _require(event.keys() == {"type", "thread_id"}
                 and event["type"] == "thread.started" and _identifier(event["thread_id"]))
    elif index == 1:
        _require(event == {"type": "turn.started"})
    elif index == 2:
        _require(event.keys() == {"type", "item"} and event["type"] == "item.completed")
        item = event["item"]
        _require(isinstance(item, dict) and item.keys() == {"type", "phase", "id", "text"}
                 and item["type"] == "agent_message" and item["phase"] == "final_answer"
                 and _identifier(item["id"]) and isinstance(item["text"], str))
        answer = item["text"].encode("utf-8")
        _require(len(answer) <= _ANSWER_LIMIT)
        _object(item["text"], answer=True)
        return answer
    elif index == 3:
        _require(event.keys() == {"type", "usage"} and event["type"] == "turn.completed")
        usage = event["usage"]
        _require(isinstance(usage, dict) and _REQUIRED <= usage.keys() <= _ALLOWED)
        for name, count in usage.items():
            if name == "cache_write_input_tokens" and count is None:
                continue
            _require(type(count) is int and count >= 0)
    else:
        _reject()


def _deadline(timeout):
    _require(type(timeout) in (int, float) and 0 < timeout <= 900 and math.isfinite(timeout))
    return time.monotonic() + timeout


def _remaining(deadline):
    left = deadline - time.monotonic()
    _require(left > 0)
    return left


def _exchange(proc, data, deadline):
    pending = memoryview(data)
    buffer = bytearray()
    total = index = 0
    answer = None
    with selectors.DefaultSelector() as selector:
        for pipe in (proc.stdin, proc.stdout):
            os.set_blocking(pipe.fileno(), False)
        selector.register(proc.stdout, selectors.EVENT_READ)
        selector.register(proc.stdin, selectors.EVENT_WRITE)
        while selector.get_map():
            for key, _ in selector.select(_remaining(deadline)):
                try:
                    if key.fileobj is proc.stdin:
                        sent = os.write(key.fd, pending[:65536])
                        _require(sent > 0)
                        pending = pending[sent:]
                        if not pending:
                            selector.unregister(proc.stdin)
                            proc.stdin.close()
                        continue
                    chunk = os.read(key.fd, 65536)
                except BlockingIOError:
                    continue

                total += len(chunk)
                _require(total <= _STREAM_LIMIT)
                buffer.extend(chunk)
                # EOF terminates an optional unterminated fourth line.
                if not chunk:
                    selector.unregister(proc.stdout)
                    if buffer:
                        buffer.append(10)
                while (end := buffer.find(b"\n")) >= 0:
                    _require(end <= _LINE_LIMIT)
                    result = _event(index, buffer[:end])
                    if index == 2:
                        answer = result
                    index += 1
                    del buffer[:end + 1]
                _require(len(buffer) <= _LINE_LIMIT and (index < 4 or not buffer))
                if not chunk:
                    _require(index == 4)

    _require(proc.wait(timeout=_remaining(deadline)) == 0)
    _remaining(deadline)
    return answer


def run(rendered: str, *, timeout: float = 180) -> bytes:
    """Return the original UTF-8 JSON object bytes, or raise BlindRunnerError."""
    try:
        deadline = _deadline(timeout)
        _require(isinstance(rendered, str) and 0 < len(rendered) <= _INPUT_LIMIT
                 and rendered.strip() and "\0" not in rendered)
        data = rendered.encode("utf-8")
        _require(len(data) <= _INPUT_LIMIT)
        env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"],
               "LANG": "en_US.UTF-8", "RUST_LOG": "off"}
        with tempfile.TemporaryDirectory(dir="/tmp") as cwd:
            _remaining(deadline)
            with subprocess.Popen(
                _COMMAND, cwd=cwd, env=env, start_new_session=True, bufsize=0,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            ) as proc:
                try:
                    return _exchange(proc, data, deadline)
                finally:
                    # Descendants can outlive the leader, even on success.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
    except Exception:
        raise BlindRunnerError("BLIND_RUNNER_ERROR") from None


def _read_prompt(deadline):
    fd = sys.stdin.fileno()
    data = bytearray()
    while len(data) <= _INPUT_LIMIT:
        ready, _, _ = select.select([fd], [], [], _remaining(deadline))
        _require(ready)
        chunk = os.read(fd, min(65536, _INPUT_LIMIT + 1 - len(data)))
        if not chunk:
            return data.decode("utf-8")
        data.extend(chunk)
    _reject()


def main():
    try:
        args = sys.argv[1:]
        if not args:
            timeout = 180
        elif len(args) == 2 and args[0] == "--timeout":
            timeout = float(args[1])
        elif len(args) == 1 and args[0].startswith("--timeout="):
            timeout = float(args[0].split("=", 1)[1])
        else:
            _reject()
        deadline = _deadline(timeout)
        prompt = _read_prompt(deadline)
        pending = memoryview(run(prompt, timeout=_remaining(deadline)))
        while pending:
            sent = os.write(sys.stdout.fileno(), pending)
            _require(sent > 0)
            pending = pending[sent:]
        return 0
    except (Exception, KeyboardInterrupt):
        sys.stderr.buffer.write(b"BLIND_RUNNER_ERROR\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
