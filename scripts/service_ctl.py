"""Read-only diagnostics and explicit, graceful local service restart."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]


def validate_value(name, value):
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value) or '\\012' in value:
        raise ValueError(f'{name} contains invalid control characters')
    return value


def build_environment(root=ROOT, environ=None):
    source = os.environ if environ is None else environ
    # Validate inherited ZQ values even when replaced; never silently hide dirty paths.
    for name, value in source.items():
        if name.startswith('ZQ_'):
            validate_value(name, value)
    root = Path(validate_value('root', str(root))).resolve()
    port = int(source.get('ZQ_PORT', '8000'))
    if not 1 <= port <= 65535:
        raise ValueError('ZQ_PORT must be between 1 and 65535')
    public = source.get('ZQ_PUBLIC_URL', 'http://100.104.37.20:8000')
    url = urlsplit(public)
    if (url.scheme not in ('http', 'https') or not url.hostname or url.username
            or url.password or url.query or url.fragment):
        raise ValueError('Invalid ZQ_PUBLIC_URL')
    # Allow only basic OS configuration, no inherited Python or app overrides.
    env = {name: source[name] for name in ('PATH', 'HOME', 'LANG', 'LC_ALL', 'TMPDIR') if name in source}
    env.update(ZQ_HOST='127.0.0.1', ZQ_PORT=str(port), ZQ_PUBLIC_URL=public,
               ZQ_SCHEDULER_ENABLED='1', ZQ_IMPORT_LABELED_CASES='0',
               ZQ_PLAN_RESEARCH_ENABLED='0', ZQ_HOLDING_RESEARCH_ENABLED='0',
               ZQ_DATA_DIR=str(root / 'data'), ZQ_DB_PATH=str(root / 'data/zqtrade.db'),
               ZQ_CHARTS_DIR=str(root / 'charts/web'), ZQ_LOG_DIR=str(root / 'logs'))
    return env


def check_health(host, port, timeout=2):
    try:
        # Local service checks must not pass through an HTTP proxy.
        with build_opener(ProxyHandler({})).open(f'http://{host}:{port}/api/health', timeout=timeout) as response:
            status = response.status
            payload = json.loads(response.read())
        if status != 200 or not isinstance(payload, dict) or payload.get('status') != 'ok':
            return False, f'Unhealthy response: HTTP {status}, {payload!r}'
        return True, 'HTTP 200, status=ok'
    except (HTTPError, URLError, OSError, ValueError) as exc:
        return False, f'Health check failed: {exc}'


def listener_pids(port):
    result = subprocess.run(['lsof', '-nP', f'-iTCP:{port}', '-sTCP:LISTEN', '-t'],
                            capture_output=True, text=True, timeout=5)
    if result.returncode not in (0, 1) or (result.returncode == 1 and result.stderr.strip()):
        raise RuntimeError(f'lsof failed: {result.stderr.strip()}')
    return sorted({int(line) for line in result.stdout.split()})


def status(host, port):
    pids = listener_pids(port)
    print(f'Listening on {host}:{port}: PIDs {pids or "none"}')
    for pid in pids:
        result = subprocess.run(['lsof', '-p', str(pid)], capture_output=True, text=True, timeout=5)
        if result.returncode:
            raise RuntimeError(f'Cannot inspect PID {pid}: {result.stderr.strip()}')
        logs = [line for line in result.stdout.splitlines() if '.log' in line or '/logs/' in line]
        print(f'PID {pid} open logs:')
        print('\n'.join(logs) if logs else '  none found')
    ok, message = check_health(host, port)
    print(message)
    return 0 if ok else 1


def process_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def lock_released(path):
    # FileLock leaves the file behind. Test the OS lock, never unlink it.
    try:
        with path.open('rb') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            fcntl.flock(stream, fcntl.LOCK_UN)
        return True
    except FileNotFoundError:
        return True


def restart(env, root=ROOT):
    port = int(env['ZQ_PORT'])
    pids = listener_pids(port)
    # Refuse to terminate an unrelated listener or an ambiguous set of listeners.
    if len(pids) > 1:
        raise RuntimeError(f'Multiple listeners on port {port}: {pids}')
    for pid in pids:
        command = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                                 capture_output=True, text=True, timeout=5)
        if command.returncode or 'scripts/serve.py' not in command.stdout:
            raise RuntimeError(f'PID {pid} is not an identifiable scripts/serve.py process')
        cwd = subprocess.run(['lsof', '-a', '-p', str(pid), '-d', 'cwd', '-Fn'],
                             capture_output=True, text=True, timeout=5)
        if cwd.returncode or f'n{Path(root).resolve()}' not in cwd.stdout.splitlines():
            raise RuntimeError(f'PID {pid} does not belong to this repository')
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 15
    lock = Path(env['ZQ_DB_PATH'] + '.runtime.lock')
    while True:
        if all(not process_alive(pid) for pid in pids) and lock_released(lock):
            break
        if time.monotonic() >= deadline:
            raise RuntimeError('Graceful shutdown timed out; process or runtime lock still active')
        time.sleep(0.2)
    if listener_pids(port):
        raise RuntimeError('Port is still occupied; restart aborted')
    python = Path(root) / 'venv/bin/python'
    child = subprocess.Popen([str(python) if python.exists() else sys.executable, '-B', 'scripts/serve.py'],
                             cwd=root, env=env, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f'Service exited with code {child.returncode}')
        ok, message = check_health(env['ZQ_HOST'], port, timeout=min(2, max(0.01, deadline - time.monotonic())))
        if ok and child.pid in listener_pids(port):
            print(f'Service ready: PID {child.pid}, {message}')
            return 0
        time.sleep(0.2)
    raise RuntimeError(f'Service PID {child.pid} did not become healthy within 15 seconds')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('status', 'health', 'restart'))
    args = parser.parse_args(argv)
    try:
        env = build_environment()
        host, port = env['ZQ_HOST'], int(env['ZQ_PORT'])
        if args.command == 'restart':
            return restart(env)
        if args.command == 'status':
            return status(host, port)
        ok, message = check_health(host, port)
        print(message)
        return 0 if ok else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
