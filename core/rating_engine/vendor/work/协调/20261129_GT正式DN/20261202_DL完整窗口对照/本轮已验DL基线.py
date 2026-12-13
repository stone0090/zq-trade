"""Check the final accepted study snapshots and replay both chronological additions."""
from 早收线同价带验收 import HERE, LOCK, code, sha
from 已验DL研究基线 import BASE, accepted as prior, receipt as prior_receipt
from 已验DL研究基线 import automatic as prior_automatic
from 同价带先破与重复确认 import screen
from 早收线同价带实际重算 import cold,proposals
from 旧突破候选回归验收 import read
from 尾段形态初判候选 import result


def receipt(role):
    assert role in ('development','validation')
    return HERE/f'{role}-早收线同价带验收.json'


def accepted(role):
    assert read(LOCK)==code()
    sealed=sha(LOCK)
    previous=sha(prior_receipt(role))
    report=read(receipt(role))
    revision=read(HERE/f'{role}-早收线同价带已验更新.json')
    assert report['accepted'] and sealed==report['seal']==revision['sealed']
    assert previous==report['baseline']==revision['baseline']
    rows,old=prior(role)
    collected=old|revision['outputs']
    score=BASE.scope_score(rows,old,collected)
    assert all(not v['losses'] for v in score.values())
    assert all(v['after']==report['score'][k]['after'] for k,v in score.items())
    return rows,collected


def automatic(chart):
    source,current=prior_automatic(chart)
    seed = result(current)
    if seed[-1]!='S':
        return source,current
    row=dict(id=source,chart=chart,source=source,point=seed[:3],label=None,scope='market')
    lookup=screen(row)
    options=proposals(lookup) if lookup else []
    if len(options)!=1:
        return source,current
    caught=cold((row,options[0]))
    assert caught['sha']==source
    return source,caught['after']
