"""Expose and independently score the frozen legacy grade heads, without gates.

Uses saved feature vectors and fitted models; no training or automatic market
replay. These shared-feature heads are controls for future isolated modules,
not a claim that all six modules have already been redesigned.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import numpy as np
import joblib
from .audit import read, save
from .contracts import DIMS, digest

BENCHMARK=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BENCHMARK))
from v5_terminal_span import measure
from v3_entry_events import ORDER, STAGES, gated


def run(study, source, out):
    manifest=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    trial=study/'V5/连续性核验'
    by={r['n']:r for r in manifest}
    contexts=sorted({(c['n'],c['at'],c['side']) for c in cells})
    features={n:read(study/f'V5/features/{n:03}.json') for n in by}
    records=[]
    for profile in sorted({r['profile'] for r in profiles.values()}):
        path=trial/f'前置修正组合回放/{profile}.joblib';bundle=joblib.load(path)
        keys=bundle['features']
        rows=[(n,at,side) for n,at,side in contexts if profiles[str(n)]['profile']==profile]
        vectors=[];ty=[]
        for n,at,side in rows:
            assert by[n]['cluster'] not in bundle['train_clusters']
            assert features[n]['input_sha']==by[n]['sha']==digest(market[str(n)])
            cached=features[n]['entries'][f'{at}_{side}'];x=cached['x']
            bars=market[str(n)]['bars'][:at+1]
            assert cached['sha']==digest({**market[str(n)],'bars':bars,'cutoff':bars[-1]['time']})
            vectors.append([x['shape_'+k] for k in keys]+[
                (STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS])
            ty.append(measure(bars,side))
        X=np.asarray(vectors,dtype=np.float32)
        prediction={d:head.predict(X).tolist() for d,head in bundle['grades'].items()}
        prediction['ty']=bundle['ty'].predict([v['facts'] for v in ty]).tolist()
        for i,(n,at,side) in enumerate(rows):
            records.append(dict(n=n,at=at,side=side,profile=profile,cluster=by[n]['cluster'],
                input_sha=features[n]['entries'][f'{at}_{side}']['sha'],
                grades={d:prediction[d][i] for d in DIMS},ty_span=ty[i]['span'],
                control='ungated_legacy_heads_shared_features',model=str(path)))
    # Reference labels enter only after all raw predictions exist.
    lookup={(r['n'],r['at'],r['side']):r for r in records}
    stats=defaultdict(Counter);cases=defaultdict(list)
    for c in cells:
        r=lookup[c['n'],c['at'],c['side']];assert r['input_sha']==c['input_sha']
        hit=r['grades'][c['dim']]==c['reference'];cases[c['n']].append(hit)
        for scope in ('all',by[c['n']]['split']):
            stats[scope+'/'+c['dim']].update(total=1,correct=hit)
            stats[scope].update(total=1,correct=hit)
    for n,hits in cases.items():
        for scope in ('all',by[n]['split']):stats[scope].update(cases=1,exact=all(hits))
    save(out/'raw_head_baseline.json',dict(stats=stats,records=records,
         warning='Diagnostic raw head scores. No automatic entry, dependency gates, later DL/PT/SF/DN corrections or opportunity grading.'))
    gate_stats=defaultdict(Counter);gate_rows=[]
    for c in cells:
        r=lookup[c['n'],c['at'],c['side']];d=c['dim']
        old=r['grades'][d];new=gated(r['grades'])[d];ref=c['reference']
        for scope in ('all',by[c['n']]['split'],d):
            gate_stats[scope].update(total=1,raw_correct=old==ref,gated_correct=new==ref,
                                   gain=new==ref!=old,loss=old==ref!=new)
        if old!=new:gate_rows.append(dict(n=c['n'],dim=d,at=c['at'],side=c['side'],
            raw=old,gated=new,reference=ref,split=by[c['n']]['split']))
    gate_cases=defaultdict(list)
    for c in cells:
        r=lookup[c['n'],c['at'],c['side']]
        gate_cases[c['n']].append(gated(r['grades'])[c['dim']]==c['reference'])
    for n,hits in gate_cases.items():
        for scope in ('all',by[n]['split']):gate_stats[scope].update(cases=1,gated_exact=all(hits))
    save(out/'legacy_gate_ablation.json',dict(stats=gate_stats,changes=gate_rows,
         control='identical frozen raw heads and feature vectors; only legacy dependency gates on/off',
         caveat='Given reference context diagnostic; no claim of automatic improvement or permission to bypass prerequisites.'))
    print(dict(stats))
    print('gate_ablation',dict(gate_stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
