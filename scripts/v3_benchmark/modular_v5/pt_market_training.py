"""PT training parent x expanded/numeric pool, inference fixed at recipe14."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .pt_market_input import PTMarketInput
from .pt_grade import KEEP
from .clock_cohort_coverage import clock_layers
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v14 import load

def run(study,source,out,collect_only=False):
    dest=out/'PT当前数值候选训练域2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta={m['n']:m for m in read(study/'manifest.json')};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');points=read(Path(ctl['context_receipts']))['records'];prior=out/'PT训练输入生产者2x2';design=read(prior/'training_designs.json');nested=read(prior/'nested_selector_receipts.json');nestedby={(r['outer'],r['blocked']):r for r in nested};selectors={};producer=PTMarketInput();bundles={n:load(study,n) for n in design};records={};checks=read(dest/'training_controls.json') if (dest/'training_controls.json').exists() else {}
    for r in nested:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'];assert r['blocked'] not in r['train_clusters'];selectors[r['path']]=joblib.load(r['path'])['model']
    for name,oldarms in design.items():
        path=dest/f'training_{name}.json'
        if path.exists():records[name]=read(path);continue
        b4=clock_layers(bundles[name].previous.previous)[-1];allowed=set(b4.pt['train_sources']);rows={m:[] for m in ['legacy_numeric','current_numeric']};count=Counter()
        for parent_mode in ['legacy','current']:
            oldrows=oldarms[parent_mode+'_expanded']
            for old in oldrows:
                n=old['n'];cluster=meta[n]['cluster'];assert meta[n]['split']=='development' and cluster in allowed;receipt=nestedby[name,cluster];assert set(receipt['train_clusters'])==allowed-{cluster};selector=selectors[receipt['path']];at,side=old['key'].split('_');ctx=Context.freeze(market[str(n)],int(at),side);assert digest(ctx.dataset)==old['input_sha'];expanded=producer.produce(ctx,selector,parent_mode,'expanded');assert expanded.status=='measured';np.testing.assert_allclose(expanded.facts['vector'],old['vector'],rtol=1e-12,atol=1e-12);assert list(expanded.spans['parent_hypothesis'])==list(old['spans']['parent_hypothesis']);count[parent_mode+'_expanded_exact']+=1
                numeric=producer.produce(ctx,selector,parent_mode,'numeric');assert numeric.status=='measured','No rows may be silently dropped';assert numeric.spans['parent_hypothesis']==expanded.spans['parent_hypothesis'];assert numeric.facts['vector'][45:]==expanded.facts['vector'][45:];rows[parent_mode+'_numeric'].append(dict(n=n,key=old['key'],y=old['y'],cluster=cluster,input_sha=old['input_sha'],selector_path=receipt['path'],result=plain(dict(status=numeric.status,facts=numeric.facts,spans=numeric.spans)),expanded_vector=old['vector']));count[parent_mode+'_numeric_changed']+=numeric.facts['vector']!=expanded.facts['vector']
        records[name]=rows;checks[name]=count;save(path,rows);print('training collected',name,count,flush=True)
    save(dest/'training_controls.json',checks)
    path=dest/'partial_runtime_inputs.json';runtime=read(path) if path.exists() else {};parity=Counter(read(dest/'runtime_parity_checks.json')) if (dest/'runtime_parity_checks.json').exists() else Counter()
    for key,p in points.items():
        if key in runtime:continue
        n=key.split('/')[0];b4=clock_layers(bundles[profiles[n]['profile']].previous.previous)[-1];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];r=producer.produce(ctx,b4.pt['selector'],'current','numeric')
        if r.status=='measured':
            assert list(r.spans['parent_hypothesis'])==list(p['parent']);oldobj=p.get('PT_object_v9')
            if oldobj and oldobj['status']=='measured':
                assert r.facts['selected_center']==oldobj['facts']['selected_center'];assert r.facts['selected_band']==oldobj['facts']['selected_band'];assert r.facts['selected_coords']==oldobj['facts']['selected_coords'];parity['selected_object_exact']+=1
            if 'prob' in p['pt_review']:
                probability=float(b4.pt['grader'].predict_proba([r.facts['vector']])[0,list(b4.pt['grader'].classes_).index('B')]);assert abs(probability-p['pt_review']['prob'])<1e-10,(key,probability,p['pt_review']['prob']);parity['classifier_probability_exact1e10']+=1
        runtime[key]=plain(dict(input_sha=p['input_sha'],context_key=ctx.key,status=r.status,facts=r.facts,spans=r.spans));save(path,runtime)
        if len(runtime)%40==0:print('runtime inputs',len(runtime),flush=True)
    save(dest/'runtime_inputs.json',runtime);save(dest/'runtime_parity_checks.json',parity);verify_sources(spec)
    if collect_only:return
    # Reuse completed expanded-pool LR fits and their exact-source matrices.
    models={};fits={}
    for name,arms in records.items():
        b4=clock_layers(bundles[name].previous.previous)[-1];old=b4.pt['grader'].model;models[name]={}
        for parent in ['legacy','current']:
            arm=parent+'_expanded';saved=joblib.load(prior/arm/f'{name}.joblib');assert saved['spec_sha']==digest(read(prior/'spec.json'));assert set(saved['train_sources'])==set(b4.pt['train_sources']);models[name][arm]=saved['model']
            arm=parent+'_numeric';rows=arms[arm];X=np.asarray([r['result']['facts']['vector'] for r in rows])[:,KEEP];y=[r['y'] for r in rows];path=dest/f'{name}_{arm}.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(old).fit(X,y);joblib.dump(dict(model=head,columns=list(KEEP),train_sources=sorted(b4.pt['train_sources']),spec_sha=digest(spec),parent_mode=parent,pool='numeric'),path)
            for a,b in zip(head,old):assert a.get_params()==b.get_params()
            np.testing.assert_array_equal(head.classes_,old.classes_);models[name][arm]=head;fits[name+'/'+arm]=dict(rows=len(y),columns=len(KEEP),classes=Counter(y),changed_vectors_vs_expanded=sum(r['result']['facts']['vector']!=r['expanded_vector'] for r in rows),X_sha=digest(X.tolist()),targets_sha=digest(y),source_nested=True)
        print('fits',name,flush=True)
    save(dest/'fit_verification.json',fits);verify_sources(spec)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--collect-only',action='store_true');run(**vars(p.parse_args()))
