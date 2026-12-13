"""Find a second launch within the still-active primary price episode."""
from collections import Counter
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT / 'SF对标LK/持续运行是否已有反向摆动.py'
PRIMARY = ROOT / 'SF67-229逐例总验收.json'
DEV_INPUTS = HERE / 'development-候选事件封存.json'
PREVIOUS = HERE / '首根保留突破-独立SF预测封存.json'
SEAL = HERE / '同价区再次启动-训练读数封存.json'


def choose(bars, main, band, swing_path):
    at, side, g = (main[k] for k in ('bar','direction','grades'))
    if not band or g['sf']!='2nd' or g['dl']!='S' or any(g[k] not in ('A','B','S') for k in ('pt','lk')):
        return None
    s = 1 if side == 'long' else -1
    favorable, adverse = ('High','Low') if s == 1 else ('Low','High')
    inner, outer = sorted(s*p for p in band)
    if not (s*bars[at]['Open'] <= inner < outer < s*bars[at]['Close']):
        return None
    first_reach = s*bars[at][favorable]
    peak = first_reach
    for i in range(at+1,len(bars)):
        c, o = (s*bars[i][k] for k in ('Close','Open'))
        if c < outer:
            # A closed return below the released band ends this forward episode.
            return None
        if o <= peak < c:
            _, turns = swing_path(bars, side, i, 2.)
            # Reuse the existing confirmed swing consumer. The first directional
            # push is followed by a distinct adverse turn in this same episode.
            after = [t for t in turns if t[0] > at]
            completed = [(top, foot) for top,foot in zip(after,after[1:])
                         if top[2]==1 and foot[2]==-1 and s*bars[foot[0]][adverse] <= first_reach]
            if completed:
                top, bottom = completed[-1]
                return dict(bar=i, initial=at, first_peak=top[0],
                            retained_turn=bottom[0], confirmed=bottom[1],
                            band=band, previous_peak=peak*s)
        peak=max(peak,s*bars[i][favorable])
    return None


def main():
    mode = sys.argv[1]
    assert mode in ('seal','compare')
    _,_,state,scope,_,_=runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    old = scope.read(PRIMARY)['rows']
    records = scope.read(DEV_INPUTS)['observations']
    past = scope.read(PREVIOUS)['predictions']
    scope_rows = [r for r in state['read_rows']() if r['role']=='development']
    assert len(scope_rows)==181
    stamp = dict(code=scope.sha(Path(__file__)), primary=scope.sha(PRIMARY),
                 inputs=scope.sha(DEV_INPUTS), swing_path=scope.sha(SOURCE), previous=scope.sha(PREVIOUS))
    if mode=='seal':
        path=runpy.run_path(str(SOURCE))['turn_path']()
        candidates={}
        for r in scope_rows:
            key=r['id']
            main=old[key]['final']
            assert scope.scope.digest(r['dataset'])==records[key]['input_sha']
            trial=choose(r['dataset']['bars'],main,records[key]['band'],path)
            if trial:
                candidates[key]=trial
        scope.save_once(SEAL,dict(stamp=stamp,rows=181,decisions=candidates))
        print('training clocks sealed',len(candidates),flush=True)
        return
    saved = scope.read(SEAL)
    assert saved['stamp']==stamp
    scored={}
    tally=Counter()
    for r in scope_rows:
        key=r['id']
        proposal=saved['decisions'].get(key)
        if proposal is None:
            continue
        ref=next((c for c in r['reference']['cells'] if c['dim']=='sf'),None)
        old_point=past[key]
        previous_hit=bool(ref and (old_point['bar'],old_point['direction'],old_point['sf'])==
                          (ref['at'],ref['side'],ref['reference']))
        moved_hit=bool(ref and (proposal['bar'],old_point['direction'])==(ref['at'],ref['side']))
        tally.update(moved=1, scoreable=int(ref is not None), aligned=int(moved_hit), old_hit=int(previous_hit))
        scored[key]=dict(symbol=old[key]['symbol'],old_hit=previous_hit,aligned=moved_hit,
                         main=old_point['bar']+1,observed=proposal['bar']+1,
                         reference=ref['at']+1 if ref else None,proposal=proposal)
        print(scored[key]['symbol'],scored[key]['main'],scored[key]['observed'],
              scored[key]['reference'],previous_hit,moved_hit,flush=True)
    scope.save_once(HERE/'同价区再次启动-训练对照.json',
                    dict(seal=scope.sha(SEAL),counts=dict(tally),records=scored))
    print(dict(tally),flush=True)


if __name__=='__main__':
    main()
