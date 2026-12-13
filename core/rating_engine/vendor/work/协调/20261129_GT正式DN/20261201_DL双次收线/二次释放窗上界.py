"""Check whether independently selected second releases still borrow old broad windows."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json

from 重过原边候选 import BASE, HERE, ARM, evidence, upstream, read
from 原边重新收穿 import sources
from 远端重启局部窗口 import fresh, outer

OUTER='independent_window'


def proposal(chart,point,pool=None):
    far=outer(chart['bars'],point,pool,arm=OUTER)
    if far:
        return ('outer',far)
    near=evidence(chart['bars'],point,pool).get(ARM)
    return ('original-rail',near) if near else None


def observe(row):
    chart=row['chart']
    point=(row['previous']['bar'],row['previous']['direction'])
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        found=proposal(chart,point,{tuple(x[:2]) for x in menu['coords']})
        if found is None:
            return None
        label,proof=found
        target=(proof['at'],proof['side'])
        rating=w.deps.at(w.ty.bank,chart,menu,target)
        _,spans,counts,_=w.ty.bank.engine.observations(chart,*target)
        from v3_entry_events import measure_entry
        raw=chart['bars'][:target[0]+1]
        end=target[0]-int(measure_entry(raw,target[1])['proposal_bars'])
        room=end-point[0]
        # Independent new launch must be after the earlier evaluated release.
        # Two genuinely selected near-term structures must also be short.
        too_short=(0<room<90 and 0<counts.get('selected_structure',0)<90 and
                   0<counts.get('balance_envelope_32',0)<90)
        return dict(symbol=chart['symbol'],scope=row['role'],mode=label,old=point,target=target,
                    observation=proof, grade=rating['grades']['dl'],bound=int(room),
                    counts={k:int(v) for k,v in counts.items() if v is not None},
                    key_spans={k:list(map(int,v)) for k,v in spans.items() if v is not None},
                    ref=row['refs'],short_proposed=bool(too_short),
                    target_prefix=BASE.points(rating)[2])


def run():
    all_cases=[*sources(),*fresh()]
    chose=[]
    for row in all_cases:
        prior=row['previous']
        if proposal(row['chart'],(prior['bar'],prior['direction'])):
            chose.append(row)
    with ProcessPoolExecutor(min(6,len(chose))) as pool:
        checks=[result for result in pool.map(observe,chose) if result is not None]
    lock={name:sha256((HERE/name).read_bytes()).hexdigest() for name in (
          '二次释放窗上界.py','穿远端候选冻结.json','重过原边候选冻结.json')}
    with (HERE/'二次释放窗上界预检.json').open('x') as handle:
        json.dump({'hashes':lock,'input_count':len(all_cases),'rows':checks},handle,indent=2,allow_nan=False)
    print([(r['symbol'],r['mode'],r['grade'],r['counts']['selected_structure'],
            r['counts']['balance_envelope_32'],r['bound'],r['short_proposed']) for r in checks],flush=True)


if __name__=='__main__':
    run()
