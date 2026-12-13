"""从封存的 150 版行情选择接续。先封存市场输出，再引入参考逐项核分。"""
from collections import Counter, defaultdict
from functools import lru_cache
import joblib
from threadpoolctl import threadpool_limits
from 核验自动DL import HERE, ROOT, STUDY, Context, digest, read, save
from DL阶段162例的行情入口 import select
from 从150版接续的行情选点与DL模块 import rate_dl_with_quotes

DIMS = ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
FINAL = '旧外沿双试与跳回后完整180例.json'
SEED = '短窗起点离开来路后完整180例.json'
CHECKPOINTS = ['第三根重过首根后完整180例.json', '回溯价外首根后完整180例.json',
               '合并早次突破核短回试后完整180例.json', '同次启动首道足长报价完整180例.json',
               '影试外沿保持后完整180例.json', FINAL]


def clock(row):
    return row['bar'], row['direction'], row['entry_sha']


def cached_grades(seed):
    cache = {clock(b): b['grades']['dl'] for b in seed.values()}
    for file in ['自动入口扩展到各自短窗市场输出.json', '给定入口扩展到各自短窗市场输出.json']:
        for v in read(HERE/file).values():
            cl, grade = tuple(v['clock']), v['arms']['four_exact']
            assert cache.setdefault(cl, grade) == grade
    return cache


@lru_cache(None)
def excluded_model(fold):
    path = STUDY/f'V5/连续性核验/前置修正组合回放/{fold}.joblib'
    return joblib.load(path)['locator'], set(read(STUDY/f'profiles-visits/{fold}.json')['train_clusters'])


def replay(meta):
    ds_all = read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    seed = read(HERE/SEED)
    cache = cached_grades(seed)
    docs = read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts = read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    profiles = read(STUDY/'learned-events.json')
    windows = read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    bands = read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    outputs = {}
    for m in meta:
        k = str(m['n'])
        ds, doc, st = ds_all[k], docs[k], starts[k]
        assert digest(ds) == m['sha'] == doc['market_sha'] == st['sha']
        assert digest(doc['coords']) == st['coords_sha']
        model, training = excluded_model(profiles[k]['profile'])
        assert m['cluster'] not in training
        t, s, seed_sha = clock(seed[k])
        assert digest(Context.freeze(ds,t,s).dataset) == seed_sha
        points = select(ds, (t,s), doc['coords'], st['start'], doc['selected'],
                        not doc['gate']['apply_augmented'], model)
        t, s = points[-1]
        prefix = Context.freeze(ds,t,s).dataset
        sha = digest(prefix)
        prior = cache[t,s,sha]
        spans, band = {}, None
        if prior == 'C':
            key = f'{k}/{t}_{s}'
            w, b = windows[key], bands[key]
            assert sha == w['input_sha'] == b['input_sha']
            spans, band = w['roles']['spans'], b['facts'].get('selected_band')
        outputs[k] = dict(market_sha=m['sha'], points=points, clock=(t,s,sha), prior=prior,
                          dl=rate_dl_with_quotes(prefix,s,prior,spans,band), fold=profiles[k]['profile'])
    save('162例阶段逐图市场输出.json', outputs)
    for idx, name in enumerate(CHECKPOINTS):
        archive = read(HERE/name)
        assert set(archive) == set(outputs)
        for k, row in outputs.items():
            t, s, sha = clock(archive[k])
            assert (t,s) == row['points'][idx] and digest(Context.freeze(ds_all[k],t,s).dataset) == sha
            if name == FINAL:
                assert row['dl'] == archive[k]['grades']['dl']
    return outputs


def evaluate(pred, m, cells):
    cl = clock(pred)
    correct = {}
    for dim, c in cells.items():
        correct[dim] = cl == (c['at'],c['side'],c['input_sha']) and pred['grades'][dim] == c['reference']
    dl = cells['dl']
    stats = dict(n=1, entry=int(cl == (dl['at'],dl['side'],dl['input_sha'])),
                 flat=sum(correct.values()), items=len(cells), whole=int(all(correct.values())),
                 group=int(pred['group'] == m['group']))
    for i, dim in enumerate(DIMS, 1):
        chain = DIMS[:i]
        stats['n_'+dim] = int(all(d in cells for d in chain))
        stats[dim] = int(all(correct.get(d,False) for d in chain))
    return stats


def run():
    meta = read(HERE/'正式180例清单.json')
    assert {m['n'] for m in meta} == set(range(1,183))-{94,133}
    assert len({m['id'] for m in meta}) == len(meta) == 180
    assert Counter(m['split'] for m in meta) == {'development':132,'validation':48}
    outputs = replay(meta)
    refs = defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):
        assert c['dim'] not in refs[c['n']]
        refs[c['n']][c['dim']] = c
    versions = {
        'adopted':read(ROOT/'TY同次启动的价带与整理后两次反向收线/相邻反向试价自动182例.json'),
        '157':read(HERE/'历史实价持续试探后完整180例.json'), '162':read(HERE/FINAL)}
    stats = defaultdict(lambda:defaultdict(Counter))
    groups = defaultdict(Counter)
    differences = defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    rows = {}
    for m in meta:
        n, split = m['n'], m['split']
        k = str(n)
        result = {}
        for version, predictions in versions.items():
            v = evaluate(predictions[k],m,refs[n])
            result[version] = v
            for scope in ('all',split):
                stats[version][scope].update(v)
        final = result['162']
        groups[m['group']].update(n=1,correct=final['group'])
        for previous in ('adopted','157'):
            for field in ('entry','dl','pt','lk','sf','ty','dn','whole','flat','group'):
                change = final[field] - result[previous][field]
                if change:
                    differences[previous][split][field].append(dict(n=n,delta=change,source=m['cluster']))
        rows[k] = dict(symbol=m['symbol'],split=split,source=m['cluster'],market=outputs[k],results=result)
    receipt = read(HERE/'旧外沿双试与跳回后全链与分组.json')
    assert stats['162'] == receipt['after'] and groups == receipt['groups']
    save('162例阶段逐图验收.json', dict(counts=stats,groups=groups,delta=differences,rows=rows))
    print(dict(stats['162']['all']), dict(groups))
    for old, splits in differences.items():
        for split, fields in splits.items():
            print(old,split,{f:(sum(x['delta']>0 for x in fields[f]),sum(x['delta']<0 for x in fields[f])) for f in ('dl','whole','group')})

if __name__ == '__main__':
    with threadpool_limits(limits=1):
        run()
