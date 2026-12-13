"""Recognize repeated physical departures before the locked launch."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BASE=ROOT/'合并-回层锁定/行情入口.py'
FACT=ROOT/'开盘真实回访后再离开/行情证据.py'


class Worker:
    def __init__(self):
        self.prior=runpy.run_path(str(BASE))['Worker']()
        self.deps=self.prior.deps
        self.measure=runpy.run_path(str(FACT))['excursions']

    def rate(self, data, earlier=None):
        current=self.prior.rate(data) if earlier is None else earlier
        p=current['prediction']
        assert current['input_sha']==self.deps.digest(data)
        if p['grades']['dl']!='S' or p['grades']['lk']!='B' or current['route']!='previous':
            return current
        model=self.prior.prior
        engine,bank=model.engine,model.bank
        at,side,entry=model.point(p)
        ctx,spans,counts,_=engine.observations(data,at,side)
        assert self.deps.digest(ctx.dataset)==entry
        broad=spans['balance_envelope_96']
        if not broad or broad[1]-broad[0]+1<90 or broad[1]>=at:
            return current
        menu=engine.menu(data)
        recorder=engine.contours.assess
        observations=[]

        def capture(context, value):
            assert self.deps.digest(context.dataset)==entry
            observations.append(value)
            return recorder(context,value)

        with patch.object(engine.contours,'assess',capture):
            trace=self.deps.at(bank,data,menu,(at,side),p['grades']['dl'])
        assert model.point(trace)==(at,side,entry) and observations
        support=self.measure(data,p,observations[-1],dict(market_lk_input=dict(spans=spans,counts=counts)))
        target=support.get('proposal')
        if target is None:
            return current
        locked={d:p['grades'][d] for d in ('pt','lk')}
        gate=self.deps.with_reference_letters
        prior=gate(bank,data,menu,p,locked)
        if not prior['effective'] or prior['result']!=p:
            return {**current,'route':'unreproduced_reentry_control'}
        revised=gate(bank,data,menu,p,{**locked,'lk':target})
        q=revised['result']
        assert model.point(q)==(at,side,entry)
        if revised['effective'] and all(p['grades'][d]==q['grades'][d] for d in ('dl','pt')):
            return {**current,'prediction':q,'route':'measured_repeated_adverse_departures',
                    'proposal':target,'evidence':support}
        return {**current,'route':'ineffective_reentry_review'}


def main():
    fixed=sys.argv[1:]==['--frozen-lk']
    assert fixed or not sys.argv[1:]
    sys.argv[1:]=[]
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            req=json.loads(line)
            if fixed:
                assert set(req)=={'market','previous'}
                result=worker.rate(req['market'],req['previous'])
            else:
                result=worker.rate(req)
            print(json.dumps(result,allow_nan=False,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
