"""Apply the previously sealed SF rule, then cover a formerly incomplete parent."""
import json
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WIDE=HERE/'从完整父窗补先行段.py'
BASE=HERE.parent/'20261128_SF先行释放/行情入口.py'


def ready(p,ctx):
    grade=p['grades']
    span,shared,launch=(ctx[k] for k in ('observed','shared','launch'))
    return (grade['dl']=='S' and grade['sf']=='2nd' and all(grade[k] in ('S','A','B') for k in ('pt','lk'))
            and span and shared and span[0]==shared[0] and span[-1]==launch-1 and span[0]<max(0,launch-200))


class Worker:
    def __init__(self):
        base=runpy.run_path(str(BASE))
        self.previous=base['Worker']()
        self.deps=self.previous.deps
        self.read=runpy.run_path(str(WIDE))['measure']
        self.protect=runpy.run_path(str(base['RULE']))['contains_renewed_trade']

    def rate(self,market,p,cached=None,screen=False):
        out=dict(prediction=p,input_sha=self.deps.digest(market))
        g=p['grades']
        if g['sf']!='2nd' or g['dl']!='S' or any(g[d] not in ('S','A','B') for d in ('pt','lk')):
            return out
        if cached is None:
            cached,menu=self.previous.capture(market,p)
        else:
            assert self.deps.digest(self.deps.Context.freeze(market,p['bar'],p['direction']).dataset)==p['entry_sha']
            menu=None
        if not ready(p,cached):
            return out
        args=dict(market=market,prediction=p,span=cached['observed'],shared=cached['shared'],launch=cached['launch'])
        measured=self.read(self.previous,self.protect,args)
        out.update(read=measured)
        if measured['proposal'] is None or screen:
            return out
        if menu is None:
            fresh,menu=self.previous.capture(market,p)
            assert fresh==cached
        prediction,gate=self.previous.gate(market,p,menu)
        return dict(out,prediction=prediction,gate=gate)


def main():
    argv=sys.argv[1:]
    assert argv in (['--screen'],['--gate'],[])
    sys.argv[1:]=[]
    engine=Worker()
    with engine.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            req=json.loads(line)
            if argv:
                value=engine.rate(req['market'],req['prediction'],req['cached'],screen=argv==['--screen'])
            else:
                current=engine.previous.lk.rate(req)['prediction']
                current=engine.previous.rate(req,current)['prediction']
                value=engine.rate(req,current)
            print(json.dumps(value,ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
