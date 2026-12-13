"""Run the locked SF condition through the released LK entry and genuine gates."""
from core.rating_engine.paths import VENDOR_WORK_ROOT
from core.rating_engine.manifest import read_nested_release
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
RULE=HERE/'同段先行释放.py'
LK_RELEASE=(VENDOR_WORK_ROOT / '协调/20261128_GT正式LK/发布封存.json')


class Worker:
    def __init__(self):
        manifest=read_nested_release(LK_RELEASE)
        self.lk=runpy.run_path(manifest['market_runtime'])['Worker']()
        self.deps=self.lk.deps
        self.model=self.lk.model
        self.assembly=sys.modules['同一入口的联合研究推理']
        self.assess=runpy.run_path(str(RULE))['assess']

    def capture(self,market,p):
        """Read both agreed structural windows from the registered LK runtime."""
        from scripts.v3_benchmark.modular_v5.lk_partial import legacy_cutoff
        at,side,entry=(p[k] for k in ('bar','direction','entry_sha'))
        engine,bank=self.model.engine,self.model.bank
        original,spans,_,_=engine.observations(market,at,side)
        assert self.deps.digest(original.dataset)==entry
        active=legacy_cutoff(self.deps.Context.freeze(market,at,side,spans['selected_structure']))
        real=engine.contours.assess
        picked=[]
        def record(ctx,obs):
            assert self.deps.digest(ctx.dataset)==entry
            picked.append(obs['span'] if obs else None)
            return real(ctx,obs)
        menu=engine.menu(market)
        with patch.object(engine.contours,'assess',record):
            again=self.deps.at(bank,market,menu,(at,side),p['grades']['dl'])
        assert self.model.point(again)==self.model.point(p) and picked
        return dict(observed=picked[-1],shared=spans['selected_structure'],launch=active.launch),menu

    def read(self,market,p):
        ctx=self.deps.Context.freeze(market,p['bar'],p['direction'])
        engine=self.model.engine
        read=self.assembly.sf_read(ctx,engine.parent_model,engine.sf,engine.contours.selector)
        options=self.assembly.sf_features(market,p['bar'],p['direction'])
        assert options['sha']==read['sha']==p['entry_sha']
        w=read['window']
        chosen=[(a,b,v) for a,b,v in options['runs'] if w and w[0]<=a<=b<=min(w[-1],options['launch']-1)]
        if not chosen:
            return read,[],options['launch']
        h=engine.sf
        x=(np.asarray([v for _,_,v in chosen])-h['mean'])/h['scale']
        y=self.assembly.expit(x@h['beta'][:-1]+h['beta'][-1])
        ranks=[(a,b,float(z)) for (a,b,_),z in zip(chosen,y,strict=True)]
        best=max(ranks,key=lambda v:v[2])
        assert list(best[:2])==list(read['move']) and abs(best[2]-read['highest'])<1e-9
        return read,ranks,options['launch']

    def gate(self,market,p,menu):
        fixed={d:p['grades'][d] for d in ('pt','lk','sf')}
        invoke=self.deps.with_reference_letters
        control=invoke(self.model.bank,market,menu,p,fixed)
        if not control['effective'] or control['result']!=p:
            return p,dict(status='control_differs',before=control['result'])
        new=invoke(self.model.bank,market,menu,p,{**fixed,'sf':'1st'})
        q=new['result']
        assert self.model.point(q)==self.model.point(p)
        assert all(p['grades'][d]==q['grades'][d] for d in ('dl','pt','lk'))
        if not new['effective']:
            return p,dict(status='gate_ineffective',after=q)
        return q,dict(status='applied')

    def rate(self,market,p,*,cached=None,protect=True,project=False):
        grades=p['grades']
        digest=self.deps.digest(market)
        assert self.deps.digest(self.deps.Context.freeze(market,p['bar'],p['direction']).dataset)==p['entry_sha']
        status=dict(input_sha=digest,prediction=p)
        if grades['dl']!='S' or grades['sf']!='2nd' or any(grades[d] not in ('S','A','B') for d in ('pt','lk')):
            return status
        read,ranks,launch=self.read(market,p)
        menu=None
        if cached is None:
            cached,menu=self.capture(market,p)
        assert cached['launch']==launch
        condition=self.assess(market['bars'],p['direction'],read,ranks,cached['observed'],launch,cached['shared'],protect)
        out=dict(status,decision=condition,market_scope=cached)
        if not condition or not condition['proposal']:
            return out
        if project:
            return out
        if menu is None:
            fresh,menu=self.capture(market,p)
            assert cached==fresh
        prediction,receipt=self.gate(market,p,menu)
        return dict(out,prediction=prediction,qualification=receipt)


def main():
    mode=sys.argv[1:]
    assert mode in (['--screen'],['--fixed'],[])
    sys.argv[1:]=[]
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            request=json.loads(line)
            if mode:
                answer=worker.rate(request['market'],request['prediction'],cached=request.get('cached'),
                                   project=mode==['--screen'])
            else:
                p=worker.lk.rate(request)['prediction']
                answer=worker.rate(request,p)
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
