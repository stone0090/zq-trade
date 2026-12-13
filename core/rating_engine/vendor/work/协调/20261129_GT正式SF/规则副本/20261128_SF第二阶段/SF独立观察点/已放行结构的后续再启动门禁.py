"""Respect a new short DL while studying SF on a retained earlier price object."""
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTROL = ROOT / 'SF67-229逐例总验收.json'
PREVIOUS = HERE / '首根保留突破-独立SF预测封存.json'
OBS = HERE / '再次启动行情父窗诊断.py'
FRESH = HERE / '候选事件与自然门禁摸底.py'
SELECTOR = HERE / '同一价格区回踩后的再次启动.py'
TURNS = ROOT / 'SF对标LK/持续运行是否已有反向摆动.py'
TRAIN = HERE / '延续已放行结构-训练预测封存.json'


def proof(market, choice, old_span, new_span, natural):
    """Measure whether the first release aged into a different price layer."""
    if (not old_span or not new_span or natural['grades']['dl']!='C'
            or new_span[1]-new_span[0]+1>=90):
        return None
    bars = market['bars']
    a, b, side = choice['initial'],choice['bar'],natural['direction']
    start, last = old_span
    if last < a-1 or a-start < 90 or b <= a:
        return None
    sign = 1 if side=='long' else -1
    high, low = ('High','Low') if sign==1 else ('Low','High')
    inner, outer = sorted(sign*q for q in choice['band'])
    before = bars[start:a]
    width = max(sign*r[high] for r in before)-min(sign*r[low] for r in before)
    excursion = max(sign*r[high] for r in bars[a:b])-outer
    position = sign*bars[choice['retained_turn']][low]
    if not (0 < excursion < width and sign*bars[a][low] <= position <= sign*bars[a][high]):
        return None
    assert a < choice['first_peak'] < choice['retained_turn'] <= choice['confirmed'] <= b
    assert sign*bars[a]['Open'] <= inner < outer < sign*bars[a]['Close']
    assert all(sign*r['Close']>=outer for r in bars[a:b+1])
    return dict(primary=a, prior=[start,a-1], observation=b, first_peak=choice['first_peak'],
                retained_turn=choice['retained_turn'], confirmed=choice['confirmed'],
                band=choice['band'], independent_parent=new_span, range_width=width,
                excursion=excursion, preserved=True)


def worker():
    sys.argv[1:] = []
    base = runpy.run_path(str(ROOT/'旧价层与箱内试位.py'))['Worker']().base
    deps = base.deps
    engine, bank = base.model.engine, base.model.bank
    from scripts.v3_benchmark.modular_v5.sf import assess
    with deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            q = json.loads(line)
            market, at, side = (q[k] for k in ('market','at','side'))
            ctx, spans, _, _ = engine.observations(market,at,side)
            assert deps.digest(ctx.dataset)==q['entry_sha']
            direct=deps.at(bank,market,engine.menu(market),(at,side))
            assert base.model.point(direct)==(at,side,q['entry_sha'])
            shared=proof(market,q['choice'],q['parent'],spans['selected_structure'],direct)
            grade=None
            if shared:
                grade=assess(ctx,prior_release_verified=True,parent_consumed=False).grade
                assert grade=='2nd'
            print(json.dumps(dict(id=q['id'],native=direct,new_span=spans['selected_structure'],
                                  shared=shared,sf=grade),ensure_ascii=False,allow_nan=False),flush=True)


def main():
    _,setup,state,scope,_,_=runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    mode=sys.argv[1]
    assert mode in ('train','full')
    parts=('development',) if mode=='train' else ('development','validation')
    primary=scope.read(CONTROL)['rows']
    previous=scope.read(PREVIOUS)
    assert previous['primary']==scope.sha(CONTROL)
    documented=scope.read(HERE/'同价区再次启动-训练读数封存.json')
    lengths=scope.read(HERE/'同价区再次启动-父窗诊断.json')
    native=scope.read(HERE/'同价区再次启动-自然门禁诊断.json')['rows']
    assert lengths['point_source']==scope.sha(HERE/'同价区再次启动-训练读数封存.json')
    assert documented['stamp']['code']==scope.sha(SELECTOR)
    stamp=dict(code=scope.sha(Path(__file__)), point_rule=scope.sha(SELECTOR),
               prior=scope.sha(PREVIOUS), main=scope.sha(CONTROL), train_points=lengths['point_source'])
    if mode=='full':
        old=scope.read(TRAIN)
        assert old['stamp']==stamp
    choose=runpy.run_path(str(SELECTOR))['choose']
    path=runpy.run_path(str(TURNS))['turn_path']()
    base=setup['LK'].parent.parent/'同段行情回执'
    requests, choices, actions = {}, {}, {}
    examined = {}
    for row in state['read_rows']():
        if row['role'] not in parts:
            continue
        k = row['id']
        main=primary[k]['final']
        market=row['dataset']
        candidate=base/row['role']/f'{k}.json'
        examined[k]=None
        if not candidate.is_file():
            continue
        source=scope.read(candidate)
        assert source['input_sha']==scope.scope.digest(market)==scope.scope.digest(row['dataset'])
        assert source['entry_sha']==main['entry_sha']
        pick=choose(market['bars'],main,source['machine_band'],path)
        examined[k]=pick
        if pick is None:
            continue
        assert previous['predictions'][k]['bar']==main['bar']
        if row['role']=='development':
            assert documented['decisions'][k]==pick
        at,side=pick['bar'],main['direction']
        cut=market['bars'][:at+1]
        entry=scope.scope.digest({**market,'bars':cut,'cutoff':cut[-1]['time']})
        parent=source['market_lk_input']['spans']['selected_structure']
        choices[k]=pick
        if k in native:
            result=native[k]['prediction']
            assert (result['bar'],result['direction'],result['entry_sha'])==(at,side,entry)
            available=lengths['rows'][k]['new']['spans']['selected_structure']
            shared=proof(market,pick,parent,available,result)
            if shared:
                requests[k]=dict(id=k,market=market,at=at,side=side,entry_sha=entry,choice=pick,parent=parent)
            else:
                actions[k]=dict(id=k,native=result,new_span=available,shared=None,sf=None)
        else:
            requests[k]=dict(id=k,market=market,at=at,side=side,entry_sha=entry,choice=pick,parent=parent)
    assert len(examined)==(181 if mode=='train' else 229)
    assert {k for k in choices if k in documented['decisions']}==set(documented['decisions'])
    if mode=='full':
        assert all(examined[k]==v for k,v in old['examined'].items())
        for k,value in old['actions'].items():
            actions[k]=value
            requests.pop(k,None)
    if requests:
        task=subprocess.run([sys.executable,'-I','-B',str(Path(__file__)),'worker'],
                            input=''.join(json.dumps(q,ensure_ascii=False)+'\n' for q in requests.values()),
                            capture_output=True,text=True,timeout=200)
        if task.returncode:raise RuntimeError(task.stderr[-3800:])
        fresh={q['id']:q for q in map(json.loads,task.stdout.splitlines())}
        assert set(fresh)==set(requests)
        actions.update(fresh)
    assert set(actions)==set(choices)
    for k, value in actions.items():
        print(primary[k]['symbol'],value['native']['bar']+1,
              value['native']['grades']['dl'],value['new_span'],value['sf'],flush=True)
    if mode=='train':
        scope.save_once(TRAIN,dict(stamp=stamp,examined=examined,actions=actions))
        return
    predictions=previous['predictions'].copy()
    for k,value in actions.items():
        if value['sf']:
            p=value['native']
            predictions[k]=dict(bar=p['bar'],direction=p['direction'],entry_sha=p['entry_sha'],sf=value['sf'])
    scope.save_once(HERE/'延续已放行结构-独立SF预测封存.json',
                    dict(primary=scope.sha(CONTROL), stamp=stamp, predictions=predictions,actions=actions))


if __name__ == '__main__':
    worker() if sys.argv[1]=='worker' else main()
