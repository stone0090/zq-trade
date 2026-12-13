"""Run the verified DL market candidate from a single frozen hourly input."""
from core.rating_engine.paths import REPO_ROOT
from core.rating_engine.manifest import read_nested_release
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPOSITORY = REPO_ROOT
RESEARCH = ROOT / "20261202_DL完整窗口对照"



@lru_cache(maxsize=1)
def prior_runtime():
    old = runpy.run_path(str(HERE / "prior_worker.py"))
    manifest_path = ROOT / "发布封存.json"
    manifest = read_nested_release(manifest_path)
    return old["_load_runtime"](manifest["market_runtime"])["Worker"]()


@lru_cache(maxsize=1)
def load_candidate():
    sys.path[:0] = [
        str(RESEARCH), str(REPOSITORY),
        str(REPOSITORY / "scripts/v3_benchmark"), str(ROOT / "20261201_DL早期分类输入"),
    ]
    # Research used the then-active process to find its base. Pin that same
    # base before importing its callers so a new release cannot recurse.
    spec = importlib.util.spec_from_file_location(
        "训练取证", ROOT / "20261201_DL同段根数" / "训练取证.py")
    runtime = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runtime
    spec.loader.exec_module(runtime)
    runtime.runtime = prior_runtime
    from 全243条真实断层候选原行情验收 import raw
    from scripts.v3_benchmark.modular_v5.contracts import digest
    return raw, digest


def rate(market, release):
    if market["period"] != "1h" or len(market["bars"]) < 97:
        raise ValueError("至少需要 97 根冻结小时线")
    raw, digest = load_candidate()
    input_sha = digest(market)
    result = raw({"chart": market, "input": input_sha})["new"]
    return {**result, "input_sha": input_sha, "release": release}



def main(release):
    market = json.loads(sys.stdin.readline())
    print(json.dumps(rate(market, release), ensure_ascii=False, allow_nan=False), flush=True)
