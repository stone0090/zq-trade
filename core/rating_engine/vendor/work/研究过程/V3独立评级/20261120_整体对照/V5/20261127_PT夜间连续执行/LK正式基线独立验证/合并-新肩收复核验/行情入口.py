"""Verify that the new LK shelf has recovered the old price layer."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BASE=ROOT/'合并-末段双窗推进/行情入口.py'
ARMS={'A':ROOT/'新肩横住未收复旧层/规则.py'}


class Worker:
    def __init__(self):
        self.prior=runpy.run_path(str(BASE))['Worker']()
        self.deps=self.prior.deps
        self.model=self.prior.model
        self.rules={k:runpy.run_path(str(path))['nominate'] for k,path in ARMS.items()}

    def rate(self, market, prior=None):
        current=self.prior.rate(market) if prior is None else prior
        assert current['input_sha']==self.deps.digest(market)
        p=current['prediction']
        grades=p['grades']
        grade=grades['lk']
        if grades['dl']!='S' or grade not in self.rules or current['route']!='previous':
            return current
        engine,bank=self.model.engine,self.model.bank
        at,side,entry=self.model.point(p)
        observations=[]
        stages=[]
        original=engine.natural
        assess=engine.contours.assess

        def record(data,menu):
            answer=original(data,menu)
            stages.append(dict(trace=answer['LK_whole_contour']))
            return answer

        def capture(context,obs):
            assert self.deps.digest(context.dataset)==entry
            observations.append(obs)
            return assess(context,obs)

        menu=engine.menu(market)
        with patch.object(engine,'natural',record),patch.object(engine.contours,'assess',capture):
            observed=self.deps.at(bank,market,menu,(at,side),grades['dl'])
        assert self.model.point(observed)==(at,side,entry) and len(stages)==len(observations)>0
        caption=dict(stages=stages,observed=observations[-1])
        if not caption['observed']:
            context,spans,_,_=engine.observations(market,at,side)
            assert self.deps.digest(context.dataset)==entry
            caption['balance_windows']=spans
        proof=self.rules[grade](market,p,caption)
        target=proof.get('proposal')
        if not target:
            return current
        gate=self.deps.with_reference_letters
        fixed={d:grades[d] for d in ('pt','lk')}
        retained=gate(bank,market,menu,p,fixed)
        if not retained['effective'] or retained['result']!=p:
            return {**current,'route':'unreproduced_shelf_recovery'}
        amended=gate(bank,market,menu,p,{**fixed,'lk':target})
        q=amended['result']
        assert self.model.point(q)==(at,side,entry)
        if amended['effective'] and all(q['grades'][d]==grades[d] for d in ('dl','pt')):
            return {**current,'prediction':q,'route':'new_shelf_incomplete_recovery',
                    'proposal':target,'evidence':proof}
        return {**current,'route':'ineffective_shelf_recovery'}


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
            print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
