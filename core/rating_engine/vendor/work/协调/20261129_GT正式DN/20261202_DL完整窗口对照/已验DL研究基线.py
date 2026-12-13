"""Load and replay the protected DL research baseline after the gap-entry repair."""
from unittest.mock import patch

from 缺口先破正式研究验收 import HERE, LOCK, code, read, sha
from 已验研究基线 import BASE, accepted as prior, receipt as prior_receipt
import 足长外沿缺口真实入口 as native
from 缺口出区后的历史与当前 import with_current_attention
from 缺口重新跨轨之前的完整事件 import first_paid_break
from scripts.v3_benchmark.modular_v5.contracts import digest


def receipt(role):
    assert role in ('development','validation')
    return HERE/f'{role}-缺口先破验收.json'


def accepted(role):
    assert read(LOCK)['hashes']==code()
    sealed=sha(LOCK)
    earlier=sha(prior_receipt(role))
    report=read(receipt(role))
    updates=read(HERE/f'{role}-缺口先破已验更新.json')
    assert report['accepted'] and sealed==report['sealed']==updates['sealed']
    assert earlier==report['baseline']==updates['baseline']
    rows, old=prior(role)
    current=old|updates['outputs']
    replay=BASE.scope_score(rows,old,current)
    assert all(not s['losses'] for s in replay.values())
    assert all(s['after']==report['score'][k]['after'] for k,s in replay.items())
    return rows,current


def automatic(chart):
    """Calculate the actual candidate rule from quotes only."""
    with patch.object(native,'released_first',first_paid_break):
        run=native.compared(chart,digest(chart))
    corrected=with_current_attention(chart,run)
    return corrected['source'],corrected['after']
