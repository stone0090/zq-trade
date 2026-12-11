"""Audit both automatic arms, exact schema journals, and paired error flows."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from .parent_count_fit import DEST,ARMS,sha
from .parent_count_kernel import SCHEMAS
from .parent_archived_rbf import row_form
from .lk_ab_market_retention import score


def flows(meta,cells,old,new):
    whole_gains=defaultdict(list);whole_losses=defaultdict(list);group_gains=defaultdict(list);group_losses=defaultdict(list);changes=[]
    for m in meta:
        n=str(m['n']);a,b=old[n],new[n];cs=[c for c in cells if c['n']==m['n']];x,y=score_case(a,cs),score_case(b,cs)
        if y['exact'] and not x['exact']:whole_gains[m['split']].append(m['n'])
        if x['exact'] and not y['exact']:whole_losses[m['split']].append(m['n'])
        if a['group']!=m['group'] and b['group']==m['group']:group_gains[m['split']].append(m['n'])
        if a['group']==m['group'] and b['group']!=m['group']:group_losses[m['split']].append(m['n'])
        if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):
            changes.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],old=a,new=b,old_exact=x['exact'],new_exact=y['exact'],scored_cells=cs,reference_group=m['group']))
    sc=score(meta,cells,old,new)
    return dict(stats=sc['stats'],dimensions=sc['dimensions'],groups=sc['groups'],whole_gains=whole_gains,whole_losses=whole_losses,group_gains=group_gains,group_losses=group_losses,changes=changes)


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'system_spec.json');spec_sha=digest(spec)
    assert read(dest/'system_complete.json')['spec_sha']==spec_sha
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));manifest=read(dest/'model_manifest.json');pred={a:read(dest/a/'automatic_predictions.json') for a in ARMS};reports={}
    for arm in ARMS:
        execution=Counter();kernels=Counter();target=dest/arm;by_n={}
        for m in meta:
            n=str(m['n']);r=read(target/'full_receipts'/f'{n}.json');a=pred[arm][n]
            assert r['prediction']==a and (r['source_sha'],r['spec_sha'])==(m['sha'],spec_sha)
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha']
            if a['replayed']:
                raw=r['raw_result'];assert raw is not None
                assert (raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'],raw['research_horizon'])==(a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group'])
                execution['actual_full']+=1;execution['actual_same_trace_sentinel']+=bool(a.get('unchanged_sentinel'))
            else:
                assert r['raw_result'] is None and not a['unchanged_sentinel'];original=read(Path(r['raw_reused_from']))
                assert r['parent_trace']==original['parent_trace'] and all(a[k]==original['prediction'][k] for k in ('bar','direction','entry_sha','grades','group'))
                execution['complete_trace_reused']+=1
            for d in r['parent_decisions']:
                if d['reason'] in ('ranked_parent','same_parent'):
                    p,rear=d['chosen_main'],d['rear'];assert p[1]-p[0]+1>=10 and (rear is None or p[0]<rear[0]<=rear[1]<=p[1])
                execution['queried_'+d['reason']]+=1
            execution['clock_changed']+=(a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction'])
            candidates=[d for d in r['parent_decisions'] if d['at']==a['bar'] and d['side']==a['direction'] and d['input_sha']==a['entry_sha']]
            by_n[n]=dict(entry_sha=a['entry_sha'],bar=a['bar'],direction=a['direction'],entry_parent_decisions=candidates)
        assert execution['actual_full']+execution['complete_trace_reused']==182
        assert execution['complete_trace_reused']==0 or execution['actual_same_trace_sentinel']==1
        for name,ref in manifest[arm].items():
            folder=target/'runtime_rank_cache'/name;ledger=read(folder/'manifest.json');schema=SCHEMAS[22 if arm==ARMS[0] else 23]
            assert (ledger['head_sha'],ledger['spec_sha'],ledger['schema'])==(ref['sha256'],spec_sha,schema)
            for filename,h in ledger['entries'].items():
                p=folder/filename;assert sha(p)==h;r=read(p);rows=[(v['span'],v['features22']) for v in r['rows']]
                assert (r['head_sha'],r['spec_sha'],r['schema'])==(ref['sha256'],spec_sha,schema)
                key=(r['head_sha'],r['input_sha'],r['side'],digest(row_form(rows)),schema);assert p.stem==digest(key)
                ranking=r['prediction'];assert ranking['chosen']==ranking['order'][0]['span'] and not ranking['independence_verified']
                assert sorted(tuple(v['span']) for v in ranking['order'])==sorted(tuple(s) for s,v in rows)
                assert np.isfinite([v['mean_symmetric_margin'] for v in ranking['order']]).all()
                kernels['committed_new_predictions']+=1
        report=flows(meta,cells,base,pred[arm]);original=read(target/'automatic_score.json')
        assert (report['stats'],report['dimensions'],report['groups'])==(original['stats'],original['dimensions'],original['groups'])
        report.update(execution_checks=execution,kernel_journal_checks=kernels,unscored_slots=491,validation_scope='All50validation exposed, not blind.',adopted=False)
        save(target/'outcome_review.json',report);save(target/'entry_parent_decisions.json',by_n);reports[arm]=report
        print('audited',arm,'stats',report['stats'],'execution',dict(execution),'kernels',dict(kernels),'gains',dict(report['whole_gains']),'losses',dict(report['whole_losses']),flush=True)
    paired=flows(meta,cells,pred[ARMS[0]],pred[ARMS[1]]);save(dest/'count_single_factor_outcome.json',paired)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    save(dest/'outcome_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,main_adopted=False,new_models=10,old_models_refitted=0,full_cases=364,unscored_slots_per_arm=491))
    print('count only paired',paired['stats'],'whole gains',dict(paired['whole_gains']),'losses',dict(paired['whole_losses']),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
