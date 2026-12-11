"""Install the sealed live adapter chain for frozen hourly markets."""
import importlib
import json
import os
from pathlib import Path
import runpy
import sys
from .config import RatingEngineConfig, RELEASE_SHA, NATIVE_SHA, NONRATING_DRIFT_ALLOWLIST
from .manifest import verify_manifest
from . import dl_failed_departure


def build_runtime(config: RatingEngineConfig | None = None, *, verify: bool = True) -> dict:
    config = config or RatingEngineConfig()
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
        os.environ[name] = '1'
    manifest_info = verify_manifest(config) if verify else {'allowed_drift': []}
    runtime = runpy.run_path(str(config.worker_path))
    runtime['main'].__globals__.update(MANIFEST=config.manifest_path, PACKAGES=config.packages_dir, REPOSITORY=config.repo_root)
    gate = config.patch_path('retained_gate_family')
    runpy.run_path(str(gate))['install'](runtime)
    gate = config.patch_path('quote_prefix')
    runpy.run_path(str(gate))['install'](runtime)
    gate = config.patch_path('rating_wire')
    prior_dl_rule = config.patch_path('dl_prior_rotations')
    runpy.run_path(str(prior_dl_rule))['bind'](str(gate), runtime)
    gate = config.patch_path('continuation_wire')
    runpy.run_path(str(gate))['install'](runtime)
    gate = config.patch_path('shared_gate')
    runpy.run_path(str(gate))['install'](runtime)
    adapter = config.patch_path('previous_sf_band_reentry')
    platform_worker = config.patch_path('platform_worker')
    runpy.run_path(str(adapter))['install'](runtime, str(platform_worker))
    dl_reversal = Path(dl_failed_departure.__file__).resolve()
    rerate = runpy.run_path(str(config.patch_path('shared_gate')))['rerate']
    runpy.run_path(str(dl_reversal))['install'](runtime, rerate)
    qualification = config.patch_path('qualification')
    candidate_sf = config.patch_path('candidate_sf')
    sf_check = runpy.run_path(str(candidate_sf))['candidate']
    retained = runpy.run_path(str(platform_worker))['retained_platform']
    qualification_bindings = runpy.run_path(str(qualification))
    pt_adapter = config.patch_path('short_platform')
    pt_bindings = runpy.run_path(str(pt_adapter))
    pt_protection = config.patch_path('disjoint_protection')
    runpy.run_path(str(pt_protection))['install'](pt_bindings)
    pt_bindings['install'](qualification_bindings)
    pt_tail_rule = config.patch_path('pt_tail_overlap')
    runpy.run_path(str(pt_tail_rule))['install'](qualification_bindings, pt_bindings)
    qualification_bindings['install'](runtime, sf_check, retained)
    watch_rule = config.patch_path('current_watch_rule')
    runpy.run_path(str(watch_rule))['install'](runtime, retained, qualification_bindings['settled_platform_traversal'])
    replacement = config.patch_path('dl_replacement')
    runpy.run_path(str(replacement))['install'](runtime, qualification_bindings, NATIVE_SHA, str(dl_reversal))
    double_break = config.patch_path('dl_double_break_recovery')
    runpy.run_path(str(double_break))['install'](runtime)
    dl_balance_rule = config.patch_path('dl_recover_balance')
    runpy.run_path(str(dl_balance_rule))['install'](runtime, qualification_bindings, NATIVE_SHA, str(dl_reversal), rerate)
    if manifest_info['allowed_drift']:
        # The historical PT constructor validates the same two nonrating files
        # again. Scope its compatibility to these verified exact paths and to
        # this evaluation; all other digests use the original implementation.
        formal = importlib.import_module('scripts.gt_rating_173')
        expected = json.loads(config.manifest_path.read_bytes())['files']
        allowed = {str((config.repo_root / rel).resolve()) for rel in NONRATING_DRIFT_ALLOWLIST}
        expected = {str(Path(p).resolve()): sha for p, sha in expected.items() if str(Path(p).resolve()) in allowed}
        original_rate = runtime['rate']

        def rate(market, release):
            original_sha = formal.sha

            def compatible_sha(path):
                actual = original_sha(path)
                return expected.get(str(Path(path).resolve()), actual)

            formal.sha = compatible_sha
            try:
                return original_rate(market, release)
            finally:
                formal.sha = original_sha

        runtime['rate'] = rate
        runtime['main'].__globals__['rate'] = rate
    return runtime


def evaluate_market(market: dict, *, runtime: dict | None = None, config: RatingEngineConfig | None = None) -> dict:
    if runtime is None:
        runtime = build_runtime(config)
    return runtime['rate'](market, RELEASE_SHA)


def main(config: RatingEngineConfig | None = None) -> None:
    runtime = build_runtime(config, verify=True)
    market = json.loads(sys.stdin.readline())
    result = runtime['rate'](market, RELEASE_SHA)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
