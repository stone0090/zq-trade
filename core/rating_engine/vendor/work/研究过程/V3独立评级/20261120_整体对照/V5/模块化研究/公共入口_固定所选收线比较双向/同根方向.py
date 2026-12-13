import importlib.util
from pathlib import Path
import joblib
import numpy as np

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
STUDY = ROOT.parents[1]


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sym=module('symmetric_score',ROOT/'公共入口_对称化方向评分/核验方向对称评分.py')
score=module('clock_pair',ROOT/'公共入口_否决与继续的候选监督/冻结配对.py')
read=sym.read


def direction(coords, probabilities, clock):
    at, side=clock
    values={}
    for i, (t, s, *_) in enumerate(coords):
        if t==at:
            values[s]=max(values.get(s,0.),float(probabilities[i]))
    assert side in values
    other='short' if side=='long' else 'long'
    pick=other if other in values and values[other]>values[side] else side
    return [at,pick],values


def run():
    prior=ROOT/'入口显式候选方向'
    legacy=read(ROOT/'公共入口_对称化方向评分/冻结选点.json')
    archive=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    spec=read(prior/'spec.json')
    fits=read(prior/'fit_verification.json')
    models={name:joblib.load(prior/f'{name}.joblib') for name in fits}
    manifest=read(STUDY/'manifest.json')
    mirrors={f['n'] for f in read(prior/'geometry_mirror_stress.json')['rows']}
    choices={}
    checks=[]
    for m in manifest:
        n=m['n'];k=str(n)
        doc=archive[k]
        facts=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json')
        assert facts['market_sha']==doc['market_sha']==m['sha'] and facts['coords']==doc['coords']
        fit=models[legacy[k]['profile']]
        assert fit['spec_sha']==sym.digest(spec) and m['cluster'] not in fit['train_clusters']
        prob,*_=sym.symmetric(fit['model'],facts['original16'])
        top=max(doc['order'],key=prob.__getitem__)
        assert doc['coords'][top][:2]==legacy[k]['clock'] and prob[top]==legacy[k]['score']
        original=doc['selected']
        selected,values=direction(doc['coords'],prob,original)
        choices[k]=dict(sha=m['sha'],points=dict(base=original,local=selected),probabilities=values)
        if n in mirrors:
            mir=read(ROOT/f'入口几何反应价距离_单位化并列/mirror_matrix_{n:03}.json')
            flip=lambda s:'long' if s=='short' else 'short'
            p,*_=sym.symmetric(fit['model'],mir['original16'])
            new,scores=direction(mir['coords'],p,[original[0],flip(original[1])])
            assert set(scores)=={flip(s) for s in values}
            for s,v in values.items():
                np.testing.assert_allclose(v,scores[flip(s)],rtol=0,atol=1e-12)
            checks.append(dict(n=n,both=len(values)==2,passed=new==[selected[0],flip(selected[1])]))
    assert len(checks)==8 and all(c['passed'] for c in checks)
    sym.dest=OUT
    sym.save('仅行情收线和方向.json',choices)
    sym.save('同收线镜像对照.json',checks)
    score.OUT=OUT
    score.run()
    trials=read(OUT/'全库静态整例与入口得失.json')['rows']
    cells=read(STUDY/'full-visits-cells.json')
    shorts={c['n'] for c in cells if c['side']=='short'}
    full={n for n in range(1,183) if sum(c['n']==n for c in cells)==6}
    result={}
    for arm in ('base','local'):
        result[arm]=dict(full=sum(r['results'][arm]['exact'] for r in trials if r['n'] in full),
            short_position=sum(r['results'][arm]['position'] for r in trials if r['n'] in shorts),
            short_whole=sum(r['results'][arm]['exact'] for r in trials if r['n'] in shorts))
    assert len(shorts)==5 and len(full)==30
    sym.save('空头与完整整例.json',result)
    print('groups',result,'two-sided',sum(len(c['probabilities'])==2 for c in choices.values()),
          'mirrors with two sides',sum(c['both'] for c in checks))


if __name__=='__main__':
    run()
