"""Paired availability control on source-nested current-market A/B rows."""
import argparse
import hashlib
from pathlib import Path
from collections import Counter,defaultdict
import joblib
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from .audit import read,save
from .contracts import Context,digest,score_case
from .lk_partial import FEATURES
from .research_runtime_v7 import load,VERSION
from .lk_ab_partial_runtime import evaluate,pick,predict,candidate_scope,POLICIES
from .lk_c_evidence import evaluate as evaluate_C,should_veto
from .entry_assessment import assess


def score(meta,cells,base,pred):
    stats=defaultdict(Counter);dimensions=defaultdict(Counter);groups=defaultdict(Counter);changes=[]
    for m in meta:
        key=str(m['n']);cs=[c for c in cells if c['n']==m['n']];b=base[key];a=pred[key]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dimensions[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    return dict(stats=stats,dimensions=dimensions,groups=groups,changes=changes,unscored_items=491)


def run(study,source,out):
    dest=out/'LK当前市场AB部分观测对照';spec=read(dest/'spec.json')
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h,path
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[53,313,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];design=read(out/'LK独立C训练父窗对齐/training_designs.json')
    bundles={n:load(study,n) for n in design};heads={};fits={};training={}
    nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');selectors={r['path']:r for r in nested}
    for r in nested:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256']
        assert r['blocked'] not in r['train_clusters']
    for policy in POLICIES:
        folder=dest/policy;heads[policy]={};fits[policy]={};training[policy]={}
        for name,cohorts in design.items():
            allowed=set(bundles[name].previous.previous.original[0]['train_clusters'])
            rows=[r for r in cohorts['all_market'] if r['reference_lk'] in ('A','B') and (policy=='partial15' or r['market_observation']['facts']['local_pullback_present']==1.)]
            for r in rows:
                assert by[r['n']]['split']=='development' and r['cluster'] in allowed
                assert tuple(r['market_observation']['facts'])==FEATURES
                receipt=selectors[r['selector_path']]
                assert receipt['blocked']==r['cluster'] and receipt['outer']==name
                assert set(receipt['train_clusters'])==allowed-{r['cluster']}
                assert digest(Context.freeze(market[str(r['n'])],r['at'],r['side']).dataset)==r['input_sha']
            path=folder/f'{name}.joblib';training[policy][name]=rows
            if path.exists():
                saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=make_pipeline(StandardScaler(),RandomForestClassifier(**spec['forest_parameters'])).fit([list(r['market_observation']['facts'].values()) for r in rows],[r['reference_lk'] for r in rows])
                path.parent.mkdir(parents=True,exist_ok=True)
                joblib.dump(dict(model=head,features=list(FEATURES),target='A_vs_B',policy=policy,train_clusters=sorted(allowed),spec_sha=digest(spec)),path)
            heads[policy][name]=head;fits[policy][name]=dict(rows=len(rows),classes=Counter(r['reference_lk'] for r in rows),masked=sum(not r['market_observation']['facts']['local_pullback_present'] for r in rows),source_nested_rows=len(rows))
        print('fits',policy,fits[policy],flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',training)
    all_choices={}
    for policy in POLICIES:
        choices={}
        for key,p in points.items():
            n=int(key.split('/')[0]);name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in bundles[name].previous.previous.original[0]['train_clusters']
            e=evaluate(p['lk_C_observation'],heads[policy][name],policy);raw=p['lk_candidate']['old_assembly_hook'];new=pick(e,raw);C=evaluate_C(p['lk_C_observation'],bundles[name].C_model);veto=should_veto({'lk':new},C)
            assert veto==p['lk_C_evidence']['applied_to_primary_AB']
            if C['probability_C'] is not None:assert abs(C['probability_C']-p['lk_C_evidence']['probability_C'])<1e-12
            choices[key]=dict(AB=e,raw_hook=raw,primary_AB_hook=p['lk_candidate']['new_assembly_hook'],new_AB_hook=new,C=C,C_veto=veto,same_branch=veto or new==p['lk_candidate']['new_assembly_hook'])
        all_choices[policy]=choices;save(dest/policy/'all_context_choices.json',choices)
    # Both fitted models and all decisions are sealed before new full executions.
    for policy in POLICIES:
        folder=dest/policy;choices=all_choices[policy];path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(a.get('unchanged_sentinel') for a in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            old=base[key];point_key=f"{key}/{old['bar']}_{old['direction']}";c=choices[point_key];check=c['same_branch'] and not sentinel
            if c['same_branch'] and not check:a={**old,'replayed':False,'reused_from':'recipe7_same_AB_or_C_assembly_branch'}
            else:
                name=profiles[key]['profile'];r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name],heads[policy][name],policy)
                assert (r['bar'],r['direction'],r['entry_sha'])==(old['bar'],old['direction'],points[point_key]['input_sha'])
                assert r['lk_AB15_input_calls'][0]['AB']==c['AB']
                assert r['lk_AB15_input_calls'][0]['C']==c['C']
                if check:
                    assert (r['grades'],r['research_horizon'])==(old['grades'],old['group']);sentinel=True
                a=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],entry_sha=r['entry_sha'],replayed=True,unchanged_sentinel=check)
                print('automatic',policy,m['n'],c['primary_AB_hook'],'->',c['new_AB_hook'],'C',c['C_veto'],flush=True)
            pred[key]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);s=score(meta,cells,base,pred);assert [s['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(folder/'automatic_score.json',s);print('score',policy,dict(s['stats']),flush=True)
        # Supplied-clock diagnostics replay only actual changed assembly branches.
        cache=folder/'partial_context_receipts.json';records=read(cache) if cache.exists() else {}
        for key,p in points.items():
            if key in records:continue
            c=choices[key];n=int(key.split('/')[0]);name=profiles[str(n)]['profile']
            if c['same_branch']:r={**p,'reused_from':'recipe7_same_AB_or_C_assembly_branch'}
            else:
                with candidate_scope(heads[policy][name],policy,bundles[name].C_model):r=assess(Context.freeze(market[str(n)],p['at'],p['side']),bundles[name].previous.previous)
                assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);r['reused_from']=None
            r={k:v for k,v in r.items() if k not in ('lk_candidate','lk_C_evidence')};r.update(lk_AB15_evidence=c['AB'],lk_C_evidence={**c['C'],'applied_to_primary_AB':c['C_veto']},lk_AB15_hook=c['new_AB_hook'],recipe='LK_AB15_'+policy)
            records[key]=r;save(cache,records)
        stats=defaultdict(Counter);dims=defaultdict(Counter)
        for m in meta:
            hits=[]
            for cell in [c for c in cells if c['n']==m['n']]:
                p=records[f"{cell['n']}/{cell['at']}_{cell['side']}"];assert p['input_sha']==cell['input_sha'];hit=p['grades'][cell['dim']]==cell['reference'];hits.append(hit);dims[cell['dim']].update(total=1,correct=hit)
            a=pred[str(m['n'])];p=records[f"{m['n']}/{a['bar']}_{a['direction']}"];assert p['grades']==a['grades']
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
        save(folder/'context_receipts.json',dict(records=records,scope='Given-clock diagnostic; no automatic locator acceptance substitution'))
        save(folder/'given_context_score.json',dict(stats=stats,dimensions=dims,unscored_items=491));print('given',policy,dict(stats),flush=True)
    paired=score(meta,cells,read(dest/'complete15/automatic_predictions.json'),read(dest/'partial15/automatic_predictions.json'))
    save(dest/'paired_partial_vs_complete.json',paired);print('paired',dict(paired['stats']),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','out'):parser.add_argument(arg,type=Path)
    run(**vars(parser.parse_args()))
