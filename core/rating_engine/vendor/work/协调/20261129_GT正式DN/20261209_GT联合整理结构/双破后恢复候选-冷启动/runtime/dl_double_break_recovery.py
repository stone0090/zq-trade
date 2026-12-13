"""Retain the old DL route after two confirmed rotations reestablish its price area."""
from functools import lru_cache
from unittest.mock import patch

def validated_rotation(bars,end,direction,breaks):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    # Sites are established from frames ending before the attempted launch.
    direction_sign=1 if direction=='long' else -1
    toward,away=('high','low') if direction_sign==1 else ('low','high')
    center=breaks['old_core']
    before=breaks['lower_break']
    assert 0 <= before < end < len(bars)
    visible=bars[:end+1]
    pivots,_=confirmed_swings(DataFrame(visible),SCALES[-1])

    def attach(turn):
        bar, role, known=turn
        return {'k':bar+1,'role':role,'confirmed_k':known+1,'close':bars[bar]['Close']}

    cycles=[]
    last_toward=None
    for turn in (t for t in pivots if t[0]>before and t[2]<=end):
        bar,role,_=turn
        close=direction_sign*bars[bar]['Close']
        if role==toward:
            last_toward=turn if close>center else None
        elif role==away:
            if last_toward and close<center:
                cycles.append({'above_old_center':attach(last_toward),
                               'below_old_center':attach(turn)})
            last_toward=None

    final_body=all(direction_sign*visible[-1][key]>center for key in ('Open','Close'))
    adverse='Low' if direction_sign==1 else 'High'
    highs=[cycle['above_old_center']['k']-1 for cycle in cycles]
    new_outward_reset=False
    if highs:
        initial_bottom=min(direction_sign*b[adverse] for b in bars[before:highs[0]+1])
        new_outward_reset=min(direction_sign*b[adverse] for b in bars[highs[0]+1:end+1])<initial_bottom
    return {'old_center':direction_sign*center,'after_second_break_k':before+1,
            'cycles':cycles,'latest_body_above_center':final_body,'new_outward_reset':new_outward_reset,
            'reestablished':len(cycles)>=2 and final_body and not new_outward_reset}


def install(runtime):
    namespace=runtime['rate'].__globals__
    previous=namespace['load_candidate']

    @lru_cache(maxsize=1)
    def load():
        evaluate,digest=previous()
        import 双破位新段接入 as gate

        original=gate.evidence

        def retain_reestablished_balance(bars,end,direction):
            old=original(bars,end,direction)
            if old is not None and validated_rotation(bars,end,direction,old)['reestablished']:
                return None
            return old

        def calculate(job):
            with patch.object(gate,'evidence',retain_reestablished_balance):
                return evaluate(job)

        return calculate,digest

    namespace['load_candidate']=load
