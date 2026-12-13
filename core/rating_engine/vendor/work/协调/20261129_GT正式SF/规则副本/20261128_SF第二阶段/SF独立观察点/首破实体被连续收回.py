"""Recognize a continuous retracement that gives back the first breakout body."""
import math
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PRIMARY = ROOT / 'SF67-229逐例总验收.json'
PRIOR = HERE / '延续已放行结构-独立SF预测封存.json'
RETURN = HERE / '首破回落确认单因素.py'
RETURN_RUN = HERE / '首破回落确认-独立SF预测封存.json'
TRAIN = HERE / '首破实体被收回-训练封存.json'


def confirm(bars, entry, proposed, side):
    """The first return has unwound the release, with no intervening rebound."""
    sign = 1 if side == 'long' else -1
    favorable = 'High' if side=='long' else 'Low'
    threshold = sign*bars[entry]['Open']
    closes = [sign*r['Close'] for r in bars[entry:proposed+1]]
    top = sign*bars[proposed][favorable]
    return (closes[-1] < threshold
            and (top <= threshold or math.isclose(top,threshold,rel_tol=1e-9,abs_tol=0.))
            and all(after < before for before,after in zip(closes,closes[1:])))


def main():
    _, _, state, scope, _, _ = runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    mode = sys.argv[1]
    assert mode in ('train','full')
    legacy = scope.read(PRIMARY)['rows']
    previous = scope.read(PRIOR)
    failed_return = scope.read(RETURN_RUN)
    assert previous['primary']==failed_return['primary']==scope.sha(PRIMARY)
    choose = runpy.run_path(str(RETURN))['choose']
    partitions = ('development',) if mode=='train' else ('development','validation')
    inventory={}
    for partition in partitions:
        report=scope.read(HERE/f'{partition}-候选事件封存.json')
        assert report['baseline']==scope.sha(PRIMARY)
        inventory.update(report['observations'])
    stamp=dict(code=scope.sha(Path(__file__)),last=scope.sha(PRIOR),
               raw=scope.sha(RETURN_RUN),reference_rule=scope.sha(RETURN),baseline=scope.sha(PRIMARY))
    projection, traces, chosen = {},{},{}
    for r in state['read_rows']():
        if r['role'] not in partitions:
            continue
        k=r['id']
        main=legacy[k]['final']
        old=previous['predictions'][k]
        projection[k]=old
        source=inventory[k]
        quotes=r['dataset']['bars']
        assert source['input_sha']==scope.scope.digest(r['dataset'])
        i=choose(quotes,main,source['band'])
        chosen[k]=None
        if i is None:
            continue
        result=failed_return['actions'][k]
        receipt=result['natural']
        cut=quotes[:i+1]
        ds={**r['dataset'],'bars':cut,'cutoff':cut[-1]['time']}
        assert (receipt['bar'],receipt['entry_sha'],receipt['direction'])==(i,scope.scope.digest(ds),main['direction'])
        eligible=confirm(quotes,main['bar'],i,main['direction'])
        traces[k]=dict(symbol=r['dataset']['symbol'],proposed=i,
                       eligible=eligible,naturally_qualified=result['accepted'])
        if eligible and result['accepted'] and old['bar']==main['bar']:
            chosen[k]=i
            projection[k]=dict(bar=i,direction=receipt['direction'],entry_sha=receipt['entry_sha'],
                               sf=receipt['grades']['sf'])
    if mode=='train':
        assert len(chosen)==181
        scope.save_once(TRAIN,dict(stamp=stamp,chosen=chosen,projections=projection,traces=traces))
    else:
        old=scope.read(TRAIN)
        assert old['stamp']==stamp and all(chosen[k]==v for k,v in old['chosen'].items())
        assert len(chosen)==229
        scope.save_once(HERE/'首破实体被收回-独立SF预测封存.json',
                        dict(primary=scope.sha(PRIMARY),stamp=stamp,predictions=projection,traces=traces))
    print(mode,len(chosen),sum(i is not None for i in chosen.values()),list(traces.values()),flush=True)


if __name__=='__main__':
    main()
