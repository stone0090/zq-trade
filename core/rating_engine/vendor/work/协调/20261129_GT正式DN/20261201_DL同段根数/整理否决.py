"""Decline a short selected balance only when its old price layer is contradicted."""
from 层间证据 import layer_evidence


def decision(bars, side, end, window, *, rooted, visits):
    if rooted or window is None or window[1]-window[0]+1>=90:
        return None
    facts=layer_evidence(bars,end,window)
    if not facts:
        return None
    boundary=facts['boundary']
    if any(touch<=boundary<left for _,touch,left in visits):
        return None
    if any(touch<=boundary for _,touch,_ in visits) and any(touch>boundary for _,touch,_ in visits):
        return None

    at=len(bars)-1
    sign=1 if side=='long' else -1
    edge_name='High' if side=='long' else 'Low'
    edge90=max(sign*b[edge_name] for b in bars[boundary:end+1])
    last_close=sign*bars[at]['Close']
    last_open=sign*bars[at]['Open']
    progressed=last_close>sign*bars[end]['Close']
    gap_past_edge=last_open>max(sign*b[edge_name] for b in bars[max(boundary,at-32):at])
    separated=next((d for d in facts['boundary_to_selected'] if d['full_gap']>0),None)
    if separated:
        return '90根边界的原成交区没有回到本次选中的整理段'

    def reconnects(at):
        return any(touch<at for _,touch,_ in visits) and any(touch>at for _,touch,_ in visits)

    if progressed:
        # A real gap affecting the selected segment is direct evidence of
        # price transfer, unlike outliers in an expanded envelope.
        split=next((d for d in facts['departure'] if d['gap'] and d['opening_gap']>=1 and
                    (abs(d['bar']-window[0])<=1 or d['no_return']>0) and not reconnects(d['bar'])),None)
        if split:
            return '实际选窗从换价后的成交段起算，旧价区没有有效回补'

    if last_close>edge90:
        # A body clears and holds the previous local price layer before the
        # evaluated action. It is still the same forward excursion at entry
        # if this move starts with the selected segment or gaps through its edge.
        continued=next((d for d in facts['departure'] if d['side']==sign and
                        d['no_return']>0 and not reconnects(d['bar']) and
                        (abs(d['bar']-window[0])<=1 or gap_past_edge)),None)
        if continued:
            return '旧价层离开后没有收回，本次启动仍延续同向推进'
    return None


def apply(market, prediction, observations, evidence):
    if prediction['grades']['dl']!='S':
        return None
    return decision(market['bars'][:prediction['bar']+1],prediction['direction'],
                    evidence['end'],observations['selected_structure'],
                    rooted=evidence['rooted'],visits=evidence['visits'])
