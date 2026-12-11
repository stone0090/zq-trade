"""First directional body departure after TY, without grade or reference inputs."""
from .contracts import Context


def locate(context: Context, ty_span):
    start,end=ty_span
    if not 0<=start<=end<=context.at:raise ValueError('TY must be inside assessment prefix')
    sign=1 if context.side=='long' else -1
    bars=context.dataset['bars'];rows=bars[start:end+1]
    edge=max(sign*b[k] for b in rows for k in ('Open','Close'))
    inspected=[]
    for at in range(end+1,min(end+3,context.at+1)):
        b=bars[at];body=sign*(b['Close']-b['Open']);departure=sign*b['Close']-edge
        inspected.append(dict(at=at,body=body,departure=departure))
        if body>0 and departure>0:
            return dict(context_key=context.key,algorithm='first_body_departure_after_TY_v1',
                        status='located',launch=at,ty=list(ty_span),
                        gap=list(range(end+1,at)),confirmation_length=context.at-at+1,
                        within_three=context.at-at+1<=3,inspected=inspected)
    return dict(context_key=context.key,algorithm='first_body_departure_after_TY_v1',
                status='missing_evidence',launch=None,ty=list(ty_span),inspected=inspected)
