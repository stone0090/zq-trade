"""Current recipe14 wide-parent/body-gate factorial with completed-cache reuse."""
import argparse,hashlib
from collections import Counter,defaultdict
from pathlib import Path
from dataclasses import asdict
from unittest.mock import patch
import joblib,numpy as np
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .research_runtime_v4 import load as old_load
from .parent_pt_reactions import select as accepted_select
from .parent_wide_seed import select as body_select
from .parent_body_gate import continue_without_body
from .parent_shared_runtime import SharedParents,point,predict,raw_select
from .lk_ab_market_retention import score
from . import dl_same_band_bridge as bridge
from .lk_partial import observe as observe_LK

ARMS=('body','no_body')


def run(study,source,out):
    dest=out/'父窗启动实体门槛2x1';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records']
    names=sorted({p['profile'] for p in profiles.values()});bundles={name:load(study,name) for name in names}
    selectors={name:clock_layers(b.previous.previous)[-1].pt['selector'] for name,b in bundles.items()}
    oldcache=read(out/'父窗外沿价位种子回退/selection_receipts.json');oldspec=read(out/'父窗外沿价位种子回退/spec.json')
    for path,sha in oldspec['code_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    for name in names:
        previous=old_load(study,name).pt['selector'];current=selectors[name]
        assert previous.get_params()==current.get_params()
        for a,b in zip(previous.estimators_,current.estimators_):
            for f in ('feature','threshold','value','children_left','children_right'):np.testing.assert_array_equal(getattr(a.tree_,f),getattr(b.tree_,f))
    requests={}
    def add(n,at,side):
        ctx=Context.freeze(market[str(n)],at,side);name=profiles[str(n)]['profile'];key=f'{name}/{digest(ctx.dataset)}/{side}'
        requests[key]=dict(n=n,at=at,side=side,profile=name,snapshot=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)))
    for key,p in points.items():
        n=int(key.split('/')[0])
        for side in ('long','short'):add(n,p['at'],side)
    for m in meta:
        for side in ('long','short'):add(m['n'],len(market[str(m['n'])]['bars'])-1,side)
    path=dest/'partial_parent_decisions.json';saved=read(path) if path.exists() else dict(spec_sha=digest(spec),records={})
    assert saved['spec_sha'] in [digest(spec),*spec.get('prior_parent_spec_digests',[])];decisions=saved['records'];checks=Counter()
    for key,q in requests.items():
        if key in decisions:continue
        snap=q['snapshot'];side=q['side'];selector=selectors[q['profile']]
        assert by[q['n']]['cluster'] not in clock_layers(bundles[q['profile']].previous.previous)[-1].pt['train_sources']
        raw=raw_select(snap,side);accepted,trace=accepted_select(snap,side,raw,selector)
        if key in oldcache:
            bt=oldcache[key];assert bt['base']==accepted['main'];origin='completed_old_policy_trace'
        else:_,bt=body_select(snap,side,accepted,trace,selector);origin='new_market_context'
        body={**accepted,'main':bt['chosen']};no_body,nt=continue_without_body(snap,side,accepted,trace,selector,bt)
        assert body.get('rear')==no_body.get('rear')==raw.get('rear')
        decisions[key]=plain(dict(n=q['n'],at=q['at'],side=side,profile=q['profile'],input_sha=snap['sha256'],raw=raw,accepted=accepted,accepted_trace=trace,body=dict(structure=body,trace=bt,origin=origin),no_body=dict(structure=no_body,trace=nt)))
        save(path,saved)
        if len(decisions)%100==0:print('parents',len(decisions),'/',len(requests),flush=True)
    for key,q in requests.items():
        r=decisions[key];checks[r['body']['origin']]+=1
        checks['body_parent_changes']+=r['body']['structure']!=r['accepted']
        checks['no_body_parent_changes']+=r['no_body']['structure']!=r['accepted']
        checks['between_arm_parent_changes']+=r['body']['structure']!=r['no_body']['structure']
    for key,p in points.items():
        name=profiles[key.split('/')[0]]['profile'];d=decisions[f"{name}/{p['input_sha']}/{p['side']}"]
        assert (d['accepted']['main'],d['accepted']['rear'])==(p['parent'],p['rear']);checks['canonical_accepted_parent_exact']+=1
    # Seven representative historical decisions are fresh fact controls, not full replays.
    sentinels=[]
    for n in (26,36,52,56,96,136,166):
        a=base[str(n)];name=profiles[str(n)]['profile'];key=f"{name}/{a['entry_sha']}/{a['direction']}";r=decisions[key];q=requests[key]
        actual,trace=body_select(q['snapshot'],q['side'],r['accepted'],r['accepted_trace'],selectors[name])
        assert actual==r['body']['structure'] and trace==r['body']['trace'];sentinels.append(n)
    save(dest/'parent_decisions.json',saved);save(dest/'parent_controls.json',dict(stats=checks,fresh_old_policy_sentinels=sentinels,selector_original_tree_identity_profiles=5,
        historical_pin_limit='Original old-policy spec did not record model-asset hashes. Reuse checks exact market SHA, unchanged policy source hashes, same current/frozen V4 selector tree values and accepted parent, plus fresh seven complete trace controls.'))
    print('parent controls',dict(checks),flush=True)
    lookups={name:{} for name in names}
    for r in decisions.values():lookups[r['profile']][r['input_sha'],r['side']]=r
    shared={arm:{name:SharedParents(selectors[name],lookups[name],arm) for name in names} for arm in ARMS}
    # Verify accepted factory binding on actual current module measurements before scoring.
    controls=[]
    for n in (52,96,54):
        a=base[str(n)];name=profiles[str(n)]['profile'];p=points[f"{n}/{a['bar']}_{a['direction']}"];state=SharedParents(selectors[name])
        r,f=point(market[str(n)],a['bar'],a['direction'],bundles[name],state)
        assert (r['input_sha'],r['parent'],r['rear'],r['grades'],r['pt_review'])==(p['input_sha'],p['parent'],p['rear'],p['grades'],p['pt_review'])
        assert plain(r['lk_AB15_observation'])==p['lk_AB15_observation']
        controls.append(dict(n=n,input_sha=r['input_sha'],actual_six_grades_and_trace_exact=True,LK_observation_exact=True))
    save(dest/'runtime_binding_controls.json',controls)
    known=[('recipe14',points)];knownpred={};cells=read(study/'full-visits-cells.json');summary={}
    def signature(n,arm):
        ds=market[str(n)];a=base[str(n)];name=profiles[str(n)]['profile'];req={(a['bar'],a['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')};rows=[]
        for at,side in sorted(req):
            ctx=Context.freeze(ds,at,side);r=lookups[name][digest(ctx.dataset),side];rows.append([at,side,r['accepted'] if arm=='accepted' else r[arm]['structure']])
        return digest(rows)
    for m in meta:knownpred[str(m['n']),signature(m['n'],'accepted')]=('recipe14',base[str(m['n'])])
    for arm in ARMS:
        folder=dest/arm;path=folder/'partial_contexts.json';reviews=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in reviews:continue
            n=key.split('/')[0];name=profiles[n]['profile'];d=lookups[name][p['input_sha'],p['side']];chosen=d[arm]['structure'];same=next(((origin,ps[key]) for origin,ps in known if (ps[key]['parent'],ps[key]['rear'])==(chosen['main'],chosen['rear'])),None)
            if same:r={**same[1],'reused_from':same[0],'parent_policy':arm}
            else:
                state=shared[arm][name];captured=[];original=bridge.produce
                def capture(ctx,selector):
                    observation=original(ctx,selector);captured.append(asdict(observation));return observation
                with patch.object(bridge,'produce',capture):r,f=point(market[n],p['at'],p['side'],bundles[name],state)
                assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],chosen['main'],chosen['rear'])
                assert captured and len(captured)==1
                r['DL_bridge_qualification']=captured[0];r['reused_from']=None
                obs=r['lk_AB15_observation']
                if obs is not None:
                    assert obs['span'][0]==chosen['main'][0] and obs['span'][1]<=chosen['main'][1]
                assert all(c['main']==chosen['main'] for c in state.calls if (c['input_sha'],c['side'])==(p['input_sha'],p['side']))
                print('point',arm,key,p['parent'],'->',r['parent'],flush=True)
            reviews[key]=plain(r);save(path,reviews)
        save(folder/'context_receipts.json',dict(records=reviews,scope='Supplied-clock actual assembly under one shared market parent policy. Not automatic locator acceptance.'))
        path=folder/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values());reusechecks=[]
        for m in meta:
            n=str(m['n']);sig=signature(m['n'],arm);old=base[n];pointkey=f"{n}/{old['bar']}_{old['direction']}";grades=reviews[pointkey]['grades']
            if n in pred:knownpred[n,sig]=(arm,pred[n]);continue
            same=knownpred.get((n,sig));check=same is not None and not sentinel
            if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                name=profiles[n]['profile'];state=shared[arm][name];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],state)
                assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
                if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=grades,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check)
                print('full',arm,n,flush=True)
            assert a['grades']==grades
            pred[n]=a;knownpred[n,sig]=(arm,a);save(path,pred);reusechecks.append(dict(n=int(n),three_request_parent_signature=sig,reused_from=a.get('reused_from'),unchanged_sentinel=check))
        save(folder/'automatic_predictions.json',pred);save(folder/'reuse_checks.json',reusechecks);result=score(meta,cells,base,pred);save(folder/'automatic_score.json',result)
        given=defaultdict(Counter)
        for m in meta:
            hits=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cells if c['n']==m['n']]
            for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given));summary[arm]=dict(automatic=result['stats'],given=given);known.append((arm,reviews));print('score',arm,result['stats'],flush=True)
    save(dest/'summary.json',dict(control=[62,330,135],arms=summary,unscored_items=491,scope='Current14 heads unchanged. Body vs no-body wide-parent policy differs by one literal predicate; comparison to main14 also includes the previously rejected wide-parent fallback.'))
    verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
