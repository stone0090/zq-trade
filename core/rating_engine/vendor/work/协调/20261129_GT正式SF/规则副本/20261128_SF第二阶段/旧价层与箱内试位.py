"""Check whether strong prior SF proposals are assigned to the active price layer."""
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE=Path(__file__).resolve().parent


def geometry(bars,side,span,band,ranked):
    """Distinguish a retained release from revisits that never regain an old layer."""
    if not band or not ranked:
        return None
    sign=1 if side=='long' else -1
    edge,outer=sorted(sign*q for q in band)
    high='High' if side=='long' else 'Low'
    a,b=span
    _,top_end,_=ranked[0]
    old=[i for i in range(a,top_end) if sign*bars[i]['Close']>outer]
    if not old:
        return None
    reset=old[-1]+1
    early=[r for r in ranked if r[1]<reset]
    late=[r for r in ranked if r[1]>=reset]
    if not early or not late or any(r[0]<reset for r in late):
        return None
    trials=[]
    for start,end,score in late:
        prices = bars[start:b+1]
        wick=sign*bars[end][high]
        if not edge<=wick<=outer or any(sign*v['Close']>=edge for v in prices):
            return None
        separated=False
        retest=None
        for i in range(end+1,b+1):
            reaches=sign*bars[i][high]>=edge
            if separated and reaches:
                retest=i
                break
            if not reaches:
                separated=True
        if retest is None:
            return None
        trials.append(dict(start=start,end=end,score=score,retest=retest))
    return dict(span=span,band=band,previous_accepted=old[-1],prior_actions=early,retested=trials)


class Worker:
    def __init__(self):
        self.current=runpy.run_path(str(HERE/'父窗首次实体穿越.py'))['Worker']()
        self.base=self.current.base
        self.deps=self.base.deps
        self.extend=runpy.run_path(str(HERE/'从完整父窗补先行段.py'))['additional']

    def apply(self,market,p,context=None,screen=False):
        answer=dict(input_sha=self.deps.digest(market),prediction=p)
        g=p['grades']
        if g['dl']!='S' or g['sf']!='2nd' or any(g[d] not in ('S','A','B') for d in ('pt','lk')):
            return answer
        if context is None:
            ctx,menu=self.base.capture(market,p)
            frozen,_,_,band=self.base.model.engine.observations(market,p['bar'],p['direction'])
            assert self.deps.digest(frozen.dataset)==p['entry_sha']
            band=band.facts.get('selected_band')
        else:
            ctx,band=context['scope'],context['band']
            menu=None
        span,parent,launch=(ctx[k] for k in ('observed','shared','launch'))
        if not band or not span or not parent or span[0]!=parent[0] or span[-1]!=launch-1:
            return answer
        view,ranked,stop=self.base.read(market,p)
        assert stop==launch
        window=view['window']
        if not window or not window[0]<=span[0]<=span[-1]<=window[1]:
            return answer
        left,right=span
        in_scope=[list(q) for q in ranked if left<=q[0]<=q[1]<=right and q[2]>.5]
        if left<max(0,launch-200):
            from v5_prior_release import find_peaks
            from v5_release_adjustment import adjustment
            more=self.extend(market['bars'],p['direction'],left,launch,find_peaks,adjustment)
            if more:
                model=self.base.model.engine.sf
                X=(np.asarray([v[2] for v in more])-model['mean'])/model['scale']
                probabilities=self.base.assembly.expit(X@model['beta'][:-1]+model['beta'][-1])
                in_scope.extend([i,j,float(q)] for (i,j,_),q in zip(more,probabilities,strict=True) if q>.5)
        in_scope.sort(key=lambda v:-v[2])
        event=geometry(market['bars'],p['direction'],span,band,in_scope)
        result=dict(answer,event=event,proposal=event is not None,measured_actions=len(in_scope))
        if event is None or screen:
            return result
        if menu is None:
            fresh,menu=self.base.capture(market,p)
            assert fresh==ctx
        prediction,gate=self.base.gate(market,p,menu)
        return dict(result,prediction=prediction,gate=gate)


def main():
    mode=sys.argv[1:]
    sys.argv[1:]=[]
    assert mode in ([],['--screen'],['--gate'])
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            req=json.loads(line)
            market=req['market']
            if mode:
                answer=worker.apply(market,req['prediction'],req['cached'],screen=mode==['--screen'])
            else:
                p=worker.base.lk.rate(market)['prediction']
                p=worker.base.rate(market,p)['prediction']
                p=worker.current.current.rate(market,p)['prediction']
                p=worker.current.apply(market,p)['prediction']
                answer=worker.apply(market,p)
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
