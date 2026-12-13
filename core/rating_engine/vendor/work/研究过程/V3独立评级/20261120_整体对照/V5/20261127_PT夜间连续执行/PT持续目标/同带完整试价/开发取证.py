"""Check the full, already closed retest sequence of the same automatic PT band."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
base=runpy.run_path(str(HERE.parent/'同轮价带扩展/有效域.py'))
shape=base['shape']; scope=base['scope'];guard=base['guard']
readout=runpy.run_path(str(HERE.parent/'分档对象消融/同组三轮核对.py'))
NAMED=NIGHT/'PT技术验证/development-原注具名反应扩围验收.json'
STABLE=HERE.parent/'同轮价带扩展/稳定错档与三轮原注.json'


def measure(market,p,reading):
    a,z=reading['prelaunch']
    assert a<z<p['bar']
    side=p['direction']
    sign=1 if side=='long' else -1
    current=shape['normalize'](market['bars'][a:z+1],side)
    step=median(q['High']-q['Low'] for q in current[-64:])
    if step<=0:
        return None
    band=sorted(sign*v for v in reading['band'])
    events=shape['current'](shape['measure'](current,band,step))
    if len(events)<3:
        return None
    relevant=[dict(peak=e['peak']+a,away=e['away']+a,contacts=[i+a for i in e['contacts']],
                   retreat=(current[e['peak']]['High']-current[e['away']]['Close'])/step)
              for e in events]
    return dict(trials=relevant,earliest=relevant[0]['peak'],latest=relevant[-1]['peak'],
                weakest_retreat=min(q['retreat'] for q in relevant),window=[a,z])


def scan(role):
    latest=scope.read(HERE.parent/'同轮价带扩展'/(role+'有效域整链.json'))
    assert latest['seal']==scope.read(HERE.parent/'同轮价带扩展/有效域整链封存.json')
    for row,old,reading,_ in base['rows'](role):
        ident=row['id']
        current=latest['changed'].get(ident,{}).get('prediction',old)
        initial=scope.read(NIGHT/'PT分档230/行情事实'/role/(ident+'.json'))
        if initial['prediction']!=current or not reading or current['grades']['dl']!='S' or current['grades']['pt'] not in ('A','B'):
            yield row,current,None,None
            continue
        observed=measure(row['dataset'],current,reading)
        yield row,current,reading,observed


def run():
    registered={r['id']:readout['names']['normalized_groups'](r['witness_sets'])
                for r in scope.read(NAMED)['rows']}
    authors=runpy.run_path(str(NIGHT/'100_浅退回作为逐根事实验收.py'))['b']
    refs={x['id']:x for _,x in authors.configure('development')[0]}
    keys={i for i,q in scope.read(STABLE)['rows'].items()
          if q['expected']=='B' and q['kind']=='does_not_match_notes'}
    counters=Counter()
    result={}
    for row,p,reading,x in scan('development'):
        i=row['id']
        if not x:
            continue
        if len(x['trials'])>3:
            counters['extra_full_periods']+=1
            result[i]=x
        ref=refs.get(i)
        gh=registered.get(i)
        if not ref or not gh or ref['grade']=='C' or guard['point'](p)!=(ref['at'],ref['side'],ref['prefix_sha']):
            continue
        old=readout['names']['tests_match'](x['trials'][-3:],gh)
        new=readout['names']['tests_match'](x['trials'],gh)
        counters.update(known_with_three=1,latest_confirmed=old,all_confirmed=new,
                        recovered=new and not old,unlisted_loss=old and not new)
        if i in keys:
            counters.update(four_disputed_present=1,four_disputed_recovered=new and not old)
    scope.save_once(HERE/'开发完整时序.json',dict(scope=scope.sha(scope.ACTIVE),
        code=scope.sha(Path(__file__)),named=scope.sha(NAMED),four_cases=scope.sha(STABLE),
        role='development',counts=dict(counters),eligible=result))
    print(dict(counters),flush=True)


if __name__=='__main__':
    run()
