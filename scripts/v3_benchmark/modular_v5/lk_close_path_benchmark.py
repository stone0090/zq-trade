"""Fixed observation-representation trial before any full-system execution."""
import argparse, hashlib
from pathlib import Path
from collections import Counter, defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read, save
from .contracts import Context, digest
from .lk_close_path import measure, FEATURES, OLD
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .lk_ab_partial_runtime import evaluate as evaluate_AB, pick
from .lk_c_evidence import evaluate as evaluate_C, should_veto


class PreparedHead:
    """Diagnostic adapter: no cached decisions or reference labels enter it."""
    def __init__(self, model, original, observation, measured):
        if model.n_features_in_ != len(FEATURES) or not np.array_equal(model.classes_, original.classes_):
            raise ValueError('Matched named path model required')
        self.model,self.original,self.observation,self.measured=model,original,observation,measured
    @property
    def classes_(self):return self.original.classes_
    def predict_proba(self, X):
        if self.observation is None:raise ValueError('Missing original observation')
        np.testing.assert_array_equal(X,[list(self.observation['facts'].values())])
        if self.measured.status!='measured':return self.original.predict_proba(X)
        values=self.measured.facts['observation']['facts']
        if tuple(values)!=FEATURES:raise ValueError('Named79 schema required')
        return self.model.predict_proba([list(values.values())])


def run(study,source,out):
    dest=out/'LK完整收线曲线单因素';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');by={r['n']:r for r in meta};cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');points=read(Path(ctl['context_receipts']))['records'];oldchoices=read(out/'LK十五事实联合分级/sealed_choices.json')
    design=read(out/'LK独立C训练父窗对齐/training_designs.json');sourceproof=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');nested={r['path']:r for r in sourceproof};oldfit=read(out/'LK头前后中心分级2x2/fit_verification.json')
    for r in sourceproof:assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'] and r['blocked'] not in r['train_clusters']
    bundles={n:load(study,n) for n in design};models={};training={};fits={}
    for name,cohorts in design.items():
        _,_,_,b8,b7,*rest=clock_layers(bundles[name].previous.previous);allowed=set(rest[-1].original[0]['train_clusters']);training[name]=[];models[name]={}
        for row in cohorts['all_market']:
            assert by[row['n']]['split']=='development' and row['cluster'] in allowed
            rec=nested[row['selector_path']];assert rec['outer']==name and rec['blocked']==row['cluster'] and set(rec['train_clusters'])==allowed-{row['cluster']}
            ctx=Context.freeze(market[str(row['n'])],row['at'],row['side']);assert digest(ctx.dataset)==row['input_sha'];result=measure(ctx,row['market_observation']);assert result.status=='measured'
            training[name].append({**row,'path_result':result.__dict__})
        for kind,old in [('AB',b8.AB_model),('C',b7.C_model)]:
            rows=[r for r in training[name] if kind=='C' or r['reference_lk'] in ('A','B')]
            X=np.asarray([list(r['market_observation']['facts'].values()) for r in rows]);Z=np.asarray([list(r['path_result']['facts']['observation']['facts'].values()) for r in rows]);y=[r['target_C'] if kind=='C' else r['reference_lk'] for r in rows]
            proof=oldfit[name+'/'+kind];assert digest(X.tolist())==proof['X15_sha'] and digest(y)==proof['targets_sha']
            path=dest/f'{name}_{kind}79.joblib'
            if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);model=saved['model']
            else:
                model=clone(old).fit(Z,y);joblib.dump(dict(model=model,features=list(FEATURES),train_clusters=sorted(allowed),spec_sha=digest(spec)),path)
            for a,b in zip(model,old):assert a.get_params()==b.get_params()
            np.testing.assert_array_equal(model.classes_,old.classes_)
            for f in ('mean_','var_','scale_'):np.testing.assert_allclose(getattr(model[0],f)[:15],getattr(old[0],f),rtol=1e-12,atol=1e-12)
            models[name][kind]=model;fits[name+'/'+kind]=dict(rows=len(rows),columns=79,classes=Counter(map(str,y)),X15_sha=digest(X.tolist()),X79_sha=digest(Z.tolist()),target_sha=digest(y),old_control='Phase62 original5AB exact trees and original5C matrix/model controls reused under exact X15/target and source/model hash identity',parameters_unchanged=True)
            print('fit path',name,kind,len(rows),flush=True)
    save(dest/'training_designs.json',training);save(dest/'fit_verification.json',fits)
    choices={};runtime={};checks=Counter()
    for key,p in points.items():
        n=key.split('/')[0];name=profiles[n]['profile'];_,_,_,b8,b7,*_=clock_layers(bundles[name].previous.previous);ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];obs=p['lk_AB15_observation'];r=measure(ctx,obs);runtime[key]=r.__dict__
        old=pick(oldchoices[key]['AB'],p['raw_heads']['lk']);old='C' if should_veto({'lk':old},oldchoices[key]['C']) else old;old='不适用' if p['grades']['dl']!='S' else old;assert old==p['grades']['lk'];checks['old_split_exact']+=1
        AB=evaluate_AB(obs,PreparedHead(models[name]['AB'],b8.AB_model,obs,r),'partial15');C=evaluate_C(obs,PreparedHead(models[name]['C'],b7.C_model,obs,r));proposal=pick(AB,p['raw_heads']['lk']);proposal='C' if should_veto({'lk':proposal},C) else proposal;new=proposal if p['grades']['dl']=='S' else '不适用'
        choices[key]=dict(new_LK=new,proposal_before_DL=proposal,same_LK=new==old,AB=AB,C=C,input_sha=p['input_sha'],context_key=ctx.key)
    save(dest/'runtime_observations.json',runtime);save(dest/'sealed_choices.json',choices)
    stats=defaultdict(Counter);changes=[]
    for c in cells:
        if c['dim']!='lk':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";old=points[key]['grades']['lk'];new=choices[key]['new_LK'];m=by[c['n']]
        for scope in ('all',m['split']):stats[scope].update(total=1,old_correct=old==c['reference'],new_correct=new==c['reference'],gain=new==c['reference'] and old!=c['reference'],loss=old==c['reference'] and new!=c['reference'])
        if old!=new:changes.append(dict(n=c['n'],split=m['split'],at=c['at'],side=c['side'],reference=c['reference'],old=old,new=new,old_correct=old==c['reference'],new_correct=new==c['reference']))
    assert stats['all']['total']==128 and stats['all']['old_correct']==75
    go=stats['all']['new_correct']>stats['all']['old_correct'] and all(stats[k]['new_correct']>=stats[k]['old_correct'] for k in ('development','validation'))
    summary=dict(stats=stats,scored_LK_changes=changes,changed_runtime_contexts=[k for k,c in choices.items() if not c['same_LK']],old_split_controls=checks,full_inference_authorized_by_frozen_gate=go,full_inference_performed=False,scope='LK given-reference-clock diagnostic with fixed current DL gate and original compatibility C/S fallback. Not autonomous whole-case acceptance; all50 validation exposed. Runtime contains241 contexts, not241 independent GT cases.')
    save(dest/'diagnostic_score.json',summary)
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('path diagnostic',dict(stats),'full gate',go,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
