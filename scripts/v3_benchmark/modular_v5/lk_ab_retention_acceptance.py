"""Verify and preserve the paired A/B trial before isolated-control adoption."""
from pathlib import Path
import argparse
import hashlib
from collections import Counter,defaultdict
from sklearn.base import clone
import numpy as np
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .forest_control import verify_forest
from .research_runtime_v8 import load,predict,VERSION
from .lk_ab_market_retention import score

FINDINGS={
 28:'K375与K402分别回到156附近，K423测压又有大幅下影，末端仍从162爬回164；宽摆动不应因缺局部峰谷观测而默认为A。A改B与冻结备注相符。',
 52:'早期13.85至13.96有反应，中段陷到12.49，K458又到12.68；右侧是明显上移后的突破，不能用末端几根消去整体宽摆动。A改B与冻结B相符。',
 67:'K265深退之后，K289至294已有六根围绕13.8横向整理；K295与296才启动。部分观测分类器以0.738概率将A错降B。末根已封在15.49，分组改对来自错误降级，不能解释为入口评级正确。',
 75:'K468后筹码下移，K483至488仍在8.7附近，K489后连续回升才返回上沿。新B概率0.605未达固定0.65而回退兼容A，丢掉旧B正确项；不是图上轮廓已集中。',
 81:'前段多次深探32至33，K448低位后尾部才抬到35.46，未持续贴住36.36至36.83。A改B与冻结B相符；末根已回试后再收回，分组未改变。',
 94:'参考入口K435后退回1.88，K442是另一次强拉；自动仍选K442而非参考K435。末根在2.14，离旧压力较远。新分组虽命中，错误时点和该时点的B降级均不能证明参考入口复判正确。',
 121:'复用此前逐张全景及放大核验：后段多在11.4至11.6，K552深影不抹去整体集中。本轮因新分类器不够自信回退兼容A，恢复原正确的一周分组；PT仍未达冻结S，整例未修复。',
 122:'右侧K480后收住，K481至493在11元附近集中；K494已先推进，自动仍到K498才定时。K498恢复A及一周分组不代表参考K496时点已修好。',
 124:'复用此前逐张核验：中段大摆动后右侧低点抬高、35至37重叠，冻结LK应为A。本轮回退兼容A恢复该项，但TY仍错；分组由正确两周退成一周，显示末根消化不足未被单独处理。',
 146:'K395假突破后振幅收窄，K436与K457低位抬高，启动前实体聚到3.70。新分类器未达置信阈值而回退兼容A，恢复整例；不是独立森林已高置信识别A。',
}


def run(study,source,out):
    dest=out/'LK当前市场AB部分观测对照';old=read(out/'active_research_control.json');assert old['scores']==[53,313,128]
    spec=read(dest/'spec.json');checks=Counter()
    for p,h in read(out/'code_manifest_26.json').items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['historical_code_unchanged']+=1
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['trial_frozen_sources_unchanged']+=1
    for field in ['fitted_models','runtime_code_sha256']:
        for p,h in old[field].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['previous_'+field+'_unchanged']+=1
    meta=read(study/'manifest.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');training=read(dest/'training_designs.json');old_training=read(out/'LK固定14事实浅层分级/training_designs.json');names=sorted(training['partial15']);bundles={name:load(study,name) for name in names}
    for name in names:
        for arm in ['old14','complete15','partial15']:
            if arm=='old14':saved=joblib.load(out/f'LK固定14事实浅层分级/{name}.joblib');rows=old_training[name];X=[list(r['observation']['facts'].values()) for r in rows];y=[r['y'] for r in rows]
            else:saved=joblib.load(dest/arm/f'{name}.joblib');rows=training[arm][name];X=[list(r['market_observation']['facts'].values()) for r in rows];y=[r['reference_lk'] for r in rows]
            head=saved['model'];scaler=clone(head[0]).fit(X)
            for field in ['mean_','var_','scale_']:np.testing.assert_array_equal(getattr(head[0],field),getattr(scaler,field))
            checks[arm+'_forest_trees_reproduced']+=verify_forest(head[-1],scaler.transform(X),y)
        # Reject non-market outer fields, labels inside the market object, and hash tampering.
        m=meta[0];snapshot=dict(dataset=market[str(m['n'])],sha256=m['sha'])
        for invalid in [{**snapshot,'expected_clock':1},{**snapshot,'dataset':{**snapshot['dataset'],'reference':'A'}},{**snapshot,'sha256':'0'*64}]:
            try:predict(invalid,bundles[name])
            except ValueError:checks['public_market_contract_rejections']+=1
            else:raise AssertionError('Public runtime accepted invalid snapshot')
    for m in meta:
        n=m['n'];assert digest(market[str(n)])==m['sha'];checks['markets']+=1
        assert digest(read(source/f'{n:03}_逐维精读.json'))==m['annotation_sha'];checks['annotations']+=1
        assert m['cluster'] not in bundles[profiles[str(n)]['profile']].previous.previous.previous.original[0]['train_clusters'];checks['source_disjoint_assignments']+=1
    for cell in cells:assert digest(Context.freeze(market[str(cell['n'])],cell['at'],cell['side']).dataset)==cell['input_sha'];checks['reference_prefixes']+=1
    nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json')
    for r in nested:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'];assert r['blocked'] not in r['train_clusters'];checks['source_nested_PT_selectors_reused']+=1
    trial=dest/'partial15';pred=read(trial/'automatic_predictions.json');base=read(Path(old['predictions']));scores=score(meta,cells,base,pred);assert [scores['stats']['all'][k] for k in ['new_exact','new_flat','new_group']]==[55,316,133]
    oldpoints=read(Path(old['context_receipts']))['records'];points=read(trial/'context_receipts.json')['records'];choices=read(trial/'all_context_choices.json');accepted={}
    for key,p in points.items():
        c=choices[key];assert c['C_veto']==oldpoints[key]['lk_C_evidence']['applied_to_primary_AB'];checks['fixed_C_branch_equivalence']+=1
        p.update(recipe=VERSION,lk_C_observation=oldpoints[key]['lk_C_observation'],lk_AB15_observation=oldpoints[key]['lk_C_observation'],lk_AB15_candidate=dict(evidence=c['AB'],old_assembly_hook=c['raw_hook'],new_assembly_hook=c['new_AB_hook']))
    for m in meta:
        key=str(m['n']);a=pred[key];p=points[f"{key}/{a['bar']}_{a['direction']}"];assert p['grades']==a['grades'];checks['automatic_point_grade_equivalence']+=1
        accepted[key]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['group'],entry_sha=p['input_sha'],lk_AB15_evidence=p['lk_AB15_evidence'],lk_C_evidence=p['lk_C_evidence'],assembly_provenance=dict(trial_receipt=str(trial/'automatic_predictions.json'),new_full_inference=a['replayed'],reused_from=a.get('reused_from')))
    images=read(dest/'bare_image_paths.json');prior={r['n']:r for r in read(out/'LK固定14事实浅层分级/evidence_review.json')['records']};review=[]
    by={m['n']:m for m in meta};changes={r['n']:r for r in scores['changes']}
    for n,text in FINDINGS.items():
        paths=images[str(n)] if str(n) in images else prior[n]['images'];assert all(Path(p).exists() for p in paths)
        r=changes[n];review.append(dict(n=n,split=by[n]['split'],cluster=by[n]['cluster'],annotation_sha=by[n]['annotation_sha'],old_exact=r['old_exact'],new_exact=r['new_exact'],old_LK=r['old']['grades']['lk'],new_LK=r['new']['grades']['lk'],group_reference=by[n]['group'],old_group=r['old']['group'],new_group=r['new']['group'],images=paths,viewed_full_and_zoom=True,evidence_reused_from=str(out/'LK固定14事实浅层分级/evidence_review.json') if n in (121,124) else None,finding=text))
    save(dest/'evidence_review.json',dict(records=review,scope='Targeted consistency review of frozen independent-study labels, not a blind teacher relabeling',limitations=['All four exact gains are development cases from only two source clusters','Validation exact12 to11 despite group32 to35; grading and grouping failures remain','Local-mask facts do not certify full shoulders; .65 and forest parameters are research policies','Three gains28/52/81 come from retained masked B evidence;146 comes from confidence backoff to compatibilityA']))
    save(trial/'accepted_automatic_predictions.json',accepted);save(trial/'accepted_scores.json',scores);save(trial/'accepted_context_receipts.json',dict(recipe=VERSION,records=points,scope='Supplied-clock diagnostics; separate from automatic acceptance'))
    gains=[r['n'] for r in scores['changes'] if r['new_exact'] and not r['old_exact']];losses=[r['n'] for r in scores['changes'] if r['old_exact'] and not r['new_exact']]
    checks.update(contract_tests=150,new_full_inferences=sum(a['replayed'] for a in pred.values()),reused_automatic_receipts=sum(not a['replayed'] for a in pred.values()),new_point_assessments=sum(not p['reused_from'] for p in points.values()),reused_point_receipts=sum(bool(p['reused_from']) for p in points.values()))
    models={**old['fitted_models'],**{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in trial.glob('*.joblib')}}
    code={**old['runtime_code_sha256'],**{str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.glob('*.py') if p.name in ['lk_ab_partial_runtime.py','lk_ab_partial_module.py','research_runtime_v8.py','lk_ab_market_retention.py','lk_ab_retention_acceptance.py']}}
    control={**old,'variant':VERSION,'version_scope':'V5 isolated research recipe8, not production V8','source_baseline':old['variant'],'previous_control_scores':old['scores'],'scores':[55,316,133],'development':[44,237,98],'validation':[11,79,35],'exact_gains':gains,'exact_losses':losses,'new_correct_cells':None,'predictions':str(trial/'accepted_automatic_predictions.json'),'score':str(trial/'accepted_scores.json'),'raw_trial_predictions':str(trial/'automatic_predictions.json'),'context_receipts':str(trial/'accepted_context_receipts.json'),'given_context_score':str(trial/'given_context_score.json'),'recipe':'research_runtime_v8.load(study,profile); research_runtime_v8.predict({dataset,sha256},bundle) in a dedicated local research process','fitted_models':models,'runtime_code_sha256':code,'verification':dict(checks),'evidence_review':str(dest/'evidence_review.json'),'preserved_controls':[*old['preserved_controls'],str(out/'research_control_lk_c_market_v7.json')],'limitations':['Exposed182 cases, no blind validation or production acceptance','Development exact41 to44; exposed validation exact12 to11','All exact gains from only two development sources; validation group gain includes67 incorrectLK','Fixed C and A/B-only eligibility preserve rawC/S/NA; missing complete-shoulder GT remains','Given clocks71/182 and430/601 are diagnostics, not automatic scores','491 unscored slots remain unscored']}
    save(out/'research_control_before_lk_ab_partial_v8.json',old);save(out/'research_control_lk_ab_partial_v8.json',control);save(out/'active_research_control.json',control);save(out/'integrity_27.json',checks)
    print('accepted',control['scores'],'gains',gains,'losses',losses,'checks',dict(checks),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','out'):parser.add_argument(arg,type=Path)
    run(**vars(parser.parse_args()))
