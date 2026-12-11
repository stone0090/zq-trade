"""Prepare existing partial15 facts for an independent C-vs-qualified study.

This audit fits no classifier and changes no rating. Reference parents are
training/diagnostic frames only; current inference frames stay market-derived.
"""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .research_runtime_v5 import load
from .lk_partial import partial,legacy_cutoff,FEATURES


def run(study,source,out):
    market=read(source/'读图行情.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');refs=read(study/'V5/连续性核验/开发父窗监督.json');samples=[]
    for ref in refs:
        c=next((c for c in cells if c['dim']=='lk' and (c['n'],c['at'],c['side'],c['input_sha'])==(ref['n'],ref['at'],ref['side'],ref['sha'])),None)
        if not c:continue
        n=ref['n'];assert by[n]['split']=='development';ctx=Context.freeze(market[str(n)],ref['at'],ref['side'],[ref['start'],ref['end']]);assert digest(ctx.dataset)==ref['sha'];obs=partial(legacy_cutoff(ctx))
        if obs:assert tuple(obs['facts'])==FEATURES
        samples.append(dict(n=n,at=ref['at'],side=ref['side'],input_sha=ref['sha'],cluster=by[n]['cluster'],reference_lk=c['reference'],target_C=c['reference']=='C',reference_parent=list(ctx.parent),observation=obs))
    assert len(samples)==81
    training={};counts={}
    for name in sorted({p['profile'] for p in profiles.values()}):
        allowed=set(load(study,name).previous.original[0]['train_clusters']);rows=[r for r in samples if r['cluster'] in allowed];training[name]=rows;counts[name]=dict(rows=len(rows),classes=Counter(r['reference_lk'] for r in rows),usable=sum(r['observation'] is not None for r in rows),C_sources=len({r['cluster'] for r in rows if r['target_C']}),partial_local_missing=sum(bool(r['observation'] and not r['observation']['facts']['local_pullback_present']) for r in rows))
    ctl=read(out/'active_research_control.json');points=read(Path(ctl['context_receipts']));observations={};coverage=Counter()
    for key,p in points['records'].items():
        n=int(key.split('/')[0]);ctx=Context.freeze(market[str(n)],p['at'],p['side'],p['parent']);assert digest(ctx.dataset)==p['input_sha'];obs=partial(legacy_cutoff(ctx));observations[key]=obs
        if obs:
            assert tuple(obs['facts'])==FEATURES;coverage['partial15_available']+=1;coverage['local_missing_but_distribution_retained']+=not bool(obs['facts']['local_pullback_present'])
        coverage['contexts']+=1
    dest=out/'LK独立C否决输入盘点';save(dest/'training_designs.json',dict(samples=samples,profiles=training,counts=counts,features=list(FEATURES)));
    save(dest/'current_context_inputs.json',dict(recipe=ctl['variant'],records=observations,coverage=coverage,warning='Reference clocks are supplied only for diagnostics; never feed the scored case ID, truth or bounds into inference.'))
    save(dest/'scope.json',dict(no_classifier_fitted=True,primary_unchanged=ctl['scores'],target='Independent C evidence only; preserve A/B grader and actual dependency gates',unknown_policy='Missing local six fields have an explicit mask; missing parent remains missing, never default C',training_frames='Existing81 source-limited registered parents; not supplied at inference',validation='Already exposed50, not blind'))
    print(counts,dict(coverage),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
