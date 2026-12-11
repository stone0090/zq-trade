"""Independent parent preference head; no coordinate or grade truth in rank()."""
import argparse
from pathlib import Path
from collections import Counter
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import Context,digest
from .parent_selection import arrays,descriptors,hit


def design(context,pool):
    data=arrays(context.dataset['bars'],context.side);rows=[]
    for span in pool:
        if len(span)!=2 or not 0<=span[0]<span[1]<=context.at:
            raise ValueError('Candidate outside frozen assessment prefix')
        v=descriptors(data,*span)
        if v is not None:rows.append((list(span),v))
    return rows


def rank(context,pool,head):
    rows=design(context,pool)
    if not rows:return dict(chosen=None,order=[],independence_verified=False)
    # With a linear pairwise model, maximizing utility is equivalent to
    # maximizing every candidate's pairwise score against the same rival set.
    values=np.asarray([v for _,v in rows]);scaler,clf=head
    unit=clf.coef_[0]/scaler.scale_;scores=values@unit
    order=np.argsort(-scores,kind='stable')
    return dict(chosen=rows[int(order[0])][0],
                order=[dict(span=rows[int(i)][0],utility=float(scores[i])) for i in order],
                independence_verified=False)


def run(study,source,out):
    dest=out/'父窗同图偏好';spec=read(dest/'spec.json');trial=study/'V5/连续性核验'
    refs=read(trial/'开发父窗监督.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    data={};pairs=[];eligible={}
    for r in refs:
        n=r['n'];ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert digest(ctx.dataset)==r['sha']
        cache=read(trial/f'父窗排序回放/predictions/{n:03}.json')['entries'][f"{r['at']}_{r['side']}"]
        assert cache['sha']==r['sha'];pool=cache['pool'];rows=design(ctx,pool)
        data[n]=ctx,pool,cache;eligible[n]=rows
        positive=[v for span,v in rows if hit(span,r)];negative=[v for span,v in rows if not hit(span,r)]
        for a in positive:
            for b in negative:pairs.append((n,r['cluster'],a-b))
    models={};fits={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        examples=[v for n,g,v in pairs if g in allowed]
        head=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500))
        head.fit([*examples,*[-v for v in examples]],[True]*len(examples)+[False]*len(examples))
        models[name]=head;fits[name]=dict(pairs=len(examples),cases=len({n for n,g,v in pairs if g in allowed}),clusters=len({g for n,g,v in pairs if g in allowed}))
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}.joblib')
    stats=Counter();records=[]
    for r in refs:
        n=r['n'];name=profiles[str(n)]['profile'];ctx,pool,cache=data[n]
        assert r['cluster'] not in read(study/'profiles-visits'/f'{name}.json')['train_clusters']
        ranked=rank(ctx,pool,models[name]);chosen=ranked['chosen'];old=cache['ranked'][0] if cache['ranked'] else None
        old_hit=bool(old and hit(old,r));new_hit=bool(chosen and hit(chosen,r))
        stats.update(cases=1,pool=any(hit(p,r) for p in pool),old_chosen=old_hit,new_chosen=new_hit,gain=new_hit and not old_hit,loss=old_hit and not new_hit,
                     old_exact=old==[r['start'],r['end']],new_exact=chosen==[r['start'],r['end']],top3=any(hit(v['span'],r) for v in ranked['order'][:3]))
        records.append(dict(n=n,input_sha=r['sha'],profile=name,old=old,new=chosen,reference=[r['start'],r['end']],old_hit=old_hit,new_hit=new_hit,ranking=ranked))
    save(dest/'coordinate_score.json',dict(stats=stats,fits=fits,rows=records,
        scope='115 already-exposed development coordinate cases under source-disjoint held-out profiles; no validation-parent reference set, no automatic grade claim'))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
