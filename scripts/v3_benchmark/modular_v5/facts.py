"""Market-only adapters for existing fact extractors, without fitted grade heads.

These expose legacy measurements for independent inspection; they do not claim
that a proposed parent, shoulder, TY or release has been verified as correct.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from .contracts import DIMS, ModuleResult, digest

BENCHMARK = Path(__file__).resolve().parents[1]
if str(BENCHMARK) not in sys.path:
    sys.path.insert(0, str(BENCHMARK))


def plain(value):
    if isinstance(value, dict): return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [plain(v) for v in value]
    if hasattr(value, 'tolist'): return value.tolist()
    return value


class FactModules:
    def __init__(self, legacy_lk_path):
        # Reuse the completed experiment verbatim; no historical file is edited.
        spec = spec_from_file_location('modular_v5_frozen_lk', legacy_lk_path)
        self.lk = module_from_spec(spec)
        spec.loader.exec_module(self.lk)
        self.lk_version = digest(Path(legacy_lk_path).read_text())

    def measure(self, dim, context):
        if dim not in DIMS: raise ValueError(dim)
        bars, side, parent = context.dataset['bars'], context.side, context.parent
        facts, spans = {}, {}
        algorithm = 'legacy_fact_adapter_v1/' + dim
        if dim in ('dl', 'pt', 'lk', 'sf') and parent is None:
            return ModuleResult(dim, context.key, algorithm, 'missing_evidence', {}, {}).validate(context)
        if dim == 'dl':
            start, end = parent
            rows = bars[start:end+1]
            facts = dict(closed_count=end-start+1, reaches_90=end-start+1 >= 90,
                         independent_structure_verified=False,
                         low=min(b['Low'] for b in rows), high=max(b['High'] for b in rows))
            spans['parent'] = parent
        elif dim == 'pt':
            from v5_bound_excursion_replay import prepare
            if side != 'long':
                return ModuleResult(dim, context.key, algorithm, 'missing_evidence',
                                    {'reason': 'legacy_PT_candidate_adapter_long_only'}, {}).validate(context)
            pair = prepare(context.dataset, f'{context.at}_{side}', parent=parent, wick=True)
            facts = dict(candidates=plain(pair[0]) if pair else [], unit=float(pair[1]) if pair else None,
                         selection_verified=False)
            spans['parent'] = parent
        elif dim == 'lk':
            observed = self.lk.measure(bars, side, parent, context.at)
            algorithm += '/' + self.lk_version
            if observed:
                facts = observed['facts']
                spans = dict(parent=observed['span'], head=[observed['head']]*2,
                             shoulder_peak=[observed['peak']]*2, shoulder_low=[observed['low']]*2)
            else:
                return ModuleResult(dim, context.key, algorithm, 'missing_evidence', {},
                                    {'parent': parent}).validate(context)
        elif dim == 'sf':
            from v5_prior_release import prior_runs
            launch, runs = prior_runs(bars, side)
            runs = [(a, b, f) for a, b, f in runs if parent[0] <= a <= b <= parent[1]]
            facts = dict(candidates=[dict(span=[a,b], vector=plain(f)) for a,b,f in runs],
                         adjustment_verified=False, search_lookback=200)
            spans = dict(parent=parent, launch=[launch, context.at])
        elif dim == 'ty':
            from v5_terminal_span import measure
            observed = measure(bars, side)
            facts = dict(vector=plain(observed['facts']), selection_verified=False)
            spans = dict(ty=observed['span'], launch=[observed['launch'], context.at])
        elif dim == 'dn':
            from v5_momentum_bodies import price_facts
            observed = price_facts(bars, side)
            facts = plain({k:v for k,v in observed.items() if k != 'start'})
            facts['normalization'] = 'legacy_local_body_reference_not_verified_TY'
            spans = dict(launch=[observed['start'], context.at])
        return ModuleResult(dim, context.key, algorithm, 'measured', plain(facts), plain(spans)).validate(context)
