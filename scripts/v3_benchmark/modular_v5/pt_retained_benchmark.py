"""Single added witness, source-frozen v3 models, full objective accounting."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime_v3 import load,context_scope
from .retained_trial_runtime import predict
from .pt_retained_witness import evidence
import v5_joint_replay as joint


def run(study,source,out):
    dest=out/'PT同带影线留回证据';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-parent-pt-context-v3'
    base=read(Path(control['predictions']));meta=read(study/'manifest.json');market=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json')
    models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    checkpoint=dest/'partial_automatic_predictions.json';pred=read(checkpoint) if checkpoint.exists() else {}
    path=dest/'decision_trace.json';trace=read(path) if path.exists() else {};sentinel=bool(pred)
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];ds=market[key];bundle=models[profiles[key]['profile']]
        assert digest(ds)==m['sha'] and m['cluster'] not in bundle.pt['train_sources']
        proof=None;raw=None
        if b['direction']=='long' and b['grades']['pt']=='B':
            with context_scope(bundle):
                proof=evidence(ds,b['bar'],b['direction'],bundle.pt)
                if proof:
                    f=joint.case_features(ds,b['bar'],b['direction'],bundle.original[0]['features'])
                    raw=joint.score_entry(f,bundle.original[0])['pt']
        changed=proof is not None and raw=='A';check=not changed and not sentinel
        if changed or check:
            snap=dict(dataset=ds,sha256=m['sha']);old=predict(snap,bundle,False)
            assert (old['bar'],old['direction'],old['grades'],old['research_horizon'])==(b['bar'],b['direction'],b['grades'],b['group']),n
            new=predict(snap,bundle,True)
            assert (new['bar'],new['direction'])==(b['bar'],b['direction'])
            if check:
                assert (new['grades'],new['research_horizon'])==(b['grades'],b['group']);sentinel=True
            if changed:assert new['grades']['pt']=='A',n
            pred[key]=dict(bar=new['bar'],direction=new['direction'],grades=new['grades'],group=new['research_horizon'],replayed=True)
        else:pred[key]={**b,'replayed':False}
        trace[key]=dict(witness=proof,raw_point_pt=raw,changed=changed,control_reproduced=bool(changed or check),reused=not(changed or check))
        save(checkpoint,pred);save(path,trace)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes,spec_sha=digest(spec)));print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
