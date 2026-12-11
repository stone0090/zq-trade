"""Parent preference on one shared terminal price frame per candidate pool."""
import numpy as np
from .contracts import Context,digest
from .parent_pairwise import descriptors,arrays
from v3_entry_benchmark import features
from v5_parent_trial import parent_candidates
from v5_onset_rank import raw_candidates


def propose(context,structure):
    """Reproduce the frozen broad pool from market data, including old anchors."""
    bars=context.dataset['bars'];main=structure['main']
    _,starts=features(bars,context.side,main)
    existing=parent_candidates(bars,context.side,main,starts)
    return [span for span,_ in raw_candidates(bars,context.side,existing)]


def anchored_descriptors(data,start,end):
    v=descriptors(data,start,end)
    if v is None:return None
    o,h,l,c=data
    unit=max(float(np.median((h-l)[max(0,end-60):end+1])),1e-8)
    middle=c[start:end+1];old_floor,old_roof=np.quantile(middle,[.08,.92])
    old_width=max(old_roof-old_floor,unit)
    # The same last-32 prelaunch close range anchors every candidate ending
    # here. It is a market proxy, not a verified PT price band.
    floor,roof=np.quantile(c[max(0,end-31):end+1],[.08,.92])
    width=max(roof-floor,unit)
    before=c[max(0,start-16):start];after=c[start:min(start+16,end+1)]
    v[2:9]=[np.mean((before<floor)|(before>roof)),np.mean((after<floor)|(after>roof)),
             (np.median(before)-floor)/width,(np.median(after)-floor)/width,
             (c[start]-floor)/width,(h[start]-roof)/width,(l[start]-floor)/width]
    v[16:22]*=old_width/width
    return v


def rank(context,pool,head,anchored):
    data=arrays(context.dataset['bars'],context.side);rows=[]
    for span in pool:
        if not 0<=span[0]<span[1]<=context.at:raise ValueError('Candidate outside cutoff')
        f=(anchored_descriptors if anchored else descriptors)(data,*span)
        if f is not None:rows.append((list(span),f))
    if not rows:return dict(chosen=None,order=[])
    scaler,clf=head;utility=np.asarray([f for _,f in rows])@(clf.coef_[0]/scaler.scale_)
    order=np.argsort(-utility,kind='stable')
    return dict(chosen=rows[int(order[0])][0],order=[dict(span=rows[int(i)][0],utility=float(utility[i])) for i in order])


def select(frozen,side,structure,head,anchored,min_count=10):
    """Keep the original rear. Candidates must contain that same rear intact."""
    ctx=Context.freeze(frozen['dataset'],len(frozen['dataset']['bars'])-1,side)
    assert digest(ctx.dataset)==frozen['sha256']
    pool=propose(ctx,structure);rear=structure.get('rear')
    eligible=[p for p in pool if p[1]-p[0]+1>=min_count and
              (not rear or p[0]<rear[0]<=rear[1]<=p[1])]
    result=rank(ctx,eligible,head,anchored);chosen=result['chosen'] or structure['main']
    return {**structure,'main':chosen},dict(base=structure['main'],rear=rear,pool=pool,
        eligible=len(eligible),chosen=chosen,preferred=result['chosen'],anchored=anchored)
