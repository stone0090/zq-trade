"""Replay the two independently tested LK decisions on the same automatic PT release."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
EARLIER=ROOT/'方向模板支持/独立运行.py'
CHECK=ROOT/'C否决复核/提名.py'


class Worker:
    def __init__(self):
        self.previous=runpy.run_path(str(EARLIER))['LKMarketWorker']()
        self.review=runpy.run_path(str(CHECK))['nominate']
        self.deps=self.previous.deps

    def rate(self, data, fixed_entry=None):
        base=self.previous.rate(data,fixed_entry)
        p=base['prediction']
        if p['grades']['dl']!='S' or p['grades']['lk']!='C':
            return base
        engine,bank=self.previous.engine,self.previous.bank
        assess,natural=engine.contours.assess,engine.natural
        at,side,entry=self.previous.point(p)
        observations=[]
        stages=[]

        def capture(context, observation):
            assert self.deps.digest(context.dataset)==entry
            observations.append(observation)
            return assess(context,observation)

        def trace(chart, menu):
            result=natural(chart,menu)
            stages.append(dict(trace=result['LK_whole_contour']))
            return result

        menu=engine.menu(data)
        with patch.object(engine,'natural',trace),patch.object(engine.contours,'assess',capture):
            native=self.deps.at(bank,data,menu,(at,side),p['grades']['dl'])
        assert self.previous.point(native)==(at,side,entry)
        assert len(stages)==len(observations)>0
        if native['grades']['lk']!=p['grades']['lk']:
            return base
        grade=self.review(p,dict(stages=stages,observed=observations[-1]))
        if not grade:
            return base
        locked={d:p['grades'][d] for d in ('pt','lk')}
        change=self.deps.with_reference_letters
        before=change(bank,data,menu,p,locked)
        if not before['effective'] or before['result']!=p:
            return {**base,'proposal':grade,'route':'unreproduced_C_control'}
        after=change(bank,data,menu,p,{**locked,'lk':grade})
        q=after['result']
        assert self.previous.point(q)==(at,side,entry)
        if after['effective'] and all(q['grades'][d]==p['grades'][d] for d in ('dl','pt')):
            return {**base,'prediction':q,'proposal':grade,'route':'review_C_with_independent_B'}
        return {**base,'proposal':grade,'route':'ineffective_C_review'}


def main():
    fixed=sys.argv[1:]==['--frozen-upstream']
    if sys.argv[1:] and not fixed:
        raise ValueError('Unknown LK mode')
    sys.argv[1:]=[]
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            value=json.loads(line)
            if fixed:
                assert set(value)=={'market','baseline'}
                result=worker.rate(value['market'],value['baseline'])
            else:
                result=worker.rate(value)
            print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
