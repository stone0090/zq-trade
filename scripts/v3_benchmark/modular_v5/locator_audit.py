"""Independent candidate coverage and ranking audit; no grade replay or training."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import sys
import joblib
import numpy as np
from .audit import read, save
from .contracts import digest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_event_locator import proposals


def run(study, source, out):
    trial=study/'V5/连续性核验'
    meta=read(study/'manifest.json');market=read(source/'读图行情.json')
    profile=read(study/'learned-events.json')
    models={p.stem:(joblib.load(p),hashlib.sha256(p.read_bytes()).hexdigest())
            for p in (trial/'前置修正组合回放').glob('*.joblib')}
    baseline=read(trial/'父结构独立退离与前置否决/单路全库行情推理.json')
    receipts={}
    for m in meta:
        n=m['n'];ds=market[str(n)];assert digest(ds)==m['sha']
        name=profile[str(n)]['profile'];bundle,sha=models[name]
        assert m['cluster'] not in bundle['train_clusters']
        coords,X=proposals(ds)
        probabilities=bundle['locator'].predict_proba(X)[:,list(bundle['locator'].classes_).index(True)]
        order=np.argsort(-probabilities,kind='stable')
        r=[dict(at=coords[i][0],side=coords[i][1],score=float(probabilities[i])) for i in order]
        b=baseline[str(n)]
        assert (r[0]['at'],r[0]['side'])==(b['bar'],b['direction'])
        receipts[str(n)]=dict(source_sha=m['sha'],model_sha=sha,profile=name,ranking=r)
    save(out/'locator_market_receipts.json',receipts)
    cells=read(study/'full-visits-cells.json');by=defaultdict(list)
    for c in cells:by[c['n']].append(c)
    stats=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];ds=market[str(n)];last=len(ds['bars'])-1;cs=by[n]
        expected=Counter((c['at'],c['side']) for c in cs);dl=next(c for c in cs if c['dim']=='dl')
        desired=(dl['at'],dl['side']);rank=receipts[str(n)]['ranking']
        positions={(r['at'],r['side']):i+1 for i,r in enumerate(rank)}
        best=rank[0];selected=(best['at'],best['side'])
        missing=[]
        for (at,side),count in expected.items():
            if (at,side) in positions:continue
            reason='outside_search_window' if at<max(96,last-100) else 'lead_filter'
            missing.append(dict(at=at,side=side,cells=count,reason=reason))
        r=dict(n=n,symbol=m['symbol'],split=m['split'],cluster=m['cluster'],last=last,
               selected=list(selected),reference_clocks=[dict(at=a,side=s,cells=c,rank=positions.get((a,s)))
                     for (a,s),c in expected.items()],dl_rank=positions.get(desired),
               dl_at_last=dl['at']==last,clock_conflict=len(expected)>1,missing=missing,
               top10=rank[:10])
        rows.append(r)
        for scope in ('all',m['split'],'last_observation' if dl['at']==last else 'historical_event'):
            z=stats[scope];z.update(cases=1,clock_conflicts=len(expected)>1,candidate_dl=desired in positions,
                candidate_case_all=len(expected)==1 and desired in positions,
                top1_dl=selected==desired,top1_case_all=len(expected)==1 and selected==desired,
                direction_correct=selected[1]==desired[1],top1_cells=expected[selected],
                ideal_cells=max((expected[(v['at'],v['side'])] for v in rank),default=0),
                single_clock_theoretical_cases=len(expected)==1)
            for k in (2,3,5,10):
                z[f'top{k}_dl']+=positions.get(desired,10**9)<=k
                z[f'top{k}_case_all']+=len(expected)==1 and positions.get(desired,10**9)<=k
    save(out/'locator_audit.json',dict(stats=stats,rows=rows,
         caveat='Retrospective retrieval inside the full frozen cutoff. Existing locator uses a few post-candidate bars; this is not prospective signal validation. A single-clock output cannot match five mixed-clock GT cases.'))
    print(dict(stats));print('missing',[(r['n'],r['missing']) for r in rows if r['missing']])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
