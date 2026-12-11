"""Run fast synthetic regression suites in isolated, offline subprocesses.

Selection and measured exclusions: docs/TEST_AND_SCRIPT_INVENTORY.md.
No production database, external evidence directory, or market download is needed.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUITES = (
    'test_analysis_entry_directions.py',
    'test_auto_dn_direction.py',
    'test_component_independence.py',
    'test_explicit_structure_diagnostic.py',
    'test_frozen_time_provenance.py',
    'test_missing_direction_contract.py',
    'test_momentum_direction.py',
    'test_momentum_observed_attempt.py',
    'test_platform_band_width.py',
    'test_platform_event_chronology.py',
    'test_platform_independent_retests.py',
    'test_platform_terminal_gap.py',
    'test_platform_test_episodes.py',
    'test_price_cycle_phase_regression.py',
    'test_price_cycle_structure.py',
    'test_pt_display_extent.py',
    'test_pt_refine_coordinates.py',
    'test_pt_refine_measurements.py',
    'test_release_prelaunch_scope.py',
    'test_selected_confirmation_diagnostic.py',
    'test_separate_price_units.py',
    'test_squeeze_launch_consistency.py',
    'test_structure_length_independence.py',
)

BOOTSTRAP = r'''
import runpy, socket, sys, types, unittest

def offline(*args, **kwargs):
    raise AssertionError('External network access is disabled in application tests')
socket.socket.connect = offline
socket.socket.connect_ex = offline
path = sys.argv[1]
sys.argv = [path]
namespace = runpy.run_path(path, run_name='__main__')
# A file without unittest.main must execute its cases, not merely import them.
module = types.ModuleType('extended_suite')
module.__dict__.update(namespace)
suite = unittest.defaultTestLoader.loadTestsFromModule(module)
if suite.countTestCases() == 0:
    raise AssertionError('Selected extended suite did not execute any test cases')
result = unittest.TextTestRunner(verbosity=1).run(suite)
if not result.wasSuccessful():
    raise SystemExit(1)
'''


def main():
    started = time.monotonic()
    # One disposable font cache per invocation avoids rebuilding it per suite.
    with tempfile.TemporaryDirectory(prefix='zq-extended-cache-') as cache:
        for suite in SUITES:
            remaining = 59 - (time.monotonic() - started)
            if remaining <= 0:
                print('Extended suite exceeded its 59 second budget.', file=sys.stderr)
                return 1
            with tempfile.TemporaryDirectory(prefix='zq-test-') as temporary:
                directory = Path(temporary)
                env = dict(os.environ)
                env.update(
                    ZQ_DATA_DIR=temporary,
                    ZQ_DB_PATH=str(directory / 'zqtrade.db'),
                    ZQ_CHARTS_DIR=str(directory / 'charts'),
                    ZQ_LABELS_CSV=str(directory / 'labeled_cases.csv'),
                    ZQ_LOG_DIR=str(directory / 'logs'),
                    ZQ_KLINE_DATA_DIR=str(directory / 'cache'),
                    ZQ_SCHEDULER_ENABLED='0', ZQ_IMPORT_LABELED_CASES='0',
                    ZQ_PLAN_RESEARCH_ENABLED='0', ZQ_HOLDING_RESEARCH_ENABLED='0',
                    MPLCONFIGDIR=cache, PYTHONDONTWRITEBYTECODE='1',
                )
                print(f'\nRunning {suite} (isolated, offline)', flush=True)
                process = subprocess.Popen(
                    [sys.executable, '-c', BOOTSTRAP, str(ROOT / 'tests' / suite)],
                    cwd=ROOT, env=env, start_new_session=True,
                )
                try:
                    code = process.wait(timeout=min(30, remaining))
                except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    print(f'{suite}: {type(error).__name__}', file=sys.stderr)
                    return 1
                if code:
                    return code
    print(f'\nAll {len(SUITES)} extended suites passed in {time.monotonic() - started:.2f}s.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
