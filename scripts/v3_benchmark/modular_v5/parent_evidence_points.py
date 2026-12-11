"""Actual point traces at already-completed automatic trial clocks."""
import argparse,hashlib
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import digest
from .facts import plain
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_evidence_runtime import EvidenceParents,point,trace_prefixes


def run(study,source,out,arm,cases):
    dest=out/'父窗监督同样本全链对照';spec=read(dest/'point_spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');manifest=read(dest/'model_manifest.json')[arm];names={profiles[str(n)]['profile'] for n in cases};bundles={name:load(study,name) for name in names};shared={}
    for name in names:
        ref=manifest[name];assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);selector=clock_layers(bundles[name].previous.previous)[-1].pt['selector'];shared[name]=EvidenceParents(selector,saved['model'],arm)
    for n in cases:
        target=dest/'actual_point_reviews'/arm/f'{n}.json'
        if target.exists():assert read(target)['spec_sha']==digest(spec);continue
        receipt=read(dest/arm/'full_receipts'/f'{n}.json');a=receipt['prediction'];name=profiles[str(n)]['profile'];s=shared[name];s.calls=[];r,f=point(market[str(n)],a['bar'],a['direction'],bundles[name],s)
        assert (r['input_sha'],r['at'],r['side'],r['grades'])==(a['entry_sha'],a['bar'],a['direction'],a['grades'])
        original=next((d for d in receipt['parent_decisions'] if (d['input_sha'],d['side'])==(a['entry_sha'],a['direction'])),None);assert original==r['parent_decision']
        save(target,plain(dict(spec_sha=digest(spec),arm=arm,n=n,point=r,facts=f,parent_trace=trace_prefixes(market[str(n)],s),full_receipt=str(dest/arm/'full_receipts'/f'{n}.json'),automatic_grade_parity=True,scope='Actual point at this trial automatic clock, used to audit final gates/objects only; not an extra automatic full execution or a given-GT-clock acceptance score.')));print('actual trial point',arm,n,'grades',r['grades'],'parent',r['parent'],'PT',r['pt_review'],flush=True)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--arm',required=True);p.add_argument('--cases',nargs='+',type=int,required=True)
    run(**vars(p.parse_args()))
