import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "gt_blind_runner.py"
SPEC = importlib.util.spec_from_file_location("runner", SCRIPT)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)

PYTHON = (sys.executable, "-I", "-B", "-c")
SECRET = "私密输入 '$HOME'\n--option"
ANSWER = ' \n{ "值": 1.2345678901234567890123, "n": 1e-300, "s": "\\u0061" }\t'
USAGE = dict(input_tokens=1, output_tokens=0, cached_input_tokens=0,
             reasoning_output_tokens=2, cache_write_input_tokens=None)


def events(answer=ANSWER):
    return [
        dict(type="thread.started", thread_id="thread"),
        dict(type="turn.started"),
        dict(type="item.completed", item=dict(type="agent_message", phase="final_answer",
                                              id="message", text=answer)),
        dict(type="turn.completed", usage=USAGE.copy()),
    ]


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def stream(rows):
    return b"".join(encode(row) + b"\n" for row in rows)


GOOD = stream(events())
READ = "import sys,os,time,signal\ndata=sys.stdin.buffer.read()\n"


def emit(output=GOOD):
    return READ + f"sys.stdout.buffer.write({output!r});sys.stdout.flush()\n"


def fake(source, prompt=SECRET, timeout=4):
    with patch.object(runner, "_COMMAND", (*PYTHON, source)):
        return runner.run(prompt, timeout=timeout)


def cli_command(source, args):
    bootstrap = f"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location("runner", {str(SCRIPT)!r})
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
r._COMMAND = {(*PYTHON, source)!r}
sys.exit(r.main())
"""
    return [*PYTHON, bootstrap, *args]


def cli(source, data=SECRET.encode(), args=()):
    return subprocess.run(cli_command(source, args), input=data, capture_output=True, timeout=8)


class BlindRunnerTests(unittest.TestCase):
    def rejected(self, source, prompt=SECRET, timeout=4):
        with self.assertRaisesRegex(runner.BlindRunnerError, "^BLIND_RUNNER_ERROR$"):
            fake(source, prompt, timeout)

    def test_launch(self):
        configs = [
            "model_reasoning_effort=high", "project_doc_max_bytes=0",
            'approval_policy="never"', 'web_search="disabled"', 'history.persistence="none"',
            "memories.use_memories=false", "memories.generate_memories=false", "mcp_servers={}",
            'shell_environment_policy.inherit="none"', "analytics.enabled=false",
            "feedback.enabled=false", "check_for_update_on_startup=false",
            "skills.bundled.enabled=false",
            "suppress_unstable_features_warning=true", 'model_provider="blind_http"',
            'model_providers.blind_http={ name="OpenAI", wire_api="responses", '
            'requires_openai_auth=true, supports_websockets=false }',
        ]
        disabled = """apps hooks plugins remote_plugin memories shell_tool unified_exec
            shell_snapshot browser_use computer_use image_generation multi_agent multi_agent_v2
            multi_agent_v2_dynamic_tools code_mode view_image sleep_tool goals in_app_browser
            in_app_local_automation skill_mcp_dependency_install mcp_connection_sharing
            workspace_dependencies standalone_web_search daemon_auto_start model_catalog_lookup""".split()
        expected = ["/usr/bin/sandbox-exec", "-p", runner._PROFILE]
        expected.extend(("codex exec --ignore-user-config --strict-config --ephemeral --sandbox "
                         "read-only --skip-git-repo-check -m gpt-6.3-astra").split())
        for config in configs[:-3]:
            expected.extend(["-c", config])
        expected.extend(["--enable", "skip_host_skill_discovery"])
        for feature in disabled:
            expected.extend(["--disable", feature])
        for config in configs[-3:]:
            expected.extend(["-c", config])
        expected.extend(["--json", "--color", "never", "-"])
        env = {"HOME": os.environ["HOME"], "PATH": os.environ["PATH"],
               "LANG": "en_US.UTF-8", "RUST_LOG": "off"}
        launch = subprocess.Popen
        dirs = []

        def intercept(command, **kwargs):
            self.assertEqual(list(command), expected)
            self.assertEqual(kwargs["env"], env)
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            self.assertFalse(kwargs.get("shell"))
            dirs.append(kwargs["cwd"])
            self.assertEqual(Path(dirs[-1]).parent, Path("/tmp"))
            source = READ + f"""
assert data == {SECRET.encode()!r}
assert os.getpgrp() == os.getpid()
assert not os.listdir('.')
assert 'BLIND_TEST_ENV' not in os.environ
assert sys.argv == ['-c']
sys.stdout.buffer.write({GOOD!r})
"""
            return launch([*PYTHON, source], **kwargs)

        with patch.dict(os.environ, BLIND_TEST_ENV="secret"), \
                patch.object(subprocess, "Popen", side_effect=intercept):
            for _ in range(2):
                self.assertEqual(runner.run(SECRET), ANSWER.encode())
        self.assertEqual(len(set(dirs)), 2)
        self.assertFalse(any(os.path.exists(d) for d in dirs))

    def test_missing_sandbox_fails_without_retry(self):
        with patch.object(subprocess, "Popen", side_effect=FileNotFoundError) as launch:
            with self.assertRaises(runner.BlindRunnerError):
                runner.run(SECRET)
            launch.assert_called_once()

    @unittest.skipUnless(sys.platform == "darwin", "Requires macOS Seatbelt")
    def test_sandbox_paths(self):
        blocked = (
            "AGENTS.md", "AGENTS.override.md", ".codex/memories_v2/sample",
            ".codex/skills/sample", ".codex/sessions/sample", ".agents/skills/sample",
            "zq-trade/sample",
        )
        with tempfile.TemporaryDirectory(dir="/tmp") as cwd:
            for name in ("control.txt", *blocked):
                with self.subTest(name=name):
                    path = Path(cwd) / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b"synthetic")
                    result = subprocess.run(
                        ["/usr/bin/sandbox-exec", "-p", runner._PROFILE, "/bin/cat", name],
                        cwd=cwd, capture_output=True, timeout=5,
                    )
                    if name in blocked:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(result.stdout, b"")
                        self.assertIn(name.encode(), result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout, b"synthetic")

    def test_cli(self):
        result = cli(emit(GOOD.rstrip()) + "print('secret',file=sys.stderr)", args=("--timeout", "3"))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, ANSWER.encode(), b""))
        for source, data, args in [
            (emit() + "sys.exit('secret')", b"x", ()),
            (emit(GOOD + SECRET.encode()), b"x", ("--timeout=2",)),
            (emit(), b"\xff", ()), (emit(), b"", ()), (emit(), b"\0", ()),
            (emit(), b"x" * (2**20 + 1), ()), (emit(), b"x", ("--help",)),
            (emit(), b"x", ("--timeout", SECRET)), (emit(), b"x", (SECRET,)),
            (emit(), b"x", ("--timeout=nan",)),
            (READ + "os.kill(os.getppid(), signal.SIGINT);time.sleep(10)", b"x", ()),
        ]:
            result = cli(source, data, args)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((result.stdout, result.stderr), (b"", b"BLIND_RUNNER_ERROR\n"))

    def test_cli_stdin_timeout(self):
        command = cli_command(emit(), ["--timeout", "0.2"])
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as proc:
            try:
                proc.stdin.write(b"unfinished")
                proc.stdin.flush()
                self.assertNotEqual(proc.wait(timeout=3), 0)
                self.assertEqual(proc.stdout.read(), b"")
                self.assertEqual(proc.stderr.read(), b"BLIND_RUNNER_ERROR\n")
            finally:
                proc.kill()

    def test_inputs(self):
        with patch.object(subprocess, "Popen") as launch:
            for text in ("", " \n", "x\0", "\ud800", "中" * 350000, b"x", None):
                self.rejected("", text)
            for value in (True, 0, -1, 901, float("inf"), float("nan"), "1", None):
                self.rejected("", timeout=value)
            launch.assert_not_called()

    def test_answers(self):
        for answer in ("", "null", "[]", "1", '"x"', "{} {}", "prefix {}",
                       '{"v":[NaN]}', '{"v":Infinity}', '{"v":-Infinity}',
                       '{"v":[{"a":1,"\\u0061":2}]}', '{"v":"\\u0000"}', '{"v":"\\ud800"}'):
            self.rejected(emit(b"".join(json.dumps(row).encode() + b"\n" for row in events(answer))))
        exact = '{"x":"' + "中" * 21842 + '  "}'
        self.assertEqual(len(exact.encode()), 65536)
        def large_answer(text):
            return READ + f"sys.stdout.buffer.write({stream(events(text)).decode()!r}.encode())"

        self.assertEqual(fake(large_answer(exact)), exact.encode())
        self.rejected(large_answer(exact + " "))

    def test_event_sequence(self):
        rows = events()
        for output in (
            b"", GOOD + b"\n", GOOD + b"x", GOOD + GOOD, b"x\n" + GOOD,
            GOOD.replace(b"thread", b"\xff", 1), GOOD.replace(b'"thread"', b'""'),
            GOOD.replace(b'"message"', b'42'), GOOD.replace(b"final_answer", b"commentary"),
            GOOD.replace(b"agent_message", b"tool_call"),
            GOOD.replace(b'"item":{', b'"item":{"secret":2,'),
            GOOD.replace(b'"turn.started"', b'"turn.started","type":"turn.started"'),
            GOOD.replace(b'"turn.started"', b'"error"'),
            stream(rows[:-1]), stream(rows[:2] + rows[1:]), stream(rows[::-1]),
        ):
            self.rejected(emit(output))
        for row in events():
            self.rejected(emit(GOOD.replace(encode(row), encode(dict(row, extra=None)))))
        self.rejected(emit() + "sys.exit(7)")

    def test_usage(self):
        minimal = dict(input_tokens=0, output_tokens=1)
        for usage in (minimal, dict(USAGE, cache_write_input_tokens=5)):
            self.assertEqual(fake(emit(GOOD.replace(encode(USAGE), encode(usage)))), ANSWER.encode())
        for usage in (None, [], {}, {"input_tokens": 1}, {"output_tokens": 0},
                      dict(USAGE, other=0), dict(USAGE, cached_input_tokens=None),
                      dict(USAGE, output_tokens=False), dict(USAGE, input_tokens=-1),
                      dict(USAGE, reasoning_output_tokens=1.0), dict(USAGE, input_tokens="2")):
            self.rejected(emit(GOOD.replace(encode(USAGE), encode(usage))))

    def test_stream_limits_and_full_duplex(self):
        first, tail = GOOD.split(b"\n", 1)
        source = f"""
import sys
out = sys.stdout.buffer
out.write({first!r}.ljust(524288))
out.flush()
assert sys.stdin.buffer.read() == b'a' * 1048576
out.write(b'\\n' + {tail!r})
"""
        self.assertEqual(fake(source, "a" * 1048576), ANSWER.encode())
        self.rejected(source.replace("524288", "524289"), "a" * 1048576)
        self.rejected(READ + f"sys.stdout.buffer.write({first!r}.ljust(524288) + "
                      f"b'\\n' + {tail!r}.rstrip().ljust(524288))")

    def test_early_rejection_and_timeout(self):
        hang = "time.sleep(12)"
        for source in (emit(b'{"type":"error"}\n'), emit(GOOD + b"x"),
                       READ + "sys.stdout.buffer.write(b'x'*524289);sys.stdout.flush()\n"):
            start = time.monotonic()
            self.rejected(source + hang, timeout=6)
            self.assertLess(time.monotonic() - start, 3)
        for source in ("import time\n", emit(), emit() + "os.close(1)\n"):
            start = time.monotonic()
            self.rejected(source + hang, "x" * 1048576, timeout=0.35)
            self.assertLess(time.monotonic() - start, 3)

    def test_group_cleanup(self):
        with patch.object(os, "killpg", wraps=os.killpg) as kill:
            self.rejected(READ + """
if os.fork() == 0:
    time.sleep(10)
else:
    print('bad', flush=True)
    time.sleep(10)
""")
            kill.assert_called_once()
            pid, sig = kill.call_args.args
            self.assertEqual(sig, signal.SIGKILL)
            with self.assertRaises(ChildProcessError):
                os.waitpid(pid, os.WNOHANG)


if __name__ == "__main__":
    unittest.main()
