"""C reference/market training frames and separate extra-label cohort control."""
import argparse
from pathlib import Path
from collections import Counter
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .research_runtime_v6 import load,VERSION
from .lk_input_producer import LKInputProducer
from .lk_partial import partial,legacy_cutoff,FEATURES
from .forest_control import verify_forest
from .lk_c_trial_v6 import run as evaluate

ARMS=('common_reference','common_market','all_market')


def run(study,source,out):
    dest=out/'LK独立C训练父窗对齐';spec=read(dest/'spec.json');ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[53,310,128]
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');dev=[c for c in cells if c['dim']=='lk' and by[c['n']]['split']=='development'];assert len(dev)==91
    old_design=read(out/'LK独立C否决输入盘点/training_designs.json');coverage=read(out/'LK训练父窗来源内层对齐/coverage.json');receipts=read(out/'LK训练父窗来源内层对齐/nested_selector_receipts.json');receipt_by={(r['outer'],r['blocked']):r for r in receipts};bundles={n:load(study,n) for n in old_design['profiles']};producer=LKInputProducer(bundles['development'].previous.lk_kernel);used={};all_rows={};designs={};stats={};controls={}
    for name,b in bundles.items():
        allowed=set(b.previous.previous.original[0]['train_clusters']);cached={(r['n'],r['at'],r['side']):r for r in coverage[name]['all_known_parent_rows']};rows=[];ranks={}
        for c in dev:
            n=c['n'];blocked=by[n]['cluster']
            if blocked not in allowed:continue
            receipt=receipt_by[(name,blocked)];assert set(receipt['train_clusters'])==allowed-{blocked}
            if blocked not in ranks:
                assert hashlib.sha256(Path(receipt['path']).read_bytes()).hexdigest()==receipt['sha256'];rank=joblib.load(receipt['path']);assert rank['identity']==receipt['identity'];ranks[blocked]=rank['model'];used[receipt['path']]=receipt
            ctx=Context.freeze(market[str(n)],c['at'],c['side']);assert digest(ctx.dataset)==c['input_sha'];key=(n,c['at'],c['side'])
            if key in cached:
                prior=cached[key];assert prior['input_sha']==c['input_sha'] and prior['blocked_source']==blocked and prior['selector_path']==receipt['path'];parent=prior['market_parent'];origin='frozen_source_nested_parent_receipt'
            else:
                result=producer.produce(ctx,ranks[blocked]);parent=result.spans['parent_hypothesis'];origin='new_market_only_parent'
            obs=partial(legacy_cutoff(Context.freeze(ctx.dataset,c['at'],c['side'],parent)))
            if obs:assert tuple(obs['facts'])==FEATURES
            rows.append(dict(n=n,at=c['at'],side=c['side'],input_sha=c['input_sha'],cluster=blocked,reference_lk=c['reference'],target_C=c['reference']=='C',market_parent=parent,market_observation=obs,parent_origin=origin,selector_path=receipt['path']))
        full=old_design['profiles'][name];row_by={(r['n'],r['at'],r['side']):r for r in rows};common=[]
        for r in full:
            m=row_by[(r['n'],r['at'],r['side'])];assert (m['target_C'],m['input_sha'])==(r['target_C'],r['input_sha'])
            if m['market_observation']:common.append({**r,**m,'reference_observation':r['observation']})
        previous_keys={(r['n'],r['at'],r['side']) for r in full};added=sorted([r for r in rows if (r['n'],r['at'],r['side']) not in previous_keys and r['market_observation']],key=lambda r:(r['n'],r['at'],r['side']))
        designs[name]=dict(common_reference=common,common_market=common,all_market=common+added);all_rows[name]=rows
        X=[list(r['observation']['facts'].values()) for r in full];y=[r['target_C'] for r in full];scaler=clone(b.C_model[0]).fit(X)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(scaler,field),getattr(b.C_model[0],field))
        trees=verify_forest(b.C_model[-1],scaler.transform(X),y);controls[name]=dict(rows=len(full),scaler_exact=True,forest_trees_exact=trees)
        stats[name]=dict(reference_full=len(full),common=len(common),all_market=len(common)+len(added),dropped=[r['n'] for r in full if not row_by[(r['n'],r['at'],r['side'])]['market_observation']],added=[r['n'] for r in added],common_classes=Counter(r['reference_lk'] for r in common),all_market_classes=Counter(r['reference_lk'] for r in common+added),rows_with_changed_parent=sum(r['reference_parent']!=list(r['market_parent']) for r in common))
        print('coverage',name,stats[name],flush=True);save(dest/'partial_training_designs.json',designs)
    save(dest/'training_designs.json',designs);save(dest/'market_inputs.json',all_rows);save(dest/'coverage.json',stats);save(dest/'control_reproduction.json',controls);save(dest/'nested_selector_receipts.json',list(used.values()))
    fitted={a:{} for a in ARMS};fit_stats={a:{} for a in ARMS}
    for arm in ARMS:
        folder=dest/arm;folder.mkdir(exist_ok=True)
        for name,b in bundles.items():
            rows=designs[name][arm];field='reference_observation' if arm=='common_reference' else 'market_observation';X=[list(r[field]['facts'].values()) for r in rows];y=[r['target_C'] for r in rows];path=folder/f'{name}.joblib'
            if path.exists():
                saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(b.C_model).fit(X,y);joblib.dump(dict(model=head,features=list(FEATURES),train_clusters=sorted(b.previous.previous.original[0]['train_clusters']),spec_sha=digest(spec),target='C_vs_nonC'),path)
            for a,z in zip(head,b.C_model):assert a.get_params(deep=False)==z.get_params(deep=False)
            fitted[arm][name]=head;fit_stats[arm][name]=dict(rows=len(rows),C=sum(y),nonC=len(y)-sum(y),parameters_unchanged=True,training_cases=[r['n'] for r in rows]);print('fit',arm,name,len(rows),flush=True)
        save(dest/'fit_verification.json',fit_stats)
    for arm in ARMS:evaluate(study,source,out,dest/arm,fitted[arm])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
