"""2x2 nested producer alignment, keeping PT grade model and inference fixed."""
import argparse
from collections import Counter,defaultdict
from dataclasses import replace
from pathlib import Path
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .pt_grade import KEEP,PTPriorHead
from .pt_input_producer import PTInputProducer
from .pt_retained_witness import review
from .research_runtime_v4 import load,predict
from .research_runtime_v3 import context_scope

ARMS={'legacy_legacy':('legacy','legacy'),'legacy_expanded':('legacy','expanded'),
      'current_legacy':('current','legacy'),'current_expanded':('current','expanded')}


def verify_lr(original,repeated):
    for i,fields in [(0,('mean_','var_','scale_')),(1,('coef_','intercept_','classes_'))]:
        for field in fields:
            if field=='classes_':np.testing.assert_array_equal(getattr(original[i],field),getattr(repeated[i],field))
            else:np.testing.assert_allclose(getattr(original[i],field),getattr(repeated[i],field),rtol=1e-12,atol=1e-12)


def run(study,source,out):
    dest=out/'PT训练输入生产者2x2';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={r['n']:r for r in meta};cells=read(study/'full-visits-cells.json')
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');points=read(out/'当前逐维上下文/receipts.json')
    assert points['recipe']==control['variant'];models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    designs=read(out/'PT评级去直接启动特征/training_designs.json');refs=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    previous=read(study/'V5/连续性核验/释放可评与止步/前置断层同窗回放.json')['rows'];cache_keys=[]
    # The accepted parent extension never converts an absent/<6bar old parent
    # into a usable one; reconstruct only cached pair availability, not a replay.
    for r in previous:
        for k in r['values']:
            at,side=k.split('_');p=points['records'][f"{r['n']}/{k}"]['parent']
            if side=='long' and p and min(p[1],int(at)-1)-p[0]>=5:cache_keys.append(f"{r['n']}/{k}")
    cache_keys.sort();producer=PTInputProducer();nested={};matrices={};checks={};contexts={}
    for name,b in models.items():
        allowed=set(b.pt['train_sources']);matrices[name]={arm:[] for arm in ARMS};rows=designs[name]
        for i,row in enumerate(rows):
            n=row['n'];blocked=by[n]['cluster'];assert by[n]['split']=='development' and blocked in allowed
            cache_key=name,blocked
            if cache_key not in nested:
                path=out/'PT评级去直接启动特征'/f'inner-{name}-{blocked[:16]}.joblib';rank=joblib.load(path)
                expected=digest(dict(groups=sorted(allowed-{blocked}),examples=refs,cache_keys=cache_keys,blocked=blocked))
                assert rank['identity']==expected,'Nested producer source scope does not match frozen cache'
                nested[cache_key]=dict(model=rank['model'],path=str(path),identity=expected,
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train_clusters=sorted(allowed-{blocked}),blocked=blocked,outer=name)
            rank=nested[cache_key]['model'];at,side=row['key'].split('_');ctx_key=n,row['key']
            if ctx_key not in contexts:contexts[ctx_key]=Context.freeze(market[str(n)],int(at),side)
            ctx=contexts[ctx_key]
            for arm,(parent_mode,pool_mode) in ARMS.items():
                r=producer.produce(ctx,rank,parent_mode,pool_mode);assert r.status=='measured'
                if arm=='legacy_legacy':np.testing.assert_allclose(r.facts['vector'],row['vector'],rtol=1e-12,atol=1e-12)
                matrices[name][arm].append(dict(n=n,key=row['key'],y=row['y'],input_sha=digest(ctx.dataset),vector=r.facts['vector'],
                    spans=r.spans,selected_center=r.facts['selected_center'],options=r.facts['options'],parent_status=r.facts['parent_status']))
            if (i+1)%30==0:print('design',name,i+1,flush=True)
        original=b.pt['grader'].model;X=np.asarray([r['vector'] for r in matrices[name]['legacy_legacy']])[:,KEEP];y=[r['y'] for r in rows]
        verify_lr(original,clone(original).fit(X,y));checks[name]=dict(legacy66_vectors_exact_to1e12=len(rows),original61_LR_exact=True)
        print('reproduced',name,len(rows),flush=True);save(dest/'partial_training_designs.json',matrices)
    assert len(nested)==60
    save(dest/'training_designs.json',matrices);save(dest/'legacy_reproduction.json',checks)
    save(dest/'nested_selector_receipts.json',[{k:v for k,v in r.items() if k!='model'} for r in nested.values()])
    # Verify that the all-current producer is really the inference producer,
    # using old probabilities and cached parents, not target correctness.
    parity=Counter()
    for key,point in points['records'].items():
        n,k=key.split('/');at,side=k.split('_');b=models[profiles[n]['profile']];ctx=Context.freeze(market[n],int(at),side)
        r=producer.produce(ctx,b.pt['selector'],'current','expanded');parity['contexts']+=1
        if r.status=='measured':
            assert list(r.spans['parent_hypothesis'])==list(point['parent']);parity['parent_equal']+=1
            if 'prob' in point['pt_review']:
                prob=float(b.pt['grader'].predict_proba([r.facts['vector']])[0,list(b.pt['grader'].classes_).index('B')])
                assert abs(prob-point['pt_review']['prob'])<1e-10;parity['probability_equal']+=1
    save(dest/'inference_producer_parity.json',parity);print('inference parity',parity,flush=True)
    fitted={};fit_stats={}
    for arm in ARMS:
        fitted[arm]={};fit_stats[arm]={};folder=dest/arm;folder.mkdir(exist_ok=True)
        for name,b in models.items():
            rows=matrices[name][arm];X=np.asarray([r['vector'] for r in rows])[:,KEEP];y=[r['y'] for r in rows]
            if arm=='legacy_legacy':head=b.pt['grader'].model
            else:head=clone(b.pt['grader'].model).fit(X,y)
            fitted[arm][name]=replace(b,pt={**b.pt,'grader':PTPriorHead(head)})
            old=matrices[name]['legacy_legacy'];fit_stats[arm][name]=dict(cases=len(rows),columns=61,classes=Counter(y),
                rows_with_changed_input=sum(a['vector']!=z['vector'] for a,z in zip(rows,old)),
                changed_parent=sum(a['spans']['parent_hypothesis']!=z['spans']['parent_hypothesis'] for a,z in zip(rows,old)),
                train_correct=int(sum(head.predict(X)==y)))
            if arm!='legacy_legacy':joblib.dump(dict(model=head,train_sources=sorted(b.pt['train_sources']),columns=list(KEEP),spec_sha=digest(spec)),folder/f'{name}.joblib')
        print('fit',arm,fit_stats[arm]['development'],flush=True)
    save(dest/'fit_verification.json',fit_stats);base=read(Path(control['predictions']));completed={};all_reviews={}
    for arm in ARMS:
        folder=dest/arm;given=defaultdict(Counter);given_rows=[];reviews={}
        def get(n,at,side):
            key=f'{n}/{at}_{side}'
            if key not in reviews:
                point=points['records'][key]
                if arm=='legacy_legacy':reviews[key]=dict(grades=point['grades'],trace=point['pt_review'])
                else:
                    name=profiles[str(n)]['profile'];b=fitted[arm][name];assert by[n]['cluster'] not in b.pt['train_sources']
                    ctx=Context.freeze(market[str(n)],at,side)
                    with context_scope(models[name]):g,trace=review(ctx.dataset,at,side,point['pre_pt'],b.pt,b.stop,enabled=True,band_mode='candidate',close_tolerance=0)
                    reviews[key]=dict(grades=g,trace=plain(trace))
            return reviews[key]
        for c in cells:
            if c['dim']!='pt':continue
            n=c['n'];old=points['records'][f"{n}/{c['at']}_{c['side']}"]['grades']['pt'];new=get(n,c['at'],c['side'])['grades']['pt'];truth=c['reference']
            for scope in ('all',by[n]['split']):given[scope].update(total=1,old_correct=old==truth,new_correct=new==truth,gain=new==truth!=old,loss=old==truth!=new)
            given_rows.append(dict(n=n,old=old,new=new,reference=truth))
        save(folder/'given_pt_score.json',dict(stats=given,rows=given_rows));print(arm,'given',dict(given),flush=True)
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
        for m in meta:
            n=m['n'];key=str(n)
            if key in pred:continue
            b=base[key];g=get(n,b['bar'],b['direction'])['grades'];changed=g!=b['grades'];check=arm!='legacy_legacy' and not changed and not sentinel
            match=next((a for a,p in completed.items() if p[key]['grades']==g),None)
            if arm=='legacy_legacy':pred[key]={**b,'replayed':False,'reused_arm':'accepted_control'}
            elif not check and match is not None:pred[key]={**completed[match][key],'replayed':False,'reused_arm':match}
            elif changed or check:
                name=profiles[key]['profile'];r=predict(dict(dataset=market[key],sha256=m['sha']),fitted[arm][name])
                assert (r['bar'],r['direction'],r['grades'])==(b['bar'],b['direction'],g)
                if check:assert r['research_horizon']==b['group'];sentinel=True
                pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=g,group=r['research_horizon'],replayed=True)
            else:pred[key]={**b,'replayed':False}
            save(path,pred)
        save(folder/'automatic_predictions.json',pred);save(folder/'context_reviews.json',reviews);completed[arm]=pred
        stats=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
            if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
        save(folder/'automatic_score.json',dict(stats=stats,changes=changes));print(arm,'automatic',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
