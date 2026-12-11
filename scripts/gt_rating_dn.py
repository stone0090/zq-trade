"""Current six-dimension rating for frozen hourly inputs."""
from hashlib import sha256
from pathlib import Path
import os
import runpy

RELEASE_SHA = 'f7a52d7893e82700353ba9b017ce54cf222494b646313e03994eb534b2d5e7ad'
WORKER = '/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/rating_worker.py'

MARKET_CANDIDATE = True

def main():
    for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
        os.environ[name] = '1'
    runtime = runpy.run_path(WORKER)
    runtime['main'].__globals__['MANIFEST'] = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT存疑逐例复核/release.json')
    frozen = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/候选冻结.json')
    if sha256(frozen.read_bytes()).hexdigest() != '477c38ad2b0789057b45786ee14eb09ea5dd975fdf06ca85930a369d10281a5c':
        raise ValueError('DL 整理边界封存摘要不一致')
    frozen = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/门禁依赖.json')
    if sha256(frozen.read_bytes()).hexdigest() != '55a21638499f889666d2a12ad76d4365d7490df71eb597e0aee9e2944a5be5fa':
        raise ValueError('DL 共用整理段封存摘要不一致')
    gate = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/retained_gate_family.py')
    if sha256(gate.read_bytes()).hexdigest() != '7d542caafd00a6f12c81cec7f555bf37001a7929921bcd5d1fe569eaee37dadf':
        raise ValueError('评级门禁适配摘要不一致')
    runpy.run_path(str(gate))['install'](runtime)
    gate = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261202_DL正式发布/quote_prefix.py')
    if sha256(gate.read_bytes()).hexdigest() != '05628a86db563990a6b07b515dc7d1f1b34700aa8a90ddb9cc4a3c8ffaabc9d1':
        raise ValueError('评级门禁适配摘要不一致')
    runpy.run_path(str(gate))['install'](runtime)
    gate = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/评级接线.py')
    if sha256(gate.read_bytes()).hexdigest() != '4712c8cc4bb7eee335c6c2046c1a7badb1723fc0a6206f6cf6cd950625acd4d0':
        raise ValueError('评级门禁适配摘要不一致')
    runpy.run_path(str(gate))['install'](runtime)
    gate = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段修复/延续接线.py')
    if sha256(gate.read_bytes()).hexdigest() != '43bc2104c4e6c4b4a2a13973a1af7974659160393810b3adbc40ec3449a06e44':
        raise ValueError('评级门禁适配摘要不一致')
    runpy.run_path(str(gate))['install'](runtime)
    gate = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py')
    if sha256(gate.read_bytes()).hexdigest() != '165ab71038aa5da401550d2a43cc960e67ee447e3cd64f4fdf06a4c3d07dc5c8':
        raise ValueError('评级门禁适配摘要不一致')
    runpy.run_path(str(gate))['install'](runtime)
    services = Path(__file__).resolve().parents[1] / "web/services"
    adapter = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/previous_sf_band_reentry.py')
    platform_worker = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261205_保留档位PT补线/改动/web/services/instrument_marks_worker.py')
    if sha256(adapter.read_bytes()).hexdigest() != 'bdcbe01c04aa4fc51e6a4e5c45b65def7ed5c52cf5bf3a65a2f1388a246a0de0':
        raise ValueError('SF 价带试探规则摘要不一致')
    if sha256(platform_worker.read_bytes()).hexdigest() != 'd68c6d4402bed0eeb565049b3b8198a05d3a5376654700c8745a03cc6befe864':
        raise ValueError('SF 平台判据依赖摘要不一致')
    runpy.run_path(str(adapter))['install'](runtime, str(platform_worker))
    dl_reversal = services / 'dl_failed_departure.py'
    if sha256(dl_reversal.read_bytes()).hexdigest() != '00343b94b887c1415941781324ede11683475f54ecbf2975f82fb448ef9dc7c6':
        raise ValueError('DL 独立区间复核摘要不一致')
    rerate = runpy.run_path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261204_DL同段总修/共用门禁.py')['rerate']
    runpy.run_path(str(dl_reversal))['install'](runtime, rerate)
    qualification = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261209_GT存疑逐例复核/runtime/gt_rating_qualification.py')
    candidate_sf = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式DN/20261208_GT评级一致-v5/runtime/sf_band_reentry.py')
    if (sha256(qualification.read_bytes()).hexdigest() != 'fe70ba6577ff1ebb5e13acf480dae8a8d7b35babd9a83ac8fda8da55148afff9'
            or sha256(candidate_sf.read_bytes()).hexdigest() != 'eb34b7e3f2a5ff8295a640060ee0520576bde35cef3d8d43393b8f4471e4e10f'):
        raise ValueError('GT 资格复核依赖摘要不一致')
    sf_check = runpy.run_path(str(candidate_sf))['candidate']
    retained = runpy.run_path(str(platform_worker))['retained_platform']
    runpy.run_path(str(qualification))['install'](runtime, sf_check, retained)
    runtime['main'](RELEASE_SHA)

if __name__ == '__main__':
    main()
