"""Read-only outcome/response audit after the frozen three-arm full trial."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest,score_case
from .parent_evidence_benchmark import ARMS


def run(study,source,out):
    dest=out/'父窗监督同样本全链对照';spec=read(dest/'system_spec_domain10.json');assert read(dest/'system_complete.json')['spec_sha']==digest(spec)
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));labels=read(out/'父窗监督证据正负未知/candidate_labels.json')['records'];lookup={(r['input_sha'],r['side']):{tuple(c['span']):c['evidence']['label'] for c in r['candidates']} for r in labels};all_preds={};reviews={}
    for arm in ARMS:
        pred=read(dest/arm/'automatic_predictions.json');all_preds[arm]=pred;assert set(pred)==set(base);sc=read(dest/arm/'automatic_score.json');counts=Counter();gains=defaultdict(list);losses=defaultdict(list);group_gains=defaultdict(list);group_losses=defaultdict(list);group_changes=[];changed=[];parentstates=Counter();members=defaultdict(list)
        for m in meta:
            n=str(m['n']);a=pred[n];b=base[n];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs);r=read(dest/arm/'full_receipts'/f'{n}.json');assert r['prediction']==a and r['spec_sha']==digest(spec) and r['source_sha']==m['sha'];assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];assert bool(r['raw_result'])==a['replayed']
            if a['replayed']:
                raw=r['raw_result'];assert (a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group'])==(raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'],raw['research_horizon'])
            else:
                original=read(Path(r['raw_reused_from']));assert r['parent_trace']==original['parent_trace'];assert all(a[k]==original['prediction'][k] for k in ('bar','direction','entry_sha','grades','group'))
            for d in r['parent_decisions']:
                if d['reason'] in ('ranked_parent','same_parent'):
                    main,rear=d['chosen_main'],d['rear'];assert rear is None or main[0]<rear[0]<=rear[1]<=main[1]
                state=lookup.get((d['input_sha'],d['side']),{}).get(tuple(d['chosen_main']) if d['chosen_main'] else None,'unscored_context_or_candidate');parentstates[state]+=1;counts[d['reason']]+=1
            counts.update(full_receipts=1,parent_calls=len(r['parent_trace']['calls']),unique_case_contexts=len(r['parent_decisions']),actual=a['replayed'],reused=not a['replayed'])
            if y['exact'] and not x['exact']:gains[m['split']].append(m['n'])
            if x['exact'] and not y['exact']:losses[m['split']].append(m['n'])
            if a['group']==m['group'] and b['group']!=m['group']:group_gains[m['split']].append(m['n'])
            if b['group']==m['group'] and a['group']!=m['group']:group_losses[m['split']].append(m['n'])
            members[a['group']].append(m['n'])
            if a['group']!=b['group']:group_changes.append(dict(n=m['n'],split=m['split'],old=b['group'],new=a['group'],reference=m['group']))
            if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):
                entry=next((d for d in r['parent_decisions'] if (d['input_sha'],d['side'])==(a['entry_sha'],a['direction'])),None)
                changed.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],cluster=m['cluster'],whole_gain=y['exact'] and not x['exact'],whole_loss=x['exact'] and not y['exact'],old=b,new=a,actual_entry_parent=entry,scored_cells=cs))
        assert counts['full_receipts']==182 and counts['actual']==sc['execution']['actual_full'];reviews[arm]=dict(score=sc['stats'],dimensions=sc['dimensions'],groups=sc['groups'],whole_gains=gains,whole_losses=losses,group_gains=group_gains,group_losses=group_losses,group_changes=group_changes,group_members=members,execution_checks=counts,queried_parent_evidence_states=parentstates,changed_cases=changed)
    paired=[]
    for m in meta:
        n=str(m['n']);cs=[c for c in cells if c['n']==m['n']];a=all_preds[ARMS[1]][n];b=all_preds[ARMS[2]][n];x=score_case(a,cs);y=score_case(b,cs)
        if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):paired.append(dict(n=m['n'],split=m['split'],whole_gain=y['exact'] and not x['exact'],whole_loss=x['exact'] and not y['exact'],B=a,C=b,reference_group=m['group']))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    save(dest/'outcome_review.json',dict(arms=reviews,paired_C_vs_B_changes=paired,primary_denominators=[182,601,182],unscored_slots=491,validation='All50 already exposed; not blind generalization.',scope='Original182 frozen independent-study notes, not teacher truth. Evidence-state counts only for exact SHA+side+candidate matches; all other contexts unscored. No new naked-chart reading, no main adoption.'))
    print({a:dict(v['score']['all']) for a,v in reviews.items()},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
