"""SF-only trial for separating a late body cross from the prior in-window push."""
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent


def read(market, p, observation):
    """Recognize a late body cross and retain the previous action model's confirmation."""
    launch, parent = (observation[k] for k in ('launch', 'shared'))
    at, side = p['bar'], p['direction']
    if not parent or not parent[0] < launch < at or parent[1] != at-1:
        return None
    a = parent[0]
    sign = 1 if side=='long' else -1
    bars = market['bars']
    edge = max(sign*q['High' if sign==1 else 'Low'] for q in bars[a:launch])
    current = bars[at]
    crossed = sign*current['Open'] < edge < sign*current['Close']
    ownership = all(sign*q['Close']<=edge for q in bars[launch:at])
    if not crossed or not ownership:
        return None
    return dict(edge=sign*edge,span=parent,launch=launch,at=at,
                prior_closes=[q['Close'] for q in bars[launch:at]],
                body=[current['Open'],current['Close']])


class Worker:
    def __init__(self):
        self.current=runpy.run_path(str(HERE/'完整父窗运行入口.py'))['Worker']()
        self.base=self.current.previous
        self.deps=self.base.deps
        self.measure=runpy.run_path(str(HERE/'仅改SF观察截点.py'))['measure']

    def apply(self,market,p,cached=None,screen=False):
        out=dict(input_sha=self.deps.digest(market),prediction=p)
        g=p['grades']
        if g['dl']!='S' or g['sf']!='1st' or any(g[d] not in ('S','A','B') for d in ('pt','lk')):
            return out
        if cached is None:
            cached,menu=self.base.capture(market,p)
        else:
            menu=None
        event=read(market,p,cached)
        if event is None or cached['observed'] is None:
            return out
        recut=self.measure(self.base,dict(market=market,prediction=p,context=cached))
        best=recut['recut_best']
        proposal=bool(best and best[2]>.5 and best[1]<p['bar'])
        result=dict(out,event=event,recut=recut,proposal=proposal)
        if not proposal or screen:
            return result
        if menu is None:
            fresh,menu=self.base.capture(market,p)
            assert fresh==cached
        fixed={d:g[d] for d in ('pt','lk','sf')}
        invoke=self.deps.with_reference_letters
        control=invoke(self.base.model.bank,market,menu,p,fixed)
        if not control['effective'] or control['result']!=p:
            return dict(result,gate='control_differs')
        changed=invoke(self.base.model.bank,market,menu,p,{**fixed,'sf':'2nd'})
        if not changed['effective'] or changed['result']['grades']['sf']!='2nd':
            return dict(result,gate='blocked',gate_prediction=changed['result'])
        q=changed['result']
        assert self.base.model.point(q)==self.base.model.point(p)
        assert all(q['grades'][d]==g[d] for d in ('dl','pt','lk'))
        return dict(result,prediction=q,gate='applied')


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
                p=worker.base.lk.rate(req)['prediction']
                p=worker.base.rate(market,p)['prediction']
                p=worker.current.rate(market,p)['prediction']
                answer=worker.apply(market,p)
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
