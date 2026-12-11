"""Read-only primary/paired outcome and durable kernel receipt audit."""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from .parent_archived_rbf import row_form
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'存量父窗RBF全链补验';spec=read(dest/'system_spec.json');spec_sha=digest(spec);assert read(dest/'system_complete.json')['spec_sha']==spec_sha;ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));pred=read(dest/'automatic_predictions.json');meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');counts=Counter();gains=defaultdict(list);losses=defaultdict(list);gg=defaultdict(list);gl=defaultdict(list);groups=[];changes=[]
    for m in meta:
        n=str(m['n']);r=read(dest/'full_receipts'/f'{n}.json');a=pred[n];b=base[n];assert r['prediction']==a and r['source_sha']==m['sha'] and r['spec_sha']==spec_sha;assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];raw=r['raw_result']
        if a['replayed']:
            assert raw is not None;assert (raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'],raw['research_horizon'])==(a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group']);counts['actual_full']+=1;counts['actual_same_trace_sentinel']+=bool(a.get('unchanged_sentinel'))
        else:
            assert raw is None and not a['unchanged_sentinel'];original=read(Path(r['raw_reused_from']));assert r['parent_trace']==original['parent_trace'];assert all(a[k]==original['prediction'][k] for k in ('bar','direction','entry_sha','grades','group'));counts['complete_trace_reused']+=1
        for d in r['parent_decisions']:
            if d['reason'] in ('ranked_parent','same_parent'):
                p,rear=d['chosen_main'],d['rear'];assert p[1]-p[0]+1>=10 and (rear is None or p[0]<rear[0]<=rear[1]<=p[1])
            counts['queried_'+d['reason']]+=1
        cs=[c for c in cells if c['n']==m['n']];x,y=score_case(b,cs),score_case(a,cs)
        if y['exact'] and not x['exact']:gains[m['split']].append(m['n'])
        if x['exact'] and not y['exact']:losses[m['split']].append(m['n'])
        if b['group']!=m['group'] and a['group']==m['group']:gg[m['split']].append(m['n'])
        if b['group']==m['group'] and a['group']!=m['group']:gl[m['split']].append(m['n'])
        if a['group']!=b['group']:groups.append(dict(n=m['n'],split=m['split'],old=b['group'],new=a['group'],reference=m['group']))
        if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):changes.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],scored_cells=cs))
    assert (counts['actual_full'],counts['complete_trace_reused'],counts['actual_same_trace_sentinel'])==(88,94,1);sc=score(meta,cells,base,pred);original_score=read(dest/'automatic_score.json');assert (sc['stats'],sc['dimensions'],sc['groups'])==(original_score['stats'],original_score['dimensions'],original_score['groups'])
    manifest=read(dest/'model_manifest.json');journal_counts=Counter()
    for profile,ref in manifest.items():
        folder=dest/'runtime_rank_cache'/profile;ledger=read(folder/'manifest.json');assert (ledger['head_sha'],ledger['spec_sha'])==(ref['sha256'],spec_sha)
        for name,h in ledger['entries'].items():
            p=folder/name;assert hashlib.sha256(p.read_bytes()).hexdigest()==h;v=read(p);assert (v['head_sha'],v['spec_sha'])==(ref['sha256'],spec_sha);rows=[(c['span'],c['features22']) for c in v['rows']];key=(v['head_sha'],v['input_sha'],v['side'],digest(row_form(rows)));assert p.stem==digest(key);ranking=v['prediction'];assert ranking['chosen']==ranking['order'][0]['span'];assert sorted(tuple(c['span']) for c in ranking['order'])==sorted(tuple(s) for s,x in rows);assert np.isfinite([c['mean_symmetric_margin'] for c in ranking['order']]).all();journal_counts['committed_new_predictions']+=1
    assert journal_counts['committed_new_predictions']==284;save(dest/'outcome_review.json',dict(stats=sc['stats'],dimensions=sc['dimensions'],groups=sc['groups'],whole_gains=gains,whole_losses=losses,group_gains=gg,group_losses=gl,group_changes=groups,changes=changes,execution_checks=counts,kernel_journal_checks=journal_counts,paired_vs_weighted_LR=read(dest/'paired_vs_weighted_LR.json')['stats'],new_fits=0,adopted=False,unscored_slots=491,scope='Actual automatic182/601/182. All50validation exposed; archived negative-label limitations remain. Other unrun old models are not rejected from coordinate scores alone.'))
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('archived RBF outcome audited',dict(counts),'gains',dict(gains),'losses',dict(losses),'group losses',dict(gl),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
