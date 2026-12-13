"""Retain a short PT grade while a separate earlier-established band needs rebinding."""


def disjoint_band_witness(bars, mark, at, side, market, proof, settled):
    from core.gt_platform_evidence import band_candidates, group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_release import confirmation_clock

    short_start, _, low, high = mark
    sign = 1 if side == 'long' else -1
    bound_edge = max(sign * low, sign * high)
    current = sign * bars[at]['Close']
    previous = sign * bars[at - 1]['Close']
    if current <= bound_edge:
        return None

    for parent in proof['parents']:
        first, end = parent['span']
        for level, source in band_candidates(bars, first, end, side, market):
            if source['source'] != 'boundary_search':
                continue
            if min(sign * price for price in level) <= bound_edge:
                continue
            edge = max(sign * price for price in level)
            if not previous <= edge < current:
                continue
            phase = confirmation_clock(bars, level, [at, at], side)['bars'][-1]
            if phase['phase'] != 'first_outside_close':
                continue
            reset, visits = active_phase(contact_roles(bars, level, first, at - 1, side))
            if reset is not None and not settled(reset):
                continue
            spans = [visit['span'] for visit in visits
                     if visit['next_bar'] is not None and visit['next_bar'] < at]
            if not spans or spans[0][-1] >= short_start:
                continue
            required = 2 if reset else 3
            for used in range(required, len(spans) + 1):
                groups, turns = group_retests(bars, spans[:used], at - 1, side, band=level)
                if groups is None:
                    break
                if len(groups) >= required:
                    # Later ambiguous extra contacts do not revoke the required
                    # rounds already confirmed in this same active phase.
                    return {'band': list(level), 'center': source['center'], 'reset': reset, 'parent': [first, at - 1],
                            'rounds': groups, 'turns': turns, 'departure': at,
                            'parent_at_awarded_launch': parent['span']}
    return None


def install(short_platform):
    bindings = short_platform['qualify'].__globals__
    original = bindings['short_window_proof']

    def guarded(bars, mark, launch, at, side, market, spans, settled):
        proof = original(bars, mark, launch, at, side, market, spans, settled)
        if proof is None:
            return None
        witness = disjoint_band_witness(bars, mark, at, side, market, proof, settled)
        if proof.get('interrupted'):
            proof['disjoint'] = dict(witness, status='passed', span=witness['parent']) if witness else None
            return proof
        return None if witness else proof

    bindings['short_window_proof'] = guarded
