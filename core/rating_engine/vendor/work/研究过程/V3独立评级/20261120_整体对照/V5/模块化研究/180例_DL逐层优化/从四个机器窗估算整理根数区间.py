from collections import Counter, defaultdict

import numpy as np
from sklearn.linear_model import QuantileRegressor
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from 核验自动DL import HERE, ROOT, Context, STUDY, digest, read, save

NAMES = ('selected_structure', 'balance_envelope_32', 'balance_envelope_64', 'balance_envelope_96')


def lengths(windows, n, clock):
    t, s, sha = clock
    record = windows.get(f'{n}/{t}_{s}')
    if record is None:
        return None
    assert record['input_sha'] == sha
    spans = record['roles']['spans']
    if not all(spans[name] for name in NAMES):
        return None
    result = []
    for name in NAMES:
        a,b = spans[name]
        assert 0 <= a <= b <= t
        result.append(b-a+1)
    return result


def estimate(nums, model):
    if nums is None:
        return {}
    scaler, heads = model
    x = scaler.transform(np.log([nums]))
    q = [float(np.exp(head.predict(x)[0])) for head in heads]
    return dict(machine=[min(nums), max(nums)], fitted=[min(q), max(q)], median=q[1])


def judge(interval):
    lo, hi = interval
    if lo >= 90:
        return 'S'
    if hi < 90:
        return 'C'
    return None


def main():
    meta = {r['n']:r for r in read(HERE/'正式180例清单.json')}
    refs = {r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    base = read(HERE/'跨日无实体候选完整180例.json')
    bars = read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    folds = read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    spans = read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    reg = {r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows'] if r['n'] in meta}
    sizes, nums = {}, {}
    for n,r in reg.items():
        t,s,sha = refs[n]['target']
        assert [r['given'][name] for name in ('at','side','sha')] == [t,s,sha]
        assert {(v['start'],v['end']) for v in r['refs']} == {(r['left'],r['end'])}
        sizes[n] = r['end']-r['left']+1
        assert (sizes[n]>=90) == (refs[n]['expected']=='S')
        nums[n] = lengths(spans,n,refs[n]['target'])
    models, audit, auto = {}, {}, {}
    for n,m in meta.items():
        k = str(n)
        allowed = tuple(j for j in folds[k]['training'] if nums.get(j))
        assert all(meta[j]['split']=='development' and meta[j]['symbol']!=m['symbol'] and meta[j]['cluster']!=m['cluster'] for j in allowed)
        if allowed not in models:
            x = np.log([nums[j] for j in allowed])
            y = np.log([sizes[j] for j in allowed])
            scaler = StandardScaler().fit(x)
            xs = scaler.transform(x)
            models[allowed] = scaler, [QuantileRegressor(quantile=q,alpha=.01,solver='highs').fit(xs,y) for q in (.1,.5,.9)]
        p = base[k]
        clock = [p['bar'], p['direction'], p['entry_sha']]
        assert digest(bars[k])==m['sha'] and digest(Context.freeze(bars[k],*clock[:2]).dataset)==clock[2]
        v = lengths(spans,n,clock)
        z = estimate(v,models[allowed])
        grades = {arm: (judge(z[arm]) if z else None) or p['grades']['dl'] for arm in ('machine','fitted')}
        auto[k] = dict(training=allowed,clock=clock,lengths=v,range=z,grades=grades)
        if n in reg:
            audit[k]=estimate(nums[n],models[allowed])
    save('四窗根数区间的市场输出.json',auto)
    counts, changes, missed, widths = defaultdict(Counter), defaultdict(list), {}, defaultdict(list)
    for n,m in meta.items():
        k=str(n);z=auto[k];r=refs[n];aligned=z['clock']==r['target']
        old=aligned and base[k]['grades']['dl']==r['expected']
        if aligned and not old:
            v=z['lengths']
            missed[k]=dict(split=m['split'],target=r['target'],stages=[r[a] for a in ('initial','middle','grade','expected')],
                           right=reg[n]['end'],left=reg[n]['left'],registered_count=sizes[n],windows=v,
                           any_correct_band=any((a>=90)==(sizes[n]>=90) for a in v),bands=z['range'])
        for arm,grade in z['grades'].items():
            hit=aligned and grade==r['expected']
            vals=dict(n=1,old=old,dl=hit,changed=grade!=base[k]['grades']['dl'],missing=not z['range'])
            if n in reg and audit[k]:
                interval=audit[k][arm];s=judge(interval);size=sizes[n]
                vals.update(paired=1,contains=interval[0]<=size<=interval[1],definite=s is not None,
                            definite_correct=s==r['expected'])
            for split in ('all',m['split']):
                counts[arm+'/'+split].update(vals)
                if n in reg and audit[k]:
                    widths[arm+'/'+split].append(interval[1]-interval[0])
            if hit!=old:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    assert len(missed)==11 and counts['fitted/all']['old']==133
    save('四窗根数的校验与十一例同钟错级.json',dict(counts=counts,changes=changes,missed=missed,given=audit,
                                    median_width={k:float(np.median(v)) for k,v in widths.items()}))
    print({k:dict(v) for k,v in counts.items()});print(dict(changes))


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
