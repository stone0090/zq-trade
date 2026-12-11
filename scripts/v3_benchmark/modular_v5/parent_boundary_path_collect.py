"""Prepare one factual feature block; no labels/models/full replay are read."""
import argparse,hashlib
from pathlib import Path
from copy import deepcopy
from collections import Counter
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_boundary_path import measure,FEATURES


def run(study,source,out):
    dest=out/'父窗边界走势事实准备';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    features=read(out/'父窗当前候选与排序核验/original_candidate_features.json');frames={r['n']:r for r in read(out/'父窗重复反应候选/market_candidates.json')};market=read(source/'读图行情.json');oldproof=read(out/'父窗每例等权RBF偏好/pre_fit_controls.json');assert oldproof['cached_market_candidate_features_exact']==115;records=[];checks=Counter()
    for row in features:
        n=row['n'];frame=frames[n];ctx=Context.freeze(market[str(n)],frame['at'],frame['side']);assert digest(ctx.dataset)==row['input_sha']==frame['input_sha'];transformed=[]
        for scale,offset,side in ((2.,17.,ctx.side),(-2.,1000.,'short' if ctx.side=='long' else 'long')):
            ds=deepcopy(ctx.dataset)
            for b in ds['bars']:
                hi,lo=b['High'],b['Low']
                for k in ('Open','Close'):b[k]=offset+scale*b[k]
                b['High']=max(offset+scale*hi,offset+scale*lo);b['Low']=min(offset+scale*hi,offset+scale*lo)
            transformed.append(Context.freeze(ds,ctx.at,side))
        candidates=[]
        for old in row['candidates']:
            assert len(old['features'])==22;span=old['span'];result=measure(ctx,span);assert result.status=='measured' and tuple(result.facts['named_path'])==FEATURES;path=result.facts['vector']
            for other in transformed:
                q=measure(other,span);np.testing.assert_allclose(q.facts['vector'],path,rtol=1e-8,atol=1e-8);checks['all_candidate_affine_mirror_paths_exact1e8']+=1
            candidates.append(dict(span=span,original22=old['features'],path48=path,evidence_spans=result.spans,preceding_actual_bars=result.facts['preceding_actual_bars'],candidate_actual_bars=result.facts['candidate_actual_bars'],scale={k:result.facts[k] for k in ('floor','roof','unit','width')}));checks['candidate_paths_measured']+=1
        records.append(dict(n=n,at=ctx.at,side=ctx.side,input_sha=row['input_sha'],context_key=ctx.key,candidates=candidates));checks['closed_market_contexts']+=1
        if len(records)%20==0:print('boundary path measured',len(records),'/115',flush=True)
    save(dest/'candidate_observations.json',dict(path_feature_names=list(FEATURES),old_feature_count=22,new_feature_count=70,records=records,scope='Same original machine candidate pool, no boundary or grade prediction. Old22 facts reused under phase69 exact source/market controls; new48 preceding/whole-window close values only.'))
    save(dest/'collection_checks.json',dict(checks=checks,original22_proof=str(out/'父窗每例等权RBF偏好/pre_fit_controls.json'),models_fitted=0,full_replays=0,scope='Physical affine/mirror and closed-span controls, not independent structure or grading validation.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('boundary path collection complete',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
