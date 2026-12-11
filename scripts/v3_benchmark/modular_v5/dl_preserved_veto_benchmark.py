"""One assembly factor: frozen masked DL heads may add C, never undo old C."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib
from .audit import read,save
from .contracts import digest
from .research_runtime_v10 import load,VERSION
from .dl_preserved_veto import install,predict
from .dl_feature_scope_benchmark import guard
from .lk_departure_cutoff_benchmark import layers
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'DL旧C保留与补充否决';spec=read(dest/'spec.json');verify_sources(spec);previous=out/'DL直接启动量与旧评级依赖';ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[57,323,135]
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];measurements=read(previous/'context_measurements.json');bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}};summary={}
    for policy in ['no_event','no_old_grades','no_both']:
        folder=dest/policy;models={};installed={}
        for name,b in bundles.items():
            saved=joblib.load(previous/policy/f'{name}.joblib');assert saved['spec_sha']==digest(read(previous/'spec.json'));models[name]=saved['model'];installed[name]=install(b,models[name],policy);b8,b7,b4=layers(b);n8,n7,n4=layers(installed[name]);assert n8.AB_model is b8.AB_model and n7.C_model is b7.C_model and installed[name].clock_head is b.clock_head and n4.pt is b4.pt and n4.stop is b4.stop and all(a is z for a,z in zip(n4.original[1:],b4.original[1:]))
        prior_points=read(previous/policy/'context_reviews.json');prior_pred=read(previous/policy/'automatic_predictions.json');reviews={}
        for key,p in points.items():
            n=key.split('/')[0];name=profiles[n]['profile'];b8,b7,b4=layers(installed[name]);m=measurements[key];q=prior_points[key];raw=str(b4.original[0]['grades']['dl'].predict([m['vector']])[0]);expected='C' if m['old_raw']=='C' else q['new_raw_DL'];assert raw==expected;DL=guard(raw,m['vector'],b4.original[0]['features'],m['boundary_probability']);old_C=m['old_raw']=='C';chosen=p if old_C else q;assert DL==chosen['grades']['dl']
            reviews[key]=dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=chosen['grades'],pt_review=chosen['pt_review'],old_raw_DL=m['old_raw'],masked_raw_DL=q['new_raw_DL'],retained_raw_DL=raw,DL=DL,reused_from='recipe10' if old_C else 'masked_'+policy)
        save(folder/'context_reviews.json',reviews);save(folder/'sealed_branches.json',dict(contexts=len(reviews),new_fits=0,scope='Logical retained-old-C factor; all measurements and DL decisions sealed before score, no confidence thresholds change.'))
        pred_path=folder/'partial_automatic_predictions.json';pred=read(pred_path) if pred_path.exists() else {}
        # Two complete sentinels exercise both old-C retention and new-C veto.
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            old=base[n];pk=f"{n}/{old['bar']}_{old['direction']}";r=reviews[pk];chosen=base[n] if r['reused_from']=='recipe10' else prior_pred[n];assert chosen['grades']==r['grades'];assert m['cluster'] not in layers(bundles[profiles[n]['profile']])[2].original[0]['train_clusters']
            if m['n'] in (35,120):
                actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[profiles[n]['profile']],models[profiles[n]['profile']],policy);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'],actual['research_horizon'])==(old['bar'],old['direction'],old['entry_sha'],chosen['grades'],chosen['group']);a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=actual['grades'],group=actual['research_horizon'],pt_review=actual['pt_review'],replayed=True,semantic_sentinel='preserve_old_C' if m['n']==35 else 'new_C_veto');print('full',policy,n,flush=True)
            else:a={**chosen,'replayed':False,'reused_from':r['reused_from']}
            pred[n]=a;save(pred_path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Reference-clock diagnostic only, not automatic acceptance.'));summary[policy]=dict(automatic=scores['stats'],given=given);print('score',policy,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[57,323,135],scope='No fits or thresholds change. Retain old empirical C, allow only extra C. Does not certify independent accumulation.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
