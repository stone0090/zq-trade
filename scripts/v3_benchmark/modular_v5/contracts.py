"""Market-only module contracts and reference-only scoring, using closed bars."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json

DIMS = ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
MARKET_KEYS = {'schema_version', 'symbol', 'market', 'period', 'timezone',
               'bar_time_convention', 'cutoff', 'bars', 'price_adjustment'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Context:
    """No split, labels, notes, case IDs or expected event can enter a module."""
    dataset: dict
    at: int
    side: str
    parent: tuple | None = None
    launch: int | None = None

    @classmethod
    def freeze(cls, dataset, at, side, parent=None, launch=None):
        if set(dataset) - MARKET_KEYS:
            raise ValueError('Non-market fields in module input')
        if side not in ('long', 'short') or not 0 <= at < len(dataset['bars']):
            raise ValueError('Invalid direction or cutoff')
        prefix = deepcopy(dataset)
        prefix['bars'] = prefix['bars'][:at + 1]
        prefix['cutoff'] = prefix['bars'][-1]['time']
        if parent is not None and not (0 <= parent[0] <= parent[1] <= at):
            raise ValueError('Parent must be within the closed assessment prefix')
        if launch is not None:
            if not 0 <= launch <= at:
                raise ValueError('Launch must be inside the assessment prefix')
            if parent is not None and parent[1] >= launch:
                raise ValueError('Prelaunch parent cannot include launch or confirmation bars')
        return cls(prefix, at, side, tuple(parent) if parent is not None else None, launch)

    @property
    def key(self):
        return digest(dict(dataset=self.dataset, side=self.side, parent=self.parent, launch=self.launch))


@dataclass(frozen=True)
class ModuleResult:
    dimension: str
    context_key: str
    algorithm: str
    status: str  # measured / graded / missing_evidence / blocked
    facts: dict
    spans: dict
    grade: str | None = None

    def validate(self, context):
        if self.dimension not in DIMS or self.context_key != context.key:
            raise ValueError('Result belongs to another module context')
        if self.status not in ('measured', 'graded', 'missing_evidence', 'blocked'):
            raise ValueError('Unknown module state')
        if (self.status == 'graded') != (self.grade is not None):
            raise ValueError('Only graded results have grades')
        for span in self.spans.values():
            if span is not None and not (0 <= span[0] <= span[1] <= context.at):
                raise ValueError('Evidence outside closed prefix')
        digest(self.facts)  # Also rejects NaN/Infinity in durable evidence.
        return self


def assemble(results, context, adjustment=None):
    """Explicit dependency states. SF stage alone does not prove its adjustment."""
    by = {}
    for result in results:
        result.validate(context)
        if result.dimension in by:
            raise ValueError('Duplicate dimension')
        by[result.dimension] = result
    output, trace, states = {}, {}, {}
    def apply(dim, allowed, reason, unresolved=False):
        result = by.get(dim)
        if not allowed:
            output[dim] = '待定' if unresolved else '不适用'; trace[dim] = reason
            states[dim] = 'unresolved' if unresolved else 'blocked'
        elif result is None or result.status != 'graded':
            output[dim] = '待定'; trace[dim] = 'missing_module_evidence'
            states[dim] = 'unresolved'
        else:
            output[dim] = result.grade; trace[dim] = result.algorithm
            states[dim] = 'unresolved' if result.grade == '待定' else 'graded'
    apply('dl', True, '')
    # Missing evidence is not a proven veto; retain that distinction downstream.
    veto = output['dl'] not in ('S', '待定')
    for dim in ('pt', 'lk'):
        apply(dim, not veto and output['dl'] == 'S', 'dl_veto' if veto else 'dl_unresolved',
              unresolved=not veto)
    ready = output['dl'] == 'S' and all(output[d] in ('S', 'A', 'B') for d in ('pt', 'lk'))
    parent_failed = veto or any(output[d] not in ('S', 'A', 'B', '待定') for d in ('pt', 'lk'))
    apply('sf', ready, 'parent_qualification_failed' if parent_failed else 'parent_qualification_unresolved',
          unresolved=not parent_failed)
    release = output['sf'] in ('1st', '2nd')
    if output['sf'] == '2nd':
        release = adjustment is True
    why = 'release_adjustment_missing' if adjustment is None else 'release_adjustment_failed'
    unresolved = states['sf'] == 'unresolved' or (output['sf'] == '2nd' and adjustment is None)
    apply('ty', release, why if output['sf'] == '2nd' else 'sf_unresolved_or_failed', unresolved)
    apply('dn', release and output['ty'] in ('S', 'A', 'B'), 'ty_unresolved_or_failed',
          unresolved=states['ty'] == 'unresolved')
    return dict(grades=output, trace=trace, states=states)


def score_case(receipt, cells):
    if not cells:
        raise ValueError('An exact case requires at least one scored cell')
    hits = {c['dim']: (receipt['bar'], receipt['direction'], receipt['grades'].get(c['dim'])) ==
            (c['at'], c['side'], c['reference']) for c in cells}
    if len(hits) != len(cells):
        raise ValueError('Multiple references for one dimension require explicit handling')
    return dict(exact=all(hits.values()), correct=sum(hits.values()), total=len(cells), hits=hits)
