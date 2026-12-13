"""Add the sealed DN grade to the installed TY market result."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
TY = HERE.parent/'20261129_GT正式TY'/'正式行情入口.py'


class Worker:
    def __init__(self):
        self.ty = runpy.run_path(str(TY))['Worker']()
        self.deps = self.ty.deps
        self.apply_dn = runpy.run_path(str(HERE/'动能判级.py'))['apply']

    def rate(self, market, frozen_sf=None):
        result = self.ty.rate(market, frozen_sf)
        pred, ty = result['prediction'], result['ty_observation']
        coords = ('bar','direction','entry_sha')
        reason = None
        if (all(pred[k] == ty[k] for k in coords)
                and pred['grades']['dn'] in ('S','A','B') and ty['ty'] in ('S','A','B')
                and ty['span'] is not None and ty['launch'] is not None):
            at, side, sha = (pred[k] for k in coords)
            ctx, _, _, observed = self.ty.engine.observations(market, at, side)
            if self.deps.digest(ctx.dataset) != sha:
                raise ValueError('DN 与正式行情前缀不一致')
            dn, reason = self.apply_dn(market, pred, ty, observed.facts.get('selected_band'))
            if reason:
                pred = {**pred, 'grades':{**pred['grades'], 'dn':dn}}
        return {**result, 'prediction':pred, 'dn_reason':reason}
