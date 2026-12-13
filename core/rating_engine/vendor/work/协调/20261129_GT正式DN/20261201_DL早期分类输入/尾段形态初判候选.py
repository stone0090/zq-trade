"""Shadow the genuine early DL gate only on a frozen automatic entry with conflicting heads."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

from 早期DL入力取证 import BASE, HERE, ROOT, accepted, measure, read, schema, upstream
from 早期DL入力取证 import inputs as cases
from 主窗分歧逐层取证 import earlier
from 已验研究基线 import CACHE, LOCK as BASE_LOCK, receipt as baseline_receipt
from 形态输入单因素 import CAPTURE, MODELS, leaf_total
from scripts.v3_benchmark.modular_v5.facts import plain

LOCK=HERE/'尾段形态初判冻结.json'
MASK=('tail_width',)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def describe():
    files=[Path(__file__).resolve(),HERE/'形态输入单因素.py',HERE/'早期DL入力取证.py',
           BASE_LOCK,CACHE,MODELS,CAPTURE,HERE/'形态输入单因素.json']
    return {str(p):digest(p) for p in files}


def save(path,payload):
    with path.open('x') as f:
        json.dump(payload,f,ensure_ascii=False,allow_nan=False,indent=2)


def improve(features, forests, old, new, protected, enough):
    if not enough or old>.5 or new<=.5:
        return None
    a,b=(leaf_total(forest,features,MASK) for forest in forests)
    if a<=.5 or (not protected and b<=.5):
        return None
    return [a,b]


def eligible(row,forest):
    vector=dict(zip(row['feature_names'],row['feature_values'],strict=True))
    if row['before_text']!='C':
        return None
    return improve(vector,forest,row['old_head']['ordinary'],row['new_head']['ordinary'],
                   row['bridge_protects'],row['enough'])


def result(out):
    p=out['prediction']
    return (*BASE.points(p),p['grades']['dl'])


def automatic(chart):
    prior=upstream.check(chart,False)
    moved=earlier(chart,prior['after'])
    return prior['sha'],moved['output'] if moved else prior['after']


def cold(row, forests):
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    from 固定行情入口的六维输出 import joint
    chart=row['chart']
    point=tuple(row['point'])
    input_sha,baseline=automatic(chart)
    old=result(baseline)
    if old!=(*point,'C'):
        return plain(dict(sha=input_sha,before=baseline,after=baseline,override=[]))
    assert w.deps.digest(w.deps.Context.freeze(chart,*point[:2]).dataset)==point[2]
    scores=[]
    real=joint.score_entry

    def challenge(record,heads,dl_override=None):
        if record['sha']!=point[2] or dl_override is not None:
            return real(record,heads,dl_override)
        model=heads['grades']['dl']
        if not hasattr(model,'protected'):
            return real(record,heads,dl_override)
        vector=np.asarray(record['vector'],dtype=np.float32)
        names=schema(heads['features'])
        values=dict(zip(names,vector,strict=True))
        idx=list(model.classes_).index('S')
        old_probability=float(model.old.predict_proba([vector])[0,idx])
        new_probability=float(model.new.predict_proba([vector])[0,idx])
        long=max(values[k] for k in ('v3_count','w32_count','w64_count','w96_count'))>=90
        settle=model.protected()
        patch_score=improve(values,forests,old_probability,new_probability,settle,long)
        if patch_score is None:
            return real(record,heads,dl_override)
        scores.append(dict(head=[old_probability,new_probability],tail_mask=patch_score,protects=bool(settle)))
        return real(record,heads,'S')

    with patch.object(joint,'score_entry',challenge):
        sha,trial=automatic(chart)
    assert sha==input_sha
    after=trial if scores and result(trial)==(*point,'S') else baseline
    return plain(dict(sha=sha,before=baseline,after=after,override=scores))


def support(forest):
    replay=read(CAPTURE)['rows']
    register={r['id']:r for r in replay if r['role']!='development' and r['prior']=='C' and eligible(r,forest)}
    rows=[r for r in cases() if r['id'] in register]
    assert rows
    with ProcessPoolExecutor(min(6,len(rows)),max_tasks_per_child=1) as pool:
        computed=list(pool.map(cold,rows,(forest for _ in rows)))
    ledger=[]
    tally=Counter()
    for row,change in zip(rows,computed,strict=True):
        expected=(*row['point'],row['truth'])
        a,b=(result(change[k]) for k in ('before','after'))
        tally['n']+=1
        tally['before']+=a==expected
        tally['after']+=b==expected
        tally['gain']+=a!=expected==b
        tally['loss']+=a==expected!=b
        ledger.append(dict(id=row['id'],symbol=row['symbol'],reference=expected,before=a,after=b,
                           exact=change['override']))
    save(HERE/'尾段初判完整补证.json',dict(lock=digest(LOCK),counts=dict(tally),rows=ledger))
    print('supplement',dict(tally),flush=True)


def fixed(role, forest):
    if role=='validation':
        locked=digest(LOCK)
        dev=read(HERE/'development-尾段初判验收.json')
        supp=read(HERE/'尾段初判完整补证.json')
        assert dev['lock']==supp['lock']==locked and dev['accepted']
        assert supp['counts']['gain']>0 and not supp['counts']['loss']
    records,old=accepted(role)
    cache={r['id']:r for r in read(CAPTURE)['rows'] if r['role']=='development'} if role=='development' else {}
    all_rows=[dict(id=r['id'],chart=r['dataset'],point=BASE.points(old[r['id']]['prediction']),
                   prior=old[r['id']]['prediction']['grades']['dl']) for r in records]
    fresh=[r for r in all_rows if r['prior']=='C' and r['id'] not in cache]
    if fresh:
        with ProcessPoolExecutor(min(6,len(fresh))) as pool:
            for r,v in zip(fresh,pool.map(measure,fresh),strict=True):
                cache[r['id']]=v
    active=[r for r in all_rows if r['prior']=='C' and eligible(cache[r['id']],forest)]
    changes={}
    if active:
        with ProcessPoolExecutor(min(6,len(active)),max_tasks_per_child=1) as pool:
            for r,out in zip(active,pool.map(cold,active,(forest for _ in active)),strict=True):
                k=r['id']
                assert all(out['before'][f]==old[k][f] for f in BASE.PUBLIC)
                if result(out['after'])!=result(old[k]):
                    changes[k]={f:out['after'][f] for f in BASE.PUBLIC}
    report=BASE.scope_score(records,old,old|changes)
    passed=not any(v['losses'] for v in report.values())
    for k,v in report.items():
        v['gain_count'],v['loss_count']=len(v['gains']),len(v['losses'])
        if role=='validation':
            del v['gains'],v['losses']
    save(HERE/(role+'-尾段初判验收.json'),dict(lock=digest(LOCK),base=digest(baseline_receipt(role)),
                                            accepted=passed,screened=len(all_rows),measured=len(fresh),
                                            nominated=len(active),changed=len(changes),score=report))
    if role=='validation' and passed and report['all']['gain_count']:
        save(HERE/'尾段初判已验变化封存.json',dict(lock=digest(LOCK),updates=changes))
    a=report['all']
    print(role,passed,len(active),len(changes),a['before']['dl_hit'],a['after']['dl_hit'],a['gain_count'],a['loss_count'],flush=True)


if __name__=='__main__':
    arm=sys.argv[1]
    if arm=='lock':
        save(LOCK,describe())
    else:
        assert read(LOCK)==describe()
        weights=read(MODELS)['heads']
        if arm=='supplement':
            support(weights)
        else:
            assert arm in ('development','validation')
            fixed(arm,weights)
