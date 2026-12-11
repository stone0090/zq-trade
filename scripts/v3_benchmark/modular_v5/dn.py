"""Independent deterministic DN facts, normalized by an explicitly supplied TY."""
from statistics import median
from .contracts import ModuleResult


def measure(context, ty_span, launch, band=None):
    bars=context.dataset['bars'];at=context.at;sign=1 if context.side=='long' else -1
    a,b=ty_span
    if not 0<=a<=b<launch<=at:raise ValueError('Expected TY -> launch -> confirmation')
    if context.launch is not None and context.launch!=launch:raise ValueError('Conflicting launch')
    if band is not None and not band[0]<=band[1]:raise ValueError('Invalid price band')
    typical=max(median(r['High']-r['Low'] for r in bars[a:b+1]),1e-10)
    ty_body=max(median(abs(r['Close']-r['Open']) for r in bars[a:b+1]),.1*typical)
    bodies=[sign*(r['Close']-r['Open']) for r in bars[launch:at+1]]
    gaps=[sign*(bars[i]['Open']-bars[i-1]['Close']) for i in range(launch,at+1)]
    close=sign*bars[at]['Close'];op=sign*bars[launch]['Open']
    extreme=max(sign*bars[i]['High' if sign==1 else 'Low'] for i in range(launch,at+1))
    final_high=sign*bars[at]['High' if sign==1 else 'Low'];final_open=sign*bars[at]['Open']
    wick=final_high-max(final_open,close)
    prior=sign*bars[launch-1]['Close']
    if abs(sum(bodies)+sum(gaps)-(close-prior))>1e-7*max(1,abs(close-prior)):
        raise ValueError('Body/gap decomposition failed')
    facts=dict(bodies=bodies,gaps=gaps,body_sum=sum(bodies),net_from_first_open=close-op,
        ty_body=ty_body,ty_range=typical,body_strength=sum(bodies)/ty_body,
        end_retrace=extreme-close,terminal_wick=wick,
        terminal_wick_to_body=wick/max(abs(bodies[-1]),.1*ty_body),
        confirmation_length=at-launch+1,within_three=at-launch+1<=3)
    if band is not None:
        edge=sign*(band[1] if sign==1 else band[0])
        facts.update(closed_beyond_band=close>edge,margin=(close-edge)/typical,
                     opened_beyond_band=op>edge)
    return ModuleResult('dn',context.key,'explicit_TY_body_gap_facts_v1','measured',facts,
                        {'ty':[a,b],'launch':[launch,at]}).validate(context)
