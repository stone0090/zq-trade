"""Separate parent-ranker capacity diagnostics from held-source evaluation."""
import argparse
from pathlib import Path
from collections import Counter
import joblib
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_anchor import arrays,descriptors,anchored_descriptors
from .parent_pairwise import hit


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'父窗同末端价框';refs=read(trial/'开发父窗监督.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta={m['n']:m for m in read(study/'manifest.json')}
    data={}
    for r in refs:
        n=r['n'];assert meta[n]['split']=='development'
        ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert digest(ctx.dataset)==r['sha']
        cache=read(trial/f'父窗排序回放/predictions/{n:03}.json')['entries'][f"{r['at']}_{r['side']}"]
        assert cache['sha']==r['sha'];pool=cache['pool'];price=arrays(ctx.dataset['bars'],ctx.side)
        data[n]=pool,{a:np.asarray([(anchored_descriptors if a else descriptors)(price,*p) for p in pool]) for a in (False,True)}
    report=[]
    for anchored in (False,True):
        for name in sorted({r['profile'] for r in profiles.values()}):
            fitted=joblib.load(dest/f'{name}-{int(anchored)}.joblib');head=fitted['model'];allowed=set(fitted['train_clusters'])
            buckets={'training_charts':Counter(),'assigned_held_source':Counter()}
            for r in refs:
                n=r['n'];train=r['cluster'] in allowed;held=profiles[str(n)]['profile']==name
                if not train and not held:continue
                assert not(train and held)
                pool,xx=data[n];values=xx[anchored];utility=values@(head[1].coef_[0]/head[0].scale_)
                order=np.argsort(-utility,kind='stable');hits=[hit(p,r) for p in pool]
                bucket=buckets['training_charts' if train else 'assigned_held_source']
                bucket.update(charts=1,pool_hit=any(hits),selected_hit=bool(hits[int(order[0])]),top3_hit=any(hits[int(i)] for i in order[:3]))
            report.append(dict(arm='shared' if anchored else 'dynamic',profile=name,**buckets))
    save(dest/'rank_fit_audit.json',dict(rows=report,caveat='Training counts are profile-specific diagnostics and must not be summed as independent evaluation cases. Assigned held-source rows together cover115 development coordinate cases, not validation50.'))
    print(report)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
