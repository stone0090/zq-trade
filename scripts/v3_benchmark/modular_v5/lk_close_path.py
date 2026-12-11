"""Directed, scale-free whole close path inside the existing LK observation.

The 64 samples describe the current machine window, including any mistakes in
that window. They neither choose a head nor certify shoulder boundaries.
"""
import numpy as np
from .contracts import ModuleResult
from .lk_partial import FEATURES as OLD
from .lk_head_center_shift import measure as verify_existing

SAMPLES = 64
PATH = tuple(f'close_path_{i:02}' for i in range(SAMPLES))
FEATURES = (*OLD, *PATH)
VERSION = 'lk_owned_close_path64_v1'


def measure(context, observation):
    verified = verify_existing(context, observation)
    if verified.status != 'measured':
        return ModuleResult('lk', context.key, VERSION, 'missing_evidence',
                            dict(reason=verified.facts['reason'], observation=None), {}).validate(context)
    start, end = observation['span']
    rows = context.dataset['bars'][start:end + 1]
    sign = 1 if context.side == 'long' else -1
    close = sign * np.asarray([r['Close'] for r in rows], dtype=float)
    center = float(np.median(close))
    width = verified.facts['width']
    values = np.interp(np.linspace(0., 1., SAMPLES),
                       np.linspace(0., 1., len(close)), (close - center) / width)
    facts = dict(zip(PATH, map(float, values)))
    augmented = {**observation, 'facts': {**observation['facts'], **facts}}
    return ModuleResult('lk', context.key, VERSION, 'measured',
                        dict(observation=augmented, path=facts, bars=len(rows),
                             center=center, width=width, samples=SAMPLES,
                             semantic_scope='Existing machine measurement window; no shoulder/head inference.'),
                        dict(measurement=[start, end])).validate(context)
