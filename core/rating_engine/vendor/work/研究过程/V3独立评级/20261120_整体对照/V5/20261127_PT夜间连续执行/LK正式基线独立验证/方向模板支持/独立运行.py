"""Isolated raw-market LK candidate. Uses deployed PT and frozen official model artifacts."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT.parent/'PT正式接入候选/行情入口.py'


class LKMarketWorker:
    def __init__(self):
        source = runpy.run_path(str(BASE))
        self.pt = source['Worker']()
        self.point = source['point']
        self.deps = self.pt.deps
        self.bank = self.pt.bank
        self.engine = self.bank.engine
        templates = self.engine.contours.rows
        pairs = {}
        for template in templates:
            pairs.setdefault(template['side'],set()).add(template['reference_lk'])
        self.calibrated_sides = {s for s,labels in pairs.items() if labels=={'A','B'}}
        self.nominate = runpy.run_path(str(HERE/'提名.py'))['nominate']

    def rate(self, data, previous=None):
        if previous is None:
            previous = self.pt.rate(data)['prediction']
        source_sha = self.deps.digest(data)
        entry = self.point(previous)
        if self.deps.digest(self.deps.Context.freeze(data,*entry[:2]).dataset)!=entry[2]:
            raise ValueError('LK received a different assessment prefix')
        result = dict(prediction=previous, input_sha=source_sha, proposal=None, route='previous')
        grades = previous['grades']
        if grades['dl']!='S' or grades['lk']!='A' or previous['direction'] in self.calibrated_sides:
            return result

        trace = []
        original = self.engine.natural

        def record(market, menu):
            r=original(market,menu)
            trace.append(r['LK_whole_contour'])
            return r

        menu = self.engine.menu(data)
        with patch.object(self.engine,'natural',record):
            published = self.deps.at(self.bank,data,menu,entry[:2],grades['dl'])
        if self.point(published)!=entry or published['grades']['lk']!=grades['lk']:
            return {**result,'route':'no_comparable_LK_trace'}
        target = self.nominate(previous,trace[-1] if trace else None,self.calibrated_sides)
        if target is None:
            return result
        result['proposal']=target
        regrade = self.deps.with_reference_letters
        locked = {'pt':grades['pt'],'lk':grades['lk']}
        before = regrade(self.bank,data,menu,previous,locked)
        after = regrade(self.bank,data,menu,previous,{**locked,'lk':target})
        control, candidate = before['result'], after['result']
        if self.point(control)!=entry or self.point(candidate)!=entry:
            return {**result,'route':'changed_entry'}
        if not (before['effective'] and after['effective']
                and all(candidate['grades'][d]==grades[d] for d in ('dl','pt'))):
            return {**result,'route':'changed_upstream_or_ineffective'}
        if control==previous:
            return {**result,'prediction':candidate,'route':'measured'}
        if (control['grades']==grades and candidate['grades']=={**grades,'lk':target}
                and control['group']==candidate['group']):
            # Only transfer the measured LK change when the same-engine
            # comparison detects no change in downstream grades or horizon.
            return {**result,'prediction':{**previous,'grades':candidate['grades']},
                    'route':'measured_LK_only'}
        return {**result,'route':'unreproduced_control'}


def main():
    fast = sys.argv[1:]==['--frozen-upstream']
    if sys.argv[1:] and not fast:
        raise ValueError('Unknown argument')
    # Legacy experiment modules use sys.argv to distinguish their CLI worker.
    sys.argv[1:] = []
    worker=LKMarketWorker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            packet=json.loads(line)
            if fast:
                if set(packet)!={'market','baseline'}:
                    raise ValueError('Expected fixed upstream market benchmark envelope')
                answer=worker.rate(packet['market'],packet['baseline'])
            else:
                answer=worker.rate(packet)
            print(json.dumps(answer,allow_nan=False,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
