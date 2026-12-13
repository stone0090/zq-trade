"""Validate one frozen prior release rule against exact six-dimensional receipts."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 缺口出区后的历史与当前 import HERE, NEW, accepted, BASE, checked
from 缺口重新跨轨之前的完整事件 import first_paid_break
from 已验研究基线 import receipt, CACHE, LOCK as BASE_LOCK
from 旧突破候选回归验收 import read,write
from 尾段形态初判候选 import result
from 收线右侧时间对照 import inputs

LOCK=HERE/'缺口先破正式候选冻结.json'
PROBE=HERE/'缺口出区后完整预检.json'
FILES=(Path(__file__),BASE_LOCK,CACHE,PROBE,NEW/'行情输入.json',NEW/'人工逐例参考.json',
       HERE/'足长外沿后的缺口承接.py',HERE/'足长外沿缺口真实入口.py',
       HERE/'缺口重新跨轨之前的完整事件.py',HERE/'缺口出区后的历史与当前.py',
       HERE/'旧突破候选回归验收.py')


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def code():
    return {str(p):sha(p) for p in FILES}


def reflected_prices(chart, side, operation, at):
    bars=[]
    for b in chart:
        remap=('Open','Low','High','Close') if operation=='mirror' else ('Open','High','Low','Close')
        original=('Open','High','Low','Close')
        factor={'mirror':-1.,'scale':2.,'shift':1.,'future':1.}[operation]
        shift=0.
        if operation=='shift':
            shift=max(x['High'] for x in chart[:at+1])
        if operation=='future' and len(bars)>at:
            factor=3.
        quote={k:factor*b[src]+shift for k,src in zip(original,remap,strict=True)}
        bars.append(b|quote)
    if operation=='mirror':
        side='long' if side=='short' else 'short'
    return bars,side


def invariance():
    source=[(r['chart']['bars'],*r['old'][:2]) for r in inputs()]
    source.extend((r['prefix']['dataset']['bars'],r['at'],r['direction'])
                  for r in read(NEW/'行情输入.json'))
    score=Counter()
    for chart,at,s in source:
        normal=first_paid_break(chart,at,s)
        for axis in ('mirror','scale','shift','future'):
            changed,side=reflected_prices(chart,s,axis,at)
            test=first_paid_break(changed,at,side)
            valid=(normal is None)==(test is None)
            if normal and test:
                valid=normal['at']==test['at'] and normal['intermediate']==test['intermediate']
            assert valid
            score[axis]+=1
    return dict(score)


def freeze():
    diag=read(PROBE)
    dev=diag['score']['all']
    assert len(dev['gains'])==1 and not dev['losses']
    assert dev['after']['dl_hit']==187
    unique=[r for r in diag['rows'] if r.get('unique')]
    assert len(unique)==1 and len(unique[0]['reference'])==1
    row=unique[0]; ref=tuple(row['reference'][0])
    earlier,later=(result(row['evidence'][r]) for r in ('before','after'))
    assert earlier!=ref==later
    for r in diag['rows']:
        if 'unique' in r and not r['unique']:
            assert not r['changed']
    write(LOCK,dict(hashes=code(),invariance=invariance(),
                    prerequisites=dict(development_gain=1,development_loss=0,
                                       independent_unique_gain=1,independent_short_controls=3)))


def evaluate(role):
    frozen=read(LOCK)
    assert frozen['hashes']==code()
    if role=='validation':
        guard=read(HERE/'development-缺口先破验收.json')
        assert guard['sealed']==sha(LOCK) and guard['accepted']
    records,old=accepted(role)
    selected=[]
    for r in records:
        o=old[r['id']]
        p=o['prediction']
        if p['grades']['dl']=='S' and first_paid_break(r['dataset']['bars'],p['bar'],p['direction']):
            selected.append((r,o))
    updates={}
    detail=[] if role=='development' else None
    if selected:
        with ProcessPoolExecutor(min(5,len(selected)),max_tasks_per_child=1) as pool:
            work=pool.map(checked,((r['dataset'],r['input_sha'],o,None) for r,o in selected))
            for (original,old_out),run in zip(selected,work,strict=True):
                assert run['source']==original['input_sha']
                out=run['evidence']
                if result(out['before'])!=result(out['after']):
                    updates[original['id']]={k:out['after'][k] for k in BASE.PUBLIC if k in out['after']}
                if detail is not None:
                    detail.append(dict(symbol=run['symbol'],before=result(out['before']),
                                       after=result(out['after']),stage=out['stage'],
                                       current_attention=out.get('current_attention')))
    report=BASE.scope_score(records,old,old|updates)
    safe=all(not a['losses'] for a in report.values())
    for a in report.values():
        a['gain_count']=len(a['gains'])
        a['loss_count']=len(a['losses'])
        if role=='validation':
            del a['gains'],a['losses']
    write(HERE/(role+'-缺口先破验收.json'),dict(sealed=sha(LOCK),baseline=sha(receipt(role)),
                accepted=safe,scanned=len(records),nominated=len(selected),changed=len(updates),
                score=report,notes=detail))
    if safe:
        write(HERE/(role+'-缺口先破已验更新.json'),dict(sealed=sha(LOCK),baseline=sha(receipt(role)),outputs=updates))
    s=report['all']
    print(role,safe,len(selected),len(updates),s['before']['dl_hit'],s['after']['dl_hit'],
          s['gain_count'],s['loss_count'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        freeze()
    else:
        assert mode in ('development','validation')
        evaluate(mode)
