"""Freeze positive/explicit-negative/unknown scope evidence without GT edits."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
from .audit import read,save
from .contracts import Context,digest,score_case
from .parent_supervision_evidence import label

REASONS={
    'prior_regime_or_directional_leg':[4,5,6,31,35,44,45,59,71,100,101,114,124,137,143,159],
    'incomplete_suffix_or_missing_initial_reaction':[3,12,26,27,29,30,38,41,46,55,62,63,69,74,80,81,91,97,103,108,113,116,117,120,123,130,131,136,141,142,145,148,154,163],
    'boundary_directional_bars_not_part_of_accumulation':[37,105,119,181],
}


def run(study,source,out):
    dest=out/'父窗监督证据正负未知';spec=read(dest/'spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    refs={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')};observed=read(out/'父窗当前候选与排序核验/original_candidate_features.json');market=read(source/'读图行情.json');meta={r['n']:r for r in read(study/'manifest.json')};bad={};evidence=[];reasonby={n:k for k,ids in REASONS.items() for n in ids}
    for line in (study/'V5/连续性核验/开发父窗明确反例.txt').read_text().splitlines():
        if not line or line.startswith('#'):continue
        n,start=map(int,line.split());r=refs[n];path=source/f'{n:03}_逐维精读.json';doc=read(path);assert meta[n]['split']=='development' and digest(doc)==r['annotation_sha']==meta[n]['annotation_sha'] and doc['dl_note']==r['note'] and str(start) in r['note'];bad.setdefault(n,[]).append(start);evidence.append(dict(n=n,assessment=[r['at'],r['side']],reference=[r['start'],r['end']],rejected_scope=[start,r['end']],source_field='dl_note',source_path=str(path),source_sha256=sha(path),annotation_digest=r['annotation_sha'],note=r['note'],reviewed_text_role=reasonby[n],review_scope='Textual scope rejection reviewed in frozen independent-study notes; no new chart-read or teacher-verdict claim. Invalid as whole DL parent may remain useful as a local shoulder.'))
    assert len(evidence)==54 and set(bad)==set(reasonby)
    rows=[];totals=Counter();eligible=[];conflicts=[]
    for row in observed:
        n=row['n'];r=refs[n];ctx=Context.freeze(market[str(n)],r['at'],r['side']);assert meta[n]['split']=='development' and digest(ctx.dataset)==r['sha']==row['input_sha'];candidates=[];counts=Counter()
        for v in row['candidates']:
            result=label(v['span'],r,bad.get(n,[]));counts[result['label']]+=1;totals[result['label']]+=1;totals['old_canonical_negative']+=not result['canonical_hit']
            if result['canonical_hit'] and result['label']=='explicit_negative':conflicts.append(dict(n=n,span=v['span']))
            candidates.append(dict(span=v['span'],features22=v['features'],evidence=result))
        trainable=counts['registered_positive']>0 and counts['explicit_negative']>0
        if trainable:eligible.append(n)
        rows.append(dict(n=n,input_sha=r['sha'],at=r['at'],side=r['side'],cluster=r['cluster'],canonical_parent=[r['start'],r['end']],explicit_bad_starts=bad.get(n,[]),candidates=candidates,counts=counts,trainable=trainable))
    totals.update(contexts=len(rows),candidate_count=sum(len(r['candidates']) for r in rows),matched_positive_negative_cases=len(eligible),explicit_negative_notes=len(evidence))
    splits={}
    for path in sorted((study/'profiles-visits').glob('*.json')):
        allowed=set(read(path)['train_clusters']);caseids=[r['n'] for r in rows if r['trainable'] and r['cluster'] in allowed];splits[path.stem]=dict(cases=len(caseids),ids=caseids,represented_clusters=len({refs[n]['cluster'] for n in caseids}),allowed_clusters=sorted(allowed))
    ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));cells=read(study/'full-visits-cells.json');examples=[]
    for n,start in ((23,383),(88,374)):
        r=refs[n];selected=next(x for x in rows if x['n']==n);alts=[v for v in selected['candidates'] if v['span'][0]==start];assert alts and all(v['evidence']['label']=='unknown' and not v['evidence']['canonical_hit'] for v in alts)
        examples.append(dict(n=n,documented_alternate_count_start=start,note=r['note'],source_path=str(source/f'{n:03}_逐维精读.json'),source_sha256=sha(source/f'{n:03}_逐维精读.json'),candidates=alts,current_automatic_score=score_case(base[str(n)],[c for c in cells if c['n']==n]),role='Explicit alternate duration reading is not full-parent positive truth. It is also not a documented negative merely because canonical left differs.'))
    assert examples[1]['current_automatic_score']['exact']
    save(dest/'explicit_rejection_evidence.json',evidence);save(dest/'candidate_labels.json',dict(records=rows,scope='Fitting/scoring-only evidence labels; no reference coordinates or labels enter runtime parent ranking.'));save(dest/'alternative_start_examples.json',examples)
    save(dest/'summary.json',dict(counts=totals,matched_case_ids=eligible,profile_cohorts=splits,registration_rejection_conflicts=conflicts,old_proxy_policy_superseded=True,scope='Old >25 canonical-coordinate gate and all-noncanonical-negative assumption superseded for new evidence-aware trials. Original frozen GT grades/clock/annotations remain unchanged. Unknown candidates are not negatives, successful structures, or unscored GT dimensions. All50validation exposed; coordinate/oracle proxies never substitute182whole/601flat/182groups.'))
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('parent evidence supervision',dict(totals),'profiles',{k:v['cases'] for k,v in splits.items()},'conflicts',conflicts,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
