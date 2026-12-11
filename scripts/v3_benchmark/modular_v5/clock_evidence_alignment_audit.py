"""Bind cached clock facts/targets to exact closed objects, without refitting."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from copy import deepcopy
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_count_fit import sha
from .clock_body_sum import assess as body_assess
from .clock_reaction_price_tie import assess as price_assess
from . import research_runtime_v14
from v3_event_locator import proposals

DEST='入口证据对象审计与三根实体单因素'


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'audit_spec.json');spec_sha=digest(spec)
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    meta=read(study/'manifest.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');rows=read(out/'入口连续外收单特征/training_designs.json');verified=read(out/'入口几何反应价距离_单位化并列/training_designs.json');choices=read(out/'当前定位覆盖与排序复核/sealed_market_choices.json');old_audit=read(out/'当前定位覆盖与排序复核/audit.json');wrong={r['n']:r for r in old_audit['wrong_cases']};case_data={};role_stats=defaultdict(Counter);error_stats=defaultdict(Counter);details=[];counts=Counter()
    for m in meta:
        n=m['n'];ds=market[str(n)];assert digest(ds)==m['sha'];last=len(ds['bars'])-1
        raw=read(out/f'入口启动前原父窗长度/market_facts/{n:03}.json');aug=read(out/f'入口几何反应价距离_单位化并列/market_facts/{n:03}.json')
        assert raw['market_sha']==aug['market_sha']==m['sha'] and raw['coords']==aug['coords']==choices[str(n)]['coords']
        X=np.asarray(raw['original16']);assert X.shape==(len(raw['coords']),16) and np.isfinite(X).all()
        fresh_coords,fresh_X=proposals(ds);assert [list(c) for c in fresh_coords]==raw['coords'];np.testing.assert_array_equal(fresh_X,X)
        observations=[];extra=[]
        for coord,r,p in zip(raw['coords'],raw['observations'],aug['observations']):
            at,side=coord[:2];ctx=Context.freeze(ds,at,side)
            assert (r['at'],r['side'])==(p['at'],p['side'])==(at,side)
            assert p['context_key']==ctx.key
            assert r['facts']['measurement_cutoff']==at-1 and r['facts']['input_sha']==digest(Context.freeze(ds,at-1,side).dataset)
            assert r['spans']['parent']==p['spans'].get('parent')
            parent=p['spans'].get('parent')
            if parent is not None:assert 0<=parent[0]<=parent[1]<at
            if p['status']=='measured':
                assert parent is not None and p['facts']['candidate_at']==at and p['facts']['measurement_cutoff']==parent[1]
                assert all(parent[0]<=v<=parent[1] for v in p['facts']['selected_pivots'])
                assert p['spans']['normalization']==[at-40,at-1]
            else:assert p['facts']['value'] is None
            b=body_assess(ctx);observations.append(dict(at=at,side=side,input_sha=digest(ctx.dataset),context_key=ctx.key,facts=b.facts,spans=b.spans));extra.append(p['facts']['value']);counts['exact_closed_candidate_contexts']+=1
        save(dest/f'market_facts/{n:03}.json',dict(spec_sha=spec_sha,market_sha=m['sha'],coords=raw['coords'],original16_sha=digest(X.tolist()),old_price_fact_file=str(out/f'入口几何反应价距离_单位化并列/market_facts/{n:03}.json'),old_price_fact_sha=sha(out/f'入口几何反应价距离_单位化并列/market_facts/{n:03}.json'),body_feature='last_three_signed_net_bodies_in_prior40_range_units_v1',observations=observations))
        Z=np.c_[X,[np.nan if v is None else v for v in extra]];case_data[n]=(raw['coords'],X,Z)
        cs=[c for c in cells if c['n']==n];refs=sorted(set((c['at'],c['side']) for c in cs));dl=next(c for c in cs if c['dim']=='dl');role=dl['reference']+('_final' if dl['at']==last else '_historical');role_stats[m['split']][role]+=1
        if n in wrong:
            error_stats[m['split']][wrong[n]['reason']]+=1
            if wrong[n]['reason']=='candidate_present_but_ranked_elsewhere':error_stats[m['split']][role]+=1
        if m['split']=='development' and n in wrong and wrong[n]['reason']=='candidate_present_but_ranked_elsewhere':
            doc=read(source/f'{n:03}_逐维精读.json');assert digest(doc)==m['annotation_sha'];selected=choices[str(n)]['selected'];target=list(refs[0]);witness={}
            for tag,key in [('selected',selected),('target',target)]:
                i=next(i for i,c in enumerate(raw['coords']) if c[:2]==key);witness[tag]=dict(coord=key,source_final_cutoff=ds['cutoff'],closed_input_sha=observations[i]['input_sha'],context_key=observations[i]['context_key'],raw_parent=raw['observations'][i]['spans']['parent'],price=aug['observations'][i],body=observations[i],original16=X[i].tolist())
            details.append(dict(n=n,cluster=m['cluster'],role=role,target_rank=wrong[n]['target_rank'],annotation_sha=m['annotation_sha'],notes={k:doc[k] for k in ('dl_note','pt_note','dn_note','verdict')},witness=witness))
        print('clock evidence context',n,len(raw['coords']),flush=True)
    fits={}
    for name,rs in rows.items():
        allowed=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters']);xx=[];zz=[];y=[];w=[];roles=Counter();role_mass=Counter();targetrecords=[]
        for row in rs:
            n=row['n'];m=next(m for m in meta if m['n']==n);coords,X,Z=case_data[n]
            assert m['split']=='development' and row['source']==m['cluster'] and m['cluster'] in allowed and row['input_sha']==m['sha'] and coords==row['coords'] and sum(row['targets'])==1
            i=row['targets'].index(True);dl=next(c for c in cells if c['n']==n and c['dim']=='dl');assert coords[i][:2]==[dl['at'],dl['side']]
            target=[coords[j][:2] for j,t in enumerate(row['targets']) if t][0];last=len(market[str(n)]['bars'])-1;role=dl['reference']+('_final' if target[0]==last else '_historical');roles[role]+=1
            weights=np.asarray(row['weights']);np.testing.assert_allclose([weights[i],weights[np.arange(len(weights))!=i].sum()],[1.,1.],rtol=1e-12,atol=1e-12);role_mass[role]+=float(weights.sum())
            xx.extend(X);zz.extend(Z);y.extend(row['targets']);w.extend(row['weights']);targetrecords.append(dict(n=n,source=m['cluster'],role=role,target=target,positive_mass=float(weights[i]),other_retrieval_mass=float(weights.sum()-weights[i])))
        old=verified[name];stable=lambda A:[[None if np.isnan(v) else float(v) for v in r] for r in A]
        assert ([r['n'] for r in rs],digest(np.asarray(xx).tolist()),digest(stable(zz)),digest(y),digest(w))==(old['original_training_order'],old['old16_sha'],old['new17_sha'],old['targets_sha'],old['sample_weights_sha'])
        fits[name]=dict(cases=len(rs),rows=len(y),roles=roles,role_mass=role_mass,targets=targetrecords,all_original_X16_X17_targets_weights_order_SHA_exact=True,scope='Unselected rows are non-target retrieval examples for this annotated observation, not independently proven invalid trades. No relabeling from merely being unselected.')
    # One controlled actual-market collision; no classifier fitting or execution.
    ds=market['18'];at=458;changed=deepcopy(ds);prev=changed['bars'][at-1];old_open=prev['Open'];prev['Open']=(prev['Open']+prev['Close'])/2;assert prev['Low']<=prev['Open']<=prev['High'];coord,X=proposals(ds);other,Y=proposals(changed);i=next(i for i,c in enumerate(coord) if c[:2]==(at,'long'));assert coord==other;np.testing.assert_array_equal(X[i],Y[i]);a=price_assess(Context.freeze(ds,at,'long'));b=price_assess(Context.freeze(changed,at,'long'));assert a.facts==b.facts and a.spans==b.spans
    first=body_assess(Context.freeze(ds,at,'long'));second=body_assess(Context.freeze(changed,at,'long'));assert first.facts['value']!=second.facts['value']
    save(dest/'body_representation_gap.json',dict(n=18,at=at,side='long',old_market_sha=digest(ds),changed_market_sha=digest(changed),changed_field=f'bars[{at-1}].Open',old_open=old_open,new_open=prev['Open'],candidate_old16_bit_exact=True,candidate_old17_price_facts_exact=True,old_body_fact=first.facts,new_body_fact=second.facts,scope='Synthetic valid-OHLC perturbation of frozen copy only, no GT changes. Proves one-candidate17 input cannot fully represent last3 bodies. Not full-pool invariance, launch certification, causal importance or accuracy improvement.'))
    assert counts['exact_closed_candidate_contexts']==15001
    save(dest/'alignment_audit.json',dict(counts=counts,roles=role_stats,errors=error_stats,development_rank_error_records=details,profile_training=fits,scope='Closed candidate clock facts and original training target/source/mass identity verified. Original16 intentionally includes final-cutoff retrieval metadata and up-to3 later-bar retrieval evidence, all inside frozen input; they are not claimed to be entry-time-only predictors. Reference clocks/notes are audit-only, not runtime fields. No new grades or negative labels. All50 validation exposed; five multiple-clock cases kept.'))
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('clock evidence complete',dict(counts),'roles',dict(role_stats),'errors',dict(error_stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
