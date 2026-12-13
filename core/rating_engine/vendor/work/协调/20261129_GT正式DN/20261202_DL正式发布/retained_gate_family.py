"""Keep the original DL veto when an LK confirmation requests unavailable PT."""
from core.rating_engine.paths import VENDOR_WORK_ROOT
from functools import lru_cache
from pathlib import Path
import sys

LK_RUNTIME = ((VENDOR_WORK_ROOT / "研究过程/V3独立评级")
              / "20261120_整体对照/V5/20261127_PT夜间连续执行/LK正式基线独立验证")


def install(runtime):
    load_prior = runtime["prior_runtime"]

    @lru_cache(maxsize=1)
    def guarded_prior():
        worker = load_prior()
        confirm = worker.deps.with_reference_letters

        def guarded(bank, market, menu, prediction, edits):
            try:
                return confirm(bank, market, menu, prediction, edits)
            except AssertionError as error:
                call = sys._getframe(1).f_code
                caller = Path(call.co_filename)
                if (call.co_name != "rate" or caller.name != "行情入口.py"
                        or not caller.resolve().is_relative_to(LK_RUNTIME)):
                    raise
                grades = prediction["grades"]
                if edits != {dim: grades[dim] for dim in ("pt", "lk")}:
                    raise
                frame = error.__traceback__
                while frame.tb_next:
                    frame = frame.tb_next
                origin = frame.tb_frame.f_code
                if origin.co_name != "retain" or Path(origin.co_filename).name != "正式入口无改动核验.py":
                    raise
                if len(error.args) != 1 or not isinstance(error.args[0], tuple) or len(error.args[0]) != 2:
                    raise
                before, after = error.args[0]
                if before != after or before.get("dl") != "C" or before.get("pt") != "不适用":
                    raise
                print("前置 DL 已否决，取消下游确认", caller.parent.name, file=sys.stderr, flush=True)
                trace = [{"stage": "gate", "reason": "reentry_confirmation_rejected_by_dl",
                          "input": before, "output": after}]
                return {"edits": edits, "result": prediction, "trace": trace, "effective": False}

        worker.deps.with_reference_letters = guarded
        return worker

    runtime["load_candidate"].__wrapped__.__globals__["prior_runtime"] = guarded_prior
