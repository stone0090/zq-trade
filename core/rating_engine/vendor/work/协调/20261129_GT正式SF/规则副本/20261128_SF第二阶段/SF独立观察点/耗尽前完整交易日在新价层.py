"""Require a whole accepted session before the later exhaustion leg."""
from collections import Counter, defaultdict
from pathlib import Path
import runpy
import sys
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / 'SF67-229逐例总验收.json'
PRIOR = HERE / '首破实体被收回-独立SF预测封存.json'
SCHEDULE = HERE / '旧结构耗尽后的首次完整收盘.py'
TRAIN = HERE / '耗尽后完整收盘-训练封存.json'
FULL = HERE / '耗尽后完整收盘-独立SF预测封存.json'
LOCK = HERE / '耗尽前完整交易日-训练封存.json'


def acceptance(dataset, side, trial, clock):
    """Prove a completed intermediate session fully beyond the first launch."""
    bars = dataset['bars']
    launch, big_move = (trial[k] for k in ('anchor','extended_at'))
    zone = ZoneInfo(dataset['timezone'])
    times = [clock(r['time'],zone) for r in bars[:big_move+1]]
    before=defaultdict(list)
    a=trial['old_span'][0]
    for i in range(a,launch):
        t=times[i]
        if t.date()!=times[launch].date():
            before[t.date()].append(t.time())
    profile=Counter(tuple(times) for times in before.values())
    if not profile:
        return None
    normal, n = profile.most_common(1)[0]
    if n<3 or n*2<=len(before) or normal[-1].isoformat()!=trial['normal_close']:
        return None
    sign = 1 if side=='long' else -1
    favorable, adverse = ('High','Low') if sign==1 else ('Low','High')
    old = sign*bars[launch][favorable]
    following=defaultdict(list)
    for i in range(launch+1,big_move):
        t=times[i]
        if times[launch].date() < t.date() < times[big_move].date():
            following[t.date()].append(i)
    for _, indices in sorted(following.items()):
        full = tuple(times[i].time() for i in indices)==normal
        floor = min(sign*bars[i][adverse] for i in indices)
        if full and floor > old:
            return dict(first=indices[0],last=indices[-1],rows=len(normal),
                        held_range_edge=old*sign, accepted_session_floor=floor*sign)
    return None


def main():
    mode=sys.argv[1]
    assert mode in ('train','full')
    _,setup,state,scope,_,_=runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    clocks=runpy.run_path(str(SCHEDULE)); find=clocks['choose']
    raw=scope.read(TRAIN if mode=='train' else FULL)
    legacy=scope.read(BASE)['rows']
    previous=scope.read(PRIOR)
    assert previous['primary']==scope.sha(BASE)
    if mode=='full':
        assert raw['primary']==scope.sha(BASE)
    stamp=dict(code=scope.sha(Path(__file__)),baseline=scope.sha(BASE),previous=scope.sha(PRIOR),
               old_selector=scope.sha(SCHEDULE),training=scope.sha(TRAIN))
    primary_receipts=setup['LK'].parent.parent/'同段行情回执'
    choices,marks,passes={}, {},{}
    for r in state['read_rows']():
        role=r['role']
        if mode=='train' and role!='development':
            continue
        key,ds=r['id'],r['dataset']
        old=legacy[key]['final']
        p=previous['predictions'][key]
        choices[key]=p
        path=primary_receipts/role/f'{key}.json'
        if not path.is_file() or p['bar']!=old['bar']:
            continue
        view=scope.read(path)
        assert (view['input_sha'],view['entry_sha'])==(scope.scope.digest(ds),old['entry_sha'])
        trial=find(ds,old,view['machine_band'],view['market_lk_input']['spans']['selected_structure'])
        if trial is None:
            continue
        fresh=raw['actions'][key]
        assert fresh['selected']==trial
        proof=acceptance(ds,old['direction'],trial,clocks['clock'])
        marks[key]=dict(symbol=ds['symbol'],role=role,proposal=trial['bar']+1,accepted_session=proof,
                        sf=fresh['sf'])
        if not proof or fresh['sf']!='3rd':
            continue
        n=fresh['native']
        assert n['grades']['dl']=='C' and n['grades']['sf']=='不适用'
        assert (n['bar'],n['direction'])==(trial['bar'],old['direction'])
        choices[key]=dict(bar=n['bar'],direction=n['direction'],entry_sha=n['entry_sha'],sf='3rd')
        passes[key]=fresh
    if mode=='train':
        assert len(choices)==181
        scope.save_once(LOCK,dict(stamp=stamp,predictions=choices,evidence=marks))
    else:
        sealed=scope.read(LOCK)
        assert sealed['stamp']==stamp and all(choices[k]==v for k,v in sealed['predictions'].items())
        assert len(choices)==229
        scope.save_once(HERE/'耗尽前完整交易日-独立SF预测封存.json',
                        dict(primary=scope.sha(BASE),stamp=stamp,predictions=choices,actions=passes,evidence=marks))
    print(mode,'measured',list(marks.values()),'moved',len(passes),flush=True)


if __name__=='__main__':
    main()
