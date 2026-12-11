"""Source-nested LK parent alignment, with matched-cohort controls."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v5 import load,VERSION
from .lk_input_producer import LKInputProducer
from .lk_saved_candidate import bound_measure,pick
from .lk_posthead import enrich
from .lk_shallow_runtime import predict
from .forest_control import verify_forest

ARMS=('common_reference','common_market','all_market')


def run(study,source,out):
    dest=out/'LK训练父窗来源内层对齐';spec=read(dest/'spec.json')
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[51,312,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    names=sorted({v['profile'] for v in profiles.values()});bundles={n:load(study,n) for n in names};producer=LKInputProducer(bundles[names[0]].lk_kernel)
    points=read(Path(ctl['context_receipts']));assert points['recipe']==VERSION
    # This producer is the actual accepted inference geometry, not a new frame.
    parity=Counter()
    for key,point in points['records'].items():
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],point['at'],point['side']);r=producer.produce(ctx,b.previous.pt['selector'])
        assert digest(ctx.dataset)==point['input_sha'];assert plain(r.spans['parent_hypothesis'])==point['parent'];expected=point['lk_candidate'].get('observation');observed=r.facts['observation'];assert (observed is None)==(expected is None)
        if observed:
            for field in ('span','head','peak','low'):assert observed[field]==expected[field]
            np.testing.assert_allclose(r.facts['vector'],list(expected['facts'].values()),rtol=1e-12,atol=1e-12);parity['vector14_equal']+=1
        parity.update(contexts=1,parent_equal=1,missing_state_equal=1)
    save(dest/'inference_producer_parity.json',parity);print('producer parity',parity,flush=True)
    refs=read(study/'V5/连续性核验/开发父窗监督.json');samples=[]
    for ref in refs:
        c=next((c for c in cells if c['dim']=='lk' and (c['n'],c['at'],c['side'],c['input_sha'])==(ref['n'],ref['at'],ref['side'],ref['sha'])),None)
        if not c:continue
        n=ref['n'];assert by[n]['split']=='development';ctx=Context.freeze(market[str(n)],ref['at'],ref['side'],[ref['start'],ref['end']]);assert digest(ctx.dataset)==ref['sha']
        old=enrich(bound_measure(ctx,bundles[names[0]].lk_kernel),ctx.dataset['bars'],ctx.side)
        samples.append(dict(n=n,at=ref['at'],side=ref['side'],y=c['reference'],input_sha=ref['sha'],reference_parent=list(ctx.parent),reference_observation=old))
    assert len(samples)==81
    cached=read(out/'LK固定14事实浅层分级/training_designs.json');receipts=read(out/'PT训练输入生产者2x2/nested_selector_receipts.json');receipt_by={(r['outer'],r['blocked']):r for r in receipts};assert len(receipt_by)==60
    for r in receipts:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] and r['blocked'] not in r['train_clusters']
    design={};coverage={};controls={};used={}
    for name,b in bundles.items():
        allowed=set(b.previous.original[0]['train_clusters']);rows=[]
        for s in samples:
            n=s['n'];blocked=by[n]['cluster']
            if blocked not in allowed:continue
            receipt=receipt_by[(name,blocked)];assert set(receipt['train_clusters'])==allowed-{blocked};rank=joblib.load(receipt['path']);assert rank['identity']==receipt['identity'];used[receipt['path']]=receipt
            ctx=Context.freeze(market[str(n)],s['at'],s['side']);assert digest(ctx.dataset)==s['input_sha'];r=producer.produce(ctx,rank['model']);rows.append({**s,'market_parent':plain(r.spans['parent_hypothesis']),'market_status':r.status,'market_reason':r.facts.get('reason'),'market_observation':r.facts['observation'],'parent_trace':r.facts['parent_trace'],'selector_path':receipt['path'],'blocked_source':blocked})
        full=[r for r in rows if r['y'] in ('A','B') and r['reference_observation']];known=cached[name];assert [r['n'] for r in full]==[r['n'] for r in known]
        for a,z in zip(full,known):
            assert (a['n'],a['y'],a['input_sha'],a['reference_parent'])==(z['n'],z['y'],z['input_sha'],z['parent']);np.testing.assert_allclose(list(a['reference_observation']['facts'].values()),list(z['observation']['facts'].values()),rtol=1e-12,atol=1e-12)
        X=[list(r['reference_observation']['facts'].values()) for r in full];y=[r['y'] for r in full];scaler=clone(b.lk_model[0]).fit(X)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(scaler,field),getattr(b.lk_model[0],field))
        trees=verify_forest(b.lk_model[-1],scaler.transform(X),y);controls[name]=dict(rows=len(full),vector14_reproduced=len(full),scaler_exact=True,forest_trees_exact=trees)
        common=[r for r in full if r['market_observation']];all_market=[r for r in rows if r['y'] in ('A','B') and r['market_observation']]
        design[name]=dict(common_reference=common,common_market=common,all_market=all_market)
        coverage[name]=dict(reference_full=len(full),common=len(common),market_all=len(all_market),dropped_reference=[r['n'] for r in full if not r['market_observation']],added_market=[r['n'] for r in all_market if not r['reference_observation']],reference_AB_classes=Counter(r['y'] for r in full),common_AB_classes=Counter(r['y'] for r in common),all_market_AB_classes=Counter(r['y'] for r in all_market),all_known_parent_rows=rows)
        save(dest/'partial_training_designs.json',design);print('coverage',name,{k:v for k,v in coverage[name].items() if k!='all_known_parent_rows'},flush=True)
    save(dest/'training_designs.json',design);save(dest/'coverage.json',coverage);save(dest/'control_reproduction.json',controls);save(dest/'nested_selector_receipts.json',list(used.values()))
    heads={a:{} for a in ARMS};fits={a:{} for a in ARMS}
    for arm in ARMS:
        for name,b in bundles.items():
            rows=design[name][arm];field='reference_observation' if arm=='common_reference' else 'market_observation';X=[list(r[field]['facts'].values()) for r in rows];y=[r['y'] for r in rows];assert set(y)=={'A','B'};path=dest/arm/f'{name}.joblib';path.parent.mkdir(exist_ok=True)
            if path.exists():
                saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(b.lk_model).fit(X,y);joblib.dump(dict(model=head,train_clusters=sorted(b.previous.original[0]['train_clusters']),actual_training_clusters=sorted({by[r['n']]['cluster'] for r in rows}),spec_sha=digest(spec)),path)
            for old_stage,new_stage in zip(b.lk_model,head):assert old_stage.get_params(deep=False)==new_stage.get_params(deep=False)
            heads[arm][name]=head;fits[arm][name]=dict(cases=len(rows),classes=Counter(y),columns=14,parameters_unchanged=True,training_cases=[r['n'] for r in rows]);print('fit',arm,name,len(rows),flush=True)
    save(dest/'fit_verification.json',fits)
    base=read(Path(ctl['predictions']));v4=read(Path(read(out/'research_control_pt_candidate_witness_v4.json')['predictions']));old_lr=read(out/'LK局部加头后分布/automatic_predictions.json');old_lr_models={n:joblib.load(out/f'LK局部加头后分布/{n}.joblib')['model'] for n in names};finished={};finished_hooks={}
    for arm in ARMS:
        folder=dest/arm;stats=defaultdict(Counter);given_rows=[]
        for c in cells:
            if c['dim']!='lk':continue
            n=c['n'];name=profiles[str(n)]['profile'];p=points['records'][f"{n}/{c['at']}_{c['side']}"];obs=p['lk_candidate'].get('observation');raw=p['raw_heads']['lk'];old=pick(bundles[name].lk_model,obs,raw);new=pick(heads[arm][name],obs,raw)
            for scope in ('all',by[n]['split']):stats[scope].update(cases=1,old_correct=old==c['reference'],new_correct=new==c['reference'],gain=new==c['reference']!=old,loss=old==c['reference']!=new)
            given_rows.append(dict(n=n,old=old,new=new,reference=c['reference']))
        save(folder/'given_lk_score.json',dict(stats=stats,rows=given_rows));print(arm,'given',dict(stats),flush=True)
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};traces=read(folder/'decision_trace.json') if (folder/'decision_trace.json').exists() else {};sentinel=any(a.get('unchanged_sentinel') for a in pred.values());hooks={}
        for m in meta:
            n=m['n'];key=str(n);b=base[key];name=profiles[key]['profile'];p=points['records'][f"{n}/{b['bar']}_{b['direction']}"];obs=p['lk_candidate'].get('observation');original=p['lk_candidate']['old_assembly_hook'];primary=p['lk_candidate']['new_assembly_hook'];new=pick(heads[arm][name],obs,original);hooks[key]=new
            if key in pred:continue
            sources={}
            if new==primary:sources['primary51']=base
            if new==original:sources['recipe4']=v4
            if old_lr[key]['replayed'] and new==pick(old_lr_models[name],obs,original):sources['actual_full_LR14']=old_lr
            for previous in finished:
                if new==finished_hooks[previous][key]:sources[previous]=finished[previous]
            reuse=next(iter(sources),None);check=bool(reuse) and not sentinel
            if reuse and not check:pred[key]={**sources[reuse][key],'replayed':False,'reused_from':reuse}
            else:
                r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name].previous,heads[arm][name],bundles[name].lk_kernel);assert (r['bar'],r['direction'])==(b['bar'],b['direction'])
                if check:
                    known=sources[reuse][key];assert (r['grades'],r['research_horizon'])==(known['grades'],known['group']);sentinel=True
                pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_input_calls=r['lk_input_calls'],unchanged_sentinel=check);print(arm,'full inference',n,'hook',original,primary,'->',new,flush=True)
            traces[key]=dict(input_sha=p['input_sha'],original_hook=original,primary_hook=primary,new_hook=new,reused_from=reuse);save(path,pred);save(folder/'decision_trace.json',traces)
        save(folder/'automatic_predictions.json',pred);finished[arm]=pred;finished_hooks[arm]=hooks
        totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
        for m in meta:
            n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];x=score_case(b,cs);y=score_case(a,cs);v=finished.get('common_reference',base)[key];z=score_case(v,cs)
            for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],common_reference_exact=z['exact'],common_reference_flat=z['correct'],common_reference_group=v['group']==m['group'],vs_common_gain=y['exact'] and not z['exact'],vs_common_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
            for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
            groups[m['group']].update(total=1,correct=a['group']==m['group'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(folder/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print(arm,'automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
