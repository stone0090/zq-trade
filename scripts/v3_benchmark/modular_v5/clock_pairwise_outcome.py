"""Audit complete trial receipts; keep inherited execution flags historical."""
import argparse,hashlib
from copy import deepcopy
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from .parent_evidence_clock_cache import CachedClockFacts
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'定位同图成对17列排序';spec=read(dest/'system_spec.json');assert read(dest/'system_complete.json')['spec_sha']==digest(spec);ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));rawpred=read(dest/'automatic_predictions.json');meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');pred=deepcopy(rawpred);flags=[];counts=Counter();whole_gains=defaultdict(list);whole_losses=defaultdict(list);group_gains=defaultdict(list);group_losses=defaultdict(list);changes=[]
    for m in meta:
        n=str(m['n']);receipt=read(dest/'full_receipts'/f'{n}.json');a=pred[n];b=base[n];assert receipt['prediction']==rawpred[n] and receipt['spec_sha']==digest(spec) and receipt['source_sha']==m['sha'];assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];actual=receipt['raw_result']
        if a['replayed']:
            assert actual is not None;assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'],actual['research_horizon'])==(a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group']);counts['actual_full']+=1
            if a.get('unchanged_sentinel'):counts['actual_same_clock_sentinel']+=1
        else:
            assert actual is None;assert all(a[k]==b[k] for k in ('bar','direction','entry_sha','grades','group'));counts['same_clock_reused']+=1
            if a.get('unchanged_sentinel'):flags.append(m['n']);a['source_grading_sentinel']=True;a['unchanged_sentinel']=False
        a['clock_trial_actual_sentinel']=bool(a['replayed'] and a.get('unchanged_sentinel'));cs=[c for c in cells if c['n']==m['n']];x,y=score_case(b,cs),score_case(a,cs)
        if y['exact'] and not x['exact']:whole_gains[m['split']].append(m['n'])
        if x['exact'] and not y['exact']:whole_losses[m['split']].append(m['n'])
        if a['group']==m['group'] and b['group']!=m['group']:group_gains[m['split']].append(m['n'])
        if b['group']==m['group'] and a['group']!=m['group']:group_losses[m['split']].append(m['n'])
        if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):changes.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],reference_group=m['group'],scored_cells=cs))
    assert counts==dict(actual_full=14,same_clock_reused=168,actual_same_clock_sentinel=1);sc=score(meta,cells,base,pred);original=read(dest/'automatic_score.json');assert (sc['stats'],sc['dimensions'],sc['groups'])==(original['stats'],original['dimensions'],original['groups']);sc['execution']=dict(counts);sc['all_changes_including_clock']=changes;save(dest/'audited_automatic_predictions.json',pred);save(dest/'audited_automatic_score.json',sc);save(dest/'outcome_review.json',dict(whole_gains=whole_gains,whole_losses=whole_losses,group_gains=group_gains,group_losses=group_losses,changes=changes,execution=counts,metadata_correction=dict(inherited_prior_grading_sentinel_flags=flags,real_clock_sentinel=1,scope='Original predictions/full receipts/score retained unchanged. Only copied old sentinel attribution corrected in audited outputs; bar/direction/inputSHA/allgrades/group and all scoring counts exact.'),adopted=False,unscored_slots=491,validation='All50 already exposed'))
    # The pointwise17 value can be observed on just one side of a pair. Its
    # subtraction is then NaN and no longer identifies which side was missing.
    cache=CachedClockFacts.from_files(out);missing={}
    for name,rows in read(out/'入口连续外收单特征/training_designs.json').items():
        z=Counter()
        for r in rows:
            final=cache.rows[r['input_sha']]['extra'];y=np.asarray(r['targets'],dtype=bool);pos=bool(np.isfinite(final[y][0]));negative=np.isfinite(final[~y]);z.update(cases=1,positive_observed=pos,positive_missing=not pos,forward_pairs=len(negative),both_observed=int(np.sum(pos&negative)),both_missing=int(np.sum((not pos)&~negative)),positive_only_observed=int(np.sum(pos&~negative)),negative_only_observed=int(np.sum((not pos)&negative)))
        z['native_nan_pair_rows']=2*(z['forward_pairs']-z['both_observed']);assert z['native_nan_pair_rows']==read(dest/'training_designs.json')[name]['native_missing_pairs'];missing[name]=z
    save(dest/'missingness_orientation_audit.json',dict(profiles=missing,scope='Evidence-state audit of current paired17 representation only. NaN is retained, but delta alone cannot distinguish left-only, right-only or both-missing price facts. Other16 dimensions need not collide. This is not proof a presence flag improves rankings. No new fit or new facts.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('audited clock trial',sc['stats'],'whole losses',dict(whole_losses),'group losses',dict(group_losses),'metadata inherited flags',flags,'missing development',dict(missing['development']),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
