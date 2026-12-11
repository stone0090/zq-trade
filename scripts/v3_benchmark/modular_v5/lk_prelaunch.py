"""Single-factor replay: LK facts stop before the detected first launch."""
import argparse
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys
from unittest.mock import patch
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import digest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
from v5_witness_market_replay import infer
import v5_joint_replay as joint


class FixedGrade:
    def __init__(self,grade):self.grade=grade
    def predict(self,values):return [self.grade]


def pick(model,observed,old):
    if old not in ('A','B') or not observed or model is None:return old
    prob=model.predict_proba([list(observed['facts'].values())])[0];i=int(np.argmax(prob))
    return str(model.classes_[i]) if prob[i]>=.65 else old


def bundles(trial):
    result={}
    for p in (trial/'前置修正组合回放').glob('*.joblib'):
        n=p.stem
        original=(joblib.load(p),joblib.load(trial/f'DL九十根单路回放/{n}.joblib'),
            joblib.load(trial/f'整理中断与承接/原始行情分档回放/{n}.joblib'),
            joblib.load(trial/f'动能实体与回吐/{n}.joblib')['joint'])
        stop={k:joblib.load(trial/f'释放可评与止步/{n}-{k}.joblib') for k in ('facts','with_contour')}
        result[n]=(original,stop,joblib.load(trial/f'父结构独立退离与前置否决/{n}-折外选价及分级.joblib'))
    return result


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'LK首次启动前截止'
    if not (dest/'spec.json').exists():raise ValueError('Freeze spec first')
    spec=spec_from_file_location('frozen_lk_measure',trial/'LK同父窗末次回撤/lk.py')
    old_lk=module_from_spec(spec);spec.loader.exec_module(old_lk)
    def measure(bars,side,span,at):
        prefix=bars[:at+1]
        launch=len(prefix)-int(measure_entry(prefix,side)['proposal_bars'])
        if not span:return None
        return old_lk.measure(prefix,side,[span[0],min(span[1],launch-1)],at)
    data=read(source/'读图行情.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    profiles=read(study/'learned-events.json');models=bundles(trial)
    cells=read(study/'full-visits-cells.json');points=defaultdict(list)
    for c in cells:points[c['n'],c['at'],c['side']].append(c)
    baseline=read(trial/'父结构独立退离与前置否决/单路全库行情推理.json')
    prior_lk=read(trial/'LK同父窗末次回撤/自动入口结果.json')
    given={r['n']:r['values'] for r in read(trial/'父结构独立退离与前置否决/单路及给定入口计分.json')['details']}
    original_samples={r['n']:r for r in read(trial/'LK同父窗末次回撤/窗口与右肩诊断.json')['cases']}
    samples=[]
    for ref in read(trial/'开发父窗监督.json'):
        n,at,side=[ref[k] for k in ('n','at','side')];cs=[c for c in points[n,at,side] if c['dim']=='lk']
        if not cs:continue
        c,=cs;ds=data[str(n)];bars=ds['bars'][:at+1]
        assert by[n]['split']=='development' and digest({**ds,'bars':bars,'cutoff':bars[-1]['time']})==ref['sha']==c['input_sha']
        span=[ref['start'],ref['end']]
        assert old_lk.measure(bars,side,span,at)==original_samples[n]['known']
        observed=measure(bars,side,span,at)
        assert observed==measure(ds['bars'],side,span,at)
        samples.append((n,at,side,observed,c['reference']))
    assert len(samples)==len(original_samples)==81
    heads={};fits={}
    for name,(original,_,_) in models.items():
        allowed=set(original[0]['train_clusters'])
        train=[(n,o,y) for n,_,_,o,y in samples if o and y in ('A','B') and by[n]['cluster'] in allowed]
        classes=Counter(y for _,_,y in train)
        fits[name]=dict(n=len(train),classes=classes,clusters=len({by[n]['cluster'] for n,_,_ in train}))
        if min(classes.get(k,0) for k in ('A','B'))<2:heads[name]=None;continue
        head=make_pipeline(StandardScaler(),LogisticRegression(C=.35,max_iter=1000))
        head.fit([list(o['facts'].values()) for _,o,_ in train],[y for _,_,y in train]);heads[name]=head
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(read(dest/'spec.json'))),dest/f'{name}.joblib')
    pure_features=joint.case_features;pure_score=joint.score_entry;memo={};windows={}
    def observed(ds,at,side):
        bars=ds['bars'][:at+1];pref={**ds,'bars':bars,'cutoff':bars[-1]['time']};key=(digest(pref),side)
        if key not in memo:
            parent=runtime.select_structure(dict(dataset=pref,sha256=key[0]),side)['main']
            memo[key]=measure(bars,side,parent,at)
            launch=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
            windows['/'.join(key)]=dict(parent=parent,launch=launch,confirmation=at,
                old=old_lk.measure(bars,side,parent,at),new=memo[key])
            assert memo[key]==measure(ds['bars'],side,parent,at)
        return memo[key]
    local=[]
    for n,at,side,obs,y in samples:
        name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in models[name][0][0]['train_clusters']
        old=given[n][f'{at}_{side}']['lk']
        local.append(dict(n=n,reference=y,baseline=old,old_candidate=original_samples[n]['ref_window'],
            reference_parent=pick(heads[name],obs,old),machine_parent=pick(heads[name],observed(data[str(n)],at,side),old)))
    def features(ds,at,side,keys):
        r=pure_features(ds,at,side,keys);r['lk_obs']=observed(ds,at,side);return r
    def score(r,bundle,dl_override=None):
        old=pure_score(r,bundle,dl_override);new=pick(active,r['lk_obs'],old['lk'])
        if new==old['lk']:return old
        replacement={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}}
        return pure_score(r,replacement,dl_override)
    pred={}
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):
        for m in meta:
            n=m['n'];ds=data[str(n)];name=profiles[str(n)]['profile'];active=heads[name]
            assert digest(ds)==m['sha'] and m['cluster'] not in models[name][0][0]['train_clusters']
            a=infer(dict(dataset=ds,sha256=m['sha']),*models[name]);b=baseline[str(n)]
            assert (a['bar'],a['direction'],a['entry_sha'])==(b['bar'],b['direction'],b['entry_sha'])
            pred[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'])
            if len(pred)%30==0:
                save(dest/'partial_market_predictions.json',pred);print('processed',len(pred),flush=True)
    save(dest/'market_predictions.json',pred);save(dest/'windows.json',windows)
    totals=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];a=pred[str(n)];b=baseline[str(n)];p=prior_lk[str(n)];cs=[c for c in cells if c['n']==n]
        def hits(v):return {c['dim']:(v['bar'],v['direction'],v['grades'][c['dim']])==(c['at'],c['side'],c['reference']) for c in cs}
        x,y,z=hits(b),hits(a),hits(p)
        for scope in ('all',m['split']):
            totals[scope].update(cases=1,cells=len(cs),baseline_exact=all(x.values()),new_exact=all(y.values()),
                baseline_flat=sum(x.values()),new_flat=sum(y.values()),baseline_group=b['research_horizon']==m['group'],
                new_group=a['group']==m['group'],gain=all(y.values()) and not all(x.values()),loss=all(x.values()) and not all(y.values()),
                prior_lk_exact=all(z.values()),prior_lk_flat=sum(z.values()),prior_lk_group=p['group']==m['group'],
                vs_prior_gain=all(y.values()) and not all(z.values()),vs_prior_loss=all(z.values()) and not all(y.values()))
        if b['grades']!=a['grades'] or b['research_horizon']!=a['group'] or p['grades']!=a['grades']:
            rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],baseline=b['grades'],prior_lk=p['grades'],new=a['grades'],
                old_exact=all(x.values()),new_exact=all(y.values()),prior_exact=all(z.values()),
                old_group=b['research_horizon'],new_group=a['group'],reference_group=m['group']))
    assert (totals['all']['baseline_exact'],totals['all']['baseline_flat'],totals['all']['baseline_group'])==(45,310,126)
    save(dest/'score.json',dict(stats=totals,changes=rows,local=local,fits=fits));print(dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
