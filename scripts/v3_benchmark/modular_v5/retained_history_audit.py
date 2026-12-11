"""Read-only blind-spot audit of completed retained automatic experiments.

Oracle unions are hindsight diagnostics of this artifact set. Outputs from
different versions/parents cannot be assembled into a certified prediction.
"""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest,score_case,DIMS


def run(study,source,out):
    dest=out/'历史完整回执覆盖与盲点';spec=read(dest/'spec.json')
    sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');ctl=read(out/'active_research_control.json');main=read(Path(ctl['predictions']));by={m['n']:m for m in meta};grouped={m['n']:[c for c in cells if c['n']==m['n']] for m in meta};expected={str(m['n']) for m in meta};entry_cache={};unique={};skipped=[];accepted=[]
    assert len(meta)==182 and len(cells)==601
    for m in meta:assert digest(market[str(m['n'])])==m['sha'] and digest(read(source/f"{m['n']:03}_逐维精读.json"))==m['annotation_sha']
    def entry(n,bar,side):
        key=n,bar,side
        if key not in entry_cache:entry_cache[key]=digest(Context.freeze(market[str(n)],bar,side).dataset)
        return entry_cache[key]
    for filename in spec['receipt_files']:
        path=Path(filename);data=read(path)
        if not isinstance(data,dict) or set(data)!=expected:
            skipped.append(dict(path=filename,reason='not_exact_complete182_case_dictionary'));continue
        normalized={};verified=0;reason=None
        for m in meta:
            n=m['n'];p=data[str(n)]
            if not isinstance(p,dict) or not all(k in p for k in ('bar','direction','grades','group')):reason=f'{n}:missing_canonical_automatic_fields';break
            bar=p['bar'];side=p['direction'];grades=p['grades']
            if type(bar)!=int or side not in ('long','short') or not 0<=bar<len(market[str(n)]['bars']) or not isinstance(grades,dict) or not set(DIMS)<=set(grades):reason=f'{n}:invalid_clock_or_grade_schema';break
            if 'source_sha' in p and p['source_sha']!=m['sha']:reason=f'{n}:frozen_market_source_SHA_mismatch';break
            if 'entry_sha' in p:
                if p['entry_sha']!=entry(n,bar,side):reason=f'{n}:frozen_entry_SHA_mismatch';break
                verified+=1
            normalized[str(n)]=dict(bar=bar,direction=side,grades={d:grades[d] for d in DIMS},group=p['group'])
        if reason:skipped.append(dict(path=filename,reason=reason));continue
        identity=digest(normalized);tier='all182_entry_SHAs_verified' if verified==182 else 'entry_SHA_missing_or_partial_not_certified'
        accepted.append(dict(path=filename,semantic_digest=identity,verified_entry_SHAs=verified,tier=tier))
        if identity not in unique:unique[identity]=dict(predictions=normalized,paths=[],verified_paths=[],max_verified_entries=0)
        u=unique[identity];u['paths'].append(filename);u['max_verified_entries']=max(u['max_verified_entries'],verified)
        if verified==182:u['verified_paths'].append(filename)
    assert unique
    variants=[]
    for identity,u in unique.items():
        path=(u['verified_paths'] or u['paths'])[0];variants.append(dict(identity=identity,path=path,all_paths=u['paths'],fully_entry_verified=bool(u['verified_paths']),max_verified_entries=u['max_verified_entries'],predictions=u['predictions']))
    active_identity=digest({str(m['n']):dict(bar=main[str(m['n'])]['bar'],direction=main[str(m['n'])]['direction'],grades={d:main[str(m['n'])]['grades'][d] for d in DIMS},group=main[str(m['n'])]['group']) for m in meta});assert active_identity in unique
    rows=[];overall=defaultdict(Counter);never_dims=Counter();never_clock_dims=Counter();never_letter_dims=Counter();version_scores=[]
    for v in variants:
        counts=defaultdict(Counter)
        for m in meta:
            p=v['predictions'][str(m['n'])];s=score_case(p,grouped[m['n']])
            for scope in ('all',m['split']):counts[scope].update(cases=1,cells=s['total'],exact=s['exact'],flat=s['correct'],groups=p['group']==m['group'])
        version_scores.append(dict(path=v['path'],all_paths=v['all_paths'],identity=v['identity'],fully_entry_verified=v['fully_entry_verified'],scores=counts))
    for m in meta:
        n=m['n'];cs=grouped[n];clocks={(c['at'],c['side']) for c in cs};coherent=len(clocks)==1;whole=[];verified_whole=[];clock=[];cellrows=[]
        for v in variants:
            p=v['predictions'][str(n)]
            if score_case(p,cs)['exact']:
                whole.append(v['path'])
                if v['fully_entry_verified']:verified_whole.append(v['path'])
            if all((p['bar'],p['direction'])==(c['at'],c['side']) for c in cs):clock.append(v['path'])
        for c in cs:
            witnesses=[];verified_witnesses=[];clock_witnesses=[]
            for v in variants:
                p=v['predictions'][str(n)]
                if (p['bar'],p['direction'])==(c['at'],c['side']):
                    clock_witnesses.append(v['path'])
                    if p['grades'][c['dim']]==c['reference']:
                        witnesses.append(v['path'])
                        if v['fully_entry_verified']:verified_witnesses.append(v['path'])
            cellrows.append(dict(dimension=c['dim'],reference_clock=[c['at'],c['side']],reference=c['reference'],covered=bool(witnesses),fully_verified_covered=bool(verified_witnesses),clock_ever_found=bool(clock_witnesses),witness=(witnesses or [None])[0],fully_verified_witness=(verified_witnesses or [None])[0]))
            if not witnesses:
                never_dims[c['dim']]+=1
                (never_letter_dims if clock_witnesses else never_clock_dims)[c['dim']]+=1
        bound=coherent and all(c['covered'] for c in cellrows);verified_bound=coherent and all(c['fully_verified_covered'] for c in cellrows);main_exact=score_case(main[str(n)],cs)['exact']
        for scope in ('all',m['split']):overall[scope].update(cases=1,cells=len(cs),current_exact=main_exact,current_flat=score_case(main[str(n)],cs)['correct'],whole_ever_correct=bool(whole),verified_whole_ever_correct=bool(verified_whole),clock_ever_found=bool(clock),mixed_reference_clocks=not coherent,each_cell_ever_correct=sum(c['covered'] for c in cellrows),verified_each_cell_ever_correct=sum(c['fully_verified_covered'] for c in cellrows),coherent_cell_union_bound=bound,verified_coherent_cell_union_bound=verified_bound)
        rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],reference_group=m['group'],coherent_reference=coherent,current_exact=main_exact,whole_ever_correct=bool(whole),whole_witness=(whole or [None])[0],verified_whole_ever_correct=bool(verified_whole),verified_whole_witness=(verified_whole or [None])[0],clock_ever_found=bool(clock),clock_witness=(clock or [None])[0],coherent_cell_union_bound=bound,verified_coherent_cell_union_bound=verified_bound,never_correct_dimensions=[c['dimension'] for c in cellrows if not c['covered']],cells=cellrows))
    assert overall['all']['current_exact']==62 and overall['all']['current_flat']==330
    summary=dict(input_files=len(spec['receipt_files']),accepted_files=len(accepted),skipped_files=len(skipped),unique_whole_output_sets=len(variants),fully_entry_verified_output_sets=sum(v['fully_entry_verified'] for v in variants),scores=overall,never_correct_cells_by_dimension=never_dims,never_correct_because_clock_not_found=never_clock_dims,never_correct_letter_despite_some_right_clock=never_letter_dims,best_single_version=max(version_scores,key=lambda r:r['scores']['all']['exact']),new_cases_needed_beyond_retained_whole_union=max(0,137-overall['all']['whole_ever_correct']),new_cases_needed_beyond_optimistic_cell_union=max(0,137-overall['all']['coherent_cell_union_bound']),unscored_items=491,scope='Hindsight oracle over INCLUDED retained complete automatic files only. A union is not a fitted model or deployable system; per-cell unions can mix incompatible parents/versions. Missing entry-SHA tier is explicitly not source-certified. Neither oracle proves reachability of137, independence, or generalization; all validation exposed. No replay/model fit/GT or production change.')
    save(dest/'receipt_inventory.json',dict(accepted=accepted,skipped=skipped));save(dest/'version_scores.json',version_scores);save(dest/'case_blindspots.json',rows);save(dest/'summary.json',summary)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('history oracle', {k:summary[k] for k in ('input_files','accepted_files','skipped_files','unique_whole_output_sets','fully_entry_verified_output_sets','scores','never_correct_cells_by_dimension','never_correct_because_clock_not_found','never_correct_letter_despite_some_right_clock')},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
