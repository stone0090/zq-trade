"""Grade-free current PT pool, with selection separated from pool coverage.

Reuse the accepted parent/pool producer once. Reference bands, grades and
expected parents are not inputs. A candidate's coordinates remain hypotheses,
not independently certified tests of a pressure band.
"""
import numpy as np
from .contracts import ModuleResult
from .pt_market_input import PTMarketInput


class PTMarketPool:
    def __init__(self):
        self.producer=PTMarketInput()

    def produce(self,context,selector):
        observation=self.producer.produce(context,selector)
        if observation.status!='measured':
            return ModuleResult('pt',context.key,'pt_market_pool_v1',
                observation.status,observation.facts,observation.spans).validate(context)
        parent=observation.spans['parent_hypothesis']
        options,unit=self.producer.pairs[(context.key,tuple(parent),'numeric')]
        scores=np.asarray(selector.predict([option['x'] for option in options]))
        if scores.shape!=(len(options),) or not np.isfinite(scores).all():
            raise ValueError('A finite selection cost per candidate is required')
        winner=int(np.argsort(scores)[0])
        if float(options[winner]['center'])!=observation.facts['selected_center']:
            raise ValueError('Public pool and accepted selection disagree')
        candidates=[dict(index=i,center=float(v['center']),coords=list(map(int,v['coords'])),
            selection_cost=float(scores[i])) for i,v in enumerate(options)]
        facts=dict(candidates=candidates,winner_index=winner,
            selected_center=observation.facts['selected_center'],
            selected_band=observation.facts['selected_band'],
            selected_coords=observation.facts['selected_coords'],unit=float(unit),
            launch_hypothesis=observation.facts['launch_hypothesis'],
            scope='Current numeric pool and original selector only; no PT grade or independent-test certification.')
        return ModuleResult('pt',context.key,'pt_market_pool_v1','measured',
            facts,observation.spans).validate(context)
