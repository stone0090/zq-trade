"""Add measured LK floor failure and unfinished advance to the prior strategy."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PRIOR=ROOT/'整合-轮廓证据/行情入口.py'
PREDICATES={'A':ROOT/'末段推进尚未横住/规则.py','B':ROOT/'回升后失守收盘底/规则.py'}


class Worker:
    def __init__(self):
        self.prior=runpy.run_path(str(PRIOR))['Worker']()
        self.deps=self.prior.deps
        self.engine=self.prior.previous.engine
        self.bank=self.prior.previous.bank
        self.point=self.prior.previous.point
        self.recognize={k:runpy.run_path(str(path))['nominate'] for k,path in PREDICATES.items()}

    def rate(self, market, fixed=None):
        reply=self.prior.rate(market,fixed)
        p=reply['prediction']
        grades=p['grades']
        incumbent=grades['lk']
        if grades['dl']!='S' or incumbent not in self.recognize:
            return reply
        if reply['route']!='previous':
            return reply

        stages=[]
        observations=[]
        at,side,entry=self.point(p)
        natural,assess=self.engine.natural,self.engine.contours.assess

        def get_stage(data,menu):
            answer=natural(data,menu)
            stages.append(dict(trace=answer['LK_whole_contour']))
            return answer

        def get_observation(context,observation):
            assert self.deps.digest(context.dataset)==entry
            observations.append(observation)
            return assess(context,observation)

        ordering=self.engine.menu(market)
        with patch.object(self.engine,'natural',get_stage),patch.object(self.engine.contours,'assess',get_observation):
            trace=self.deps.at(self.bank,market,ordering,(at,side),grades['dl'])
        assert self.point(trace)==(at,side,entry)
        assert len(stages)==len(observations)>0
        fact=self.recognize[incumbent](market,p,dict(stages=stages,observed=observations[-1]))
        target=fact.get('proposal')
        if target is None:
            return reply
        locked={'pt':grades['pt'],'lk':incumbent}
        gate=self.deps.with_reference_letters
        left=gate(self.bank,market,ordering,p,locked)
        right=gate(self.bank,market,ordering,p,{**locked,'lk':target})
        before,after=left['result'],right['result']
        assert self.point(before)==self.point(after)==(at,side,entry)
        if not(left['effective'] and right['effective']
               and all(after['grades'][d]==grades[d] for d in ('dl','pt'))):
            return {**reply,'proposal':target,'route':'rejected_changed_upstream'}
        if before==p:
            return {**reply,'prediction':after,'proposal':target,
                    'route':'terminal_floor' if target=='C' else 'advancing_not_held'}
        if (incumbent=='A' and target=='B' and before['grades']==grades
                and after['grades']=={**grades,'lk':target} and before['group']==after['group']):
            return {**reply,'prediction':{**p,'grades':after['grades']},'proposal':target,
                    'route':'advancing_not_held_same_group_effect'}
        return {**reply,'proposal':target,'route':'rejected_unreproduced_control'}


def main():
    fixed=sys.argv[1:]==['--frozen-upstream']
    if sys.argv[1:] and not fixed:
        raise ValueError('Unknown mode')
    sys.argv[1:]=[]
    model=Worker()
    with model.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            request=json.loads(line)
            if fixed:
                assert set(request)=={'market','baseline'}
                answer=model.rate(request['market'],request['baseline'])
            else:
                answer=model.rate(request)
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
