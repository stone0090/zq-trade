"""Look for a late price-layer replacement before the fixed evaluation."""
from functools import lru_cache
from pathlib import Path
from core.rating_engine.manifest import matches_source_sha
from statistics import median
import runpy


def local_replacement(bars, at, side):
    """Require two sustained departures and an actual close through the newer area."""
    sign = -1 if side == 'long' else 1
    far = 'High' if sign > 0 else 'Low'
    near = 'Low' if sign > 0 else 'High'
    close = [sign*b['Close'] for b in bars[:at+1]]
    for first in range(max(64, at-88), at-15):
        prior = bars[first-64:first]
        unit = median(bar['High']-bar['Low'] for bar in prior[-24:])
        if unit <= 0:
            continue
        edge = max(sign*b[far] for b in prior)
        if sign*bars[first][near] - edge <= 0:
            continue
        if min(close[first:first+6]) < edge + unit:
            continue
        back = next((k for k in range(first+6, at-10) if max(close[k:k+2]) <= edge), None)
        if back is None or back-first > 16:
            continue
        outside = next((k for k in range(back+2, at-7) if min(close[k:k+7]) > edge + 0.4*unit), None)
        if outside is None:
            continue
        if close[at] >= min(sign*bar[near] for bar in bars[back:at]):
            continue
        return {'departure':first+1, 'return':back+1, 'second_acceptance':outside+1, 'newer_bar_count':at-first,
                'old_boundary':sign*edge, 'typical_range':unit}
    return None


def install(runtime, _qualification, _native_sha, _reversal_module):
    namespace = runtime['rate'].__globals__
    prior = namespace['load_candidate']
    gate = Path(__file__).resolve().parents[3]/'20261204_DL同段总修/共用门禁.py'
    if not matches_source_sha(gate, '165ab71038aa5da401550d2a43cc960e67ee447e3cd64f4fdf06a4c3d07dc5c8'):
        raise ValueError('DL 同段复评依赖的封存摘要不一致')
    rerate = runpy.run_path(str(gate))['rerate']

    @lru_cache(maxsize=1)
    def load():
        evaluate, digest = prior()

        def grade(job):
            current = evaluate(job)
            rating = current['new']
            pred = rating['prediction']
            if pred['grades']['dl'] != 'S':
                return current
            market = job['chart']
            at, side = pred['bar'], pred['direction']
            proof = local_replacement(market['bars'], at, side)
            if proof is None:
                return current
            cutoff = dict(start=proof['departure']-1, end=at-1, source='跨价区后两次持续成交，末根反向收过新段整个价区')
            corrected = rerate(market, rating, cutoff)
            return {**current, 'new': {**corrected, 'dl_boundary': {**cutoff, **proof}}}

        return grade, digest

    namespace['load_candidate'] = load
