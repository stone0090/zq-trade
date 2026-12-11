"""Source-disjoint selection from the frozen recurrence parent proposal pool."""
import argparse
from collections import Counter
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import digest
from .parent_recurrence import propose

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import teacher_v3_runtime as runtime
from v5_onset_rank import arrays,descriptors
from v5_legacy_parent_choice import hit,pick


def design(bars,side,pool):
    data=arrays(bars,side);result=[]
    for candidate in pool:
        a,b=candidate['span'];vector=descriptors(data,a,b)
        if vector is not None:result.append((candidate['span'],np.r_[vector,(b-a+1)/90.]))
    return result


def select(bars,at,side,structure,head):
    main=structure['main'];pool=propose(bars,at,side,main)
    eligible=design(bars[:at+1],side,pool)
    preferred=None;confidence=None;chosen=main;reason='no_model_or_candidates'
    if head is not None and eligible:
        i,confidence=pick(eligible,head);preferred=eligible[i][0]
        if confidence>=.8:
            rear=structure.get('rear')
            if rear and not preferred[0]<rear[0]<=rear[1]<=preferred[1]:reason='rear_not_contained'
            else:chosen=preferred;reason='confident_preference'
        else:reason='low_confidence_keep_base'
    return chosen,dict(pool=pool,preferred=preferred,confidence=confidence,reason=reason)


def run(study,source,out):
    dest=out/'父窗重复反应候选';spec=read(dest/'selection_spec.json')
    source_data=read(source/'读图行情.json');meta={m['n']:m for m in read(study/'manifest.json')}
    refs={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    profiles=read(study/'learned-events.json');cached=read(dest/'market_candidates.json')
    pairs=[];observed={}
    for row in cached:
        n=row['n'];r=refs[n];ds=source_data[str(n)];bars=ds['bars'][:r['at']+1]
        assert digest({**ds,'bars':bars,'cutoff':bars[-1]['time']})==row['input_sha']==r['sha']
        structure=runtime.select_structure(dict(dataset={**ds,'bars':bars,'cutoff':bars[-1]['time']},sha256=r['sha']),r['side'])
        assert structure['main']==row['main'] and propose(bars,r['at'],r['side'],structure['main'])==row['pool']
        pool=design(bars,r['side'],row['pool']);observed[n]=(structure,pool)
        for a,x in pool:
            if not hit(a,r):continue
            for b,y in pool:
                if hit(b,r):continue
                pairs.append((n,r['cluster'],x-y))
    heads={};fits={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        fit=[v for n,group,v in pairs if group in allowed]
        if not fit:heads[name]=None;fits[name]=dict(pairs=0);continue
        head=make_pipeline(StandardScaler(with_mean=False),LogisticRegression(C=.07,fit_intercept=False,max_iter=500))
        head.fit([*fit,*[-v for v in fit]],[1]*len(fit)+[0]*len(fit));heads[name]=head
        fits[name]=dict(pairs=len(fit),cases=len({n for n,g,v in pairs if g in allowed}),
                        clusters=len({g for n,g,v in pairs if g in allowed}))
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec)),dest/f'select-{name}.joblib')
    stats=Counter();rows=[]
    for row in cached:
        n=row['n'];r=refs[n];name=profiles[str(n)]['profile']
        assert r['cluster'] not in read(study/'profiles-visits'/f'{name}.json')['train_clusters']
        bars=source_data[str(n)]['bars'][:r['at']+1];structure,_=observed[n]
        chosen,trace=select(bars,r['at'],r['side'],structure,heads[name])
        assert (chosen,trace)==select(source_data[str(n)]['bars'],r['at'],r['side'],structure,heads[name])
        x=bool(structure['main'] and hit(structure['main'],r));y=bool(chosen and hit(chosen,r))
        p=bool(trace['preferred'] and hit(trace['preferred'],r))
        stats.update(cases=1,base=int(x),preferred=int(p),chosen=int(y),gain=int(y and not x),loss=int(x and not y),
            changed=int(chosen!=structure['main']),rear_rejected=int(trace['reason']=='rear_not_contained'))
        rows.append(dict(n=n,at=r['at'],side=r['side'],input_sha=r['sha'],base=structure['main'],chosen=chosen,
            rear=structure['rear'],reference=[r['start'],r['end']],base_hit=x,chosen_hit=y,trace=trace,profile=name))
    save(dest/'selection_score.json',dict(stats=stats,fits=fits,rows=rows,
        guard='A proposed parent must still contain the unchanged rear; otherwise retain base.',
        caveat='115 development coordinate preferences only; no GT or reference boundaries enter select().'))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
