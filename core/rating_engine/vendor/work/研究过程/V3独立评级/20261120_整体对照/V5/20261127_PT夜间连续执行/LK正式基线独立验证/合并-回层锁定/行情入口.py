"""Add the independently verified return-to-layer fact to the current market LK candidate."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PRIOR=ROOT/'整合-落底与推进/行情入口.py'
RETURN=ROOT/'回到原价层并保持/行情证据.py'
SEGMENT=ROOT.parent.parent/'模块化研究/LK尾部实体集中段独立定位/实体中点分段.py'


class Worker:
    def __init__(self):
        self.prior=runpy.run_path(str(PRIOR))['Worker']()
        self.deps=self.prior.deps
        self.nominate=runpy.run_path(str(RETURN))['nominate']
        self.segment=runpy.run_path(str(SEGMENT))['segments']

    def rate(self, data, earlier=None):
        current=earlier if earlier is not None else self.prior.rate(data)
        p=current['prediction']
        at,side,entry=self.prior.point(p)
        if current['input_sha']!=self.deps.digest(data):
            raise ValueError('Prior LK evidence belongs to a different market')
        if (p['grades']['dl']!='S' or p['grades']['lk']!='B' or current['route']!='previous'):
            return current
        assert self.deps.digest(self.deps.Context.freeze(data,at,side).dataset)==entry
        engine,bank=self.prior.engine,self.prior.bank
        natural,assess=engine.natural,engine.contours.assess
        stages=[]
        observations=[]

        def see_data(market, menu):
            t=natural(market,menu)
            stages.append(dict(trace=t['LK_whole_contour']))
            return t

        def see_obs(context,evidence):
            assert self.deps.digest(context.dataset)==entry
            observations.append(evidence)
            return assess(context,evidence)

        menu=engine.menu(data)
        with patch.object(engine,'natural',see_data),patch.object(engine.contours,'assess',see_obs):
            replay=self.deps.at(bank,data,menu,(at,side),p['grades']['dl'])
        assert self.prior.point(replay)==(at,side,entry) and len(stages)==len(observations)>0
        facts=dict(stages=stages,observed=observations[-1])
        proposal=self.nominate(p,facts,data['bars'][:at+1],self.segment).get('proposal')
        if not proposal:
            return current
        fixed={d:p['grades'][d] for d in ('pt','lk')}
        gate=self.deps.with_reference_letters
        prior=gate(bank,data,menu,p,fixed)
        if not prior['effective'] or prior['result']!=p:
            return {**current,'route':'unreproduced_layer_control'}
        changed=gate(bank,data,menu,p,{**fixed,'lk':proposal})
        q=changed['result']
        assert self.prior.point(q)==(at,side,entry)
        if changed['effective'] and all(q['grades'][d]==p['grades'][d] for d in ('dl','pt')):
            return {**current,'prediction':q,'route':'held_old_layer','proposal':proposal}
        return {**current,'route':'ineffective_layer_review'}


def main():
    fixed=sys.argv[1:]==['--frozen-lk']
    if sys.argv[1:] and not fixed:
        raise ValueError('Unknown argument')
    sys.argv[1:]=[]
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            req=json.loads(line)
            if fixed:
                assert set(req)=={'market','previous'}
                answer=worker.rate(req['market'],req['previous'])
            else:
                answer=worker.rate(req)
            print(json.dumps(answer,allow_nan=False,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
