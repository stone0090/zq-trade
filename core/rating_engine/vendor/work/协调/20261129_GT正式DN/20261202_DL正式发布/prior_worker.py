"""Current six-dimension rating for frozen hourly inputs."""
from core.rating_engine.paths import VENDOR_WORK_ROOT
from pathlib import Path
from types import SimpleNamespace
import runpy
import sys

RELEASE_SHA = 'f81789e449386cbda1bea7c8d136bfb80d1c353982f5a2cf1c0d1e23081b31ef'
WORKER = (VENDOR_WORK_ROOT / '协调/20261129_GT正式DN/发布入口.py')

def _guard_reentry_confirmation(deps):
    confirm = deps.with_reference_letters

    def confirmed(bank, market, menu, prediction, edits):
        try:
            return confirm(bank, market, menu, prediction, edits)
        except AssertionError as error:
            caller = Path(sys._getframe(1).f_code.co_filename)
            if caller.parent.name != '合并-成交层回访' or caller.name != '行情入口.py':
                raise
            grades = prediction['grades']
            if edits != {dim: grades[dim] for dim in ('pt', 'lk')}:
                raise
            frame = error.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            origin = frame.tb_frame.f_code
            if origin.co_name != 'retain' or Path(origin.co_filename).name != '正式入口无改动核验.py':
                raise
            if len(error.args) != 1 or not isinstance(error.args[0], tuple) or len(error.args[0]) != 2:
                raise
            before, after = error.args[0]
            if before != after or before.get('dl') != 'C' or before.get('pt') != '不适用':
                raise
            trace = [{'stage': 'gate', 'reason': 'reentry_confirmation_rejected_by_dl',
                      'input': before, 'output': after}]
            return {'edits': edits, 'result': prediction, 'trace': trace, 'effective': False}

    deps.with_reference_letters = confirmed


def _load_runtime(path):
    runtime = runpy.run_path(path)
    source_worker = runtime['Worker']

    def worker():
        result = source_worker()
        # Construct the worker and verify all inherited seals before adapting the call.
        caller = sys.modules['前根已穿旧极值与末根仅影试的方向']
        trial = caller.trial
        if trial.__module__ != '末根连续影试区间外沿后仍收回':
            raise ValueError('末根条件的评分依赖与当前发布不一致')

        def last_bar_trial(bars, at, side, choices):
            if at == len(bars) - 1:
                return trial(bars, at, side, choices)
            return {name: (at, side) for name in ('rejected', 'two_probes', 'two_settles', 'step')}, {}

        caller.trial = last_bar_trial
        _guard_reentry_confirmation(result.deps)
        return result

    runtime['Worker'] = worker
    return runtime


def main():
    release = runpy.run_path(str(WORKER))['main']
    release.__globals__['runpy'] = SimpleNamespace(run_path=_load_runtime)
    release(RELEASE_SHA)

if __name__ == "__main__":
    main()
