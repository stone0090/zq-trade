from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from statistics import median
import json
import os
import runpy
import sys

ROOT = Path(__file__).resolve().parent
PROD = ROOT.parent


def read(path):
    return json.loads(path.read_bytes())


@lru_cache(maxsize=1)
def runtime():
    ops = runpy.run_path(str(PROD/'上线.py'))
    _,app,environment = ops['switch']['active_app']()
    os.environ.update(environment)
    entry = runpy.run_path(str(app/'scripts/gt_rating_dn.py'))
    manifest = read(PROD/'发布封存.json')
    return entry['_load_runtime'](manifest['market_runtime'])['Worker']()


def inspect(m, at, side, worker):
    from connected_old_box import mature_box
    from 旧层脱离到当前新价位的最大根数 import market_resets, visits
    from 未完成外沿试探的研究入口 import grade_at,saved_heads,measure_entry
    from scripts.v3_benchmark.modular_v5.facts import plain
    engine = worker.ty.engine
    ctx, spans, counts, priced = engine.observations(m, at, side)
    bars = ctx.dataset['bars']
    end = at - int(measure_entry(bars,side)['proposal_bars'])
    start, stop = spans['selected_structure'] or (end,end)
    a = max(0,end-89)
    unit = median(b['High']-b['Low'] for b in bars[max(0,end-31):end+1])
    sign = 1 if side=='long' else -1
    h,l,o,c = ([sign*r[key] for r in bars] for key in
             ('High' if sign==1 else 'Low','Low' if sign==1 else 'High','Open','Close'))
    prices = priced.facts.get('selected_band')
    reactions = []
    if prices and unit > 0:
        low,high = sorted(sign*p for p in prices)
        center = (high+low)/2
        radius = max((high-low)/2/unit,.25)
        reactions = visits(h,l,c,0,end,center,unit,radius)
    raw, signal = grade_at(bars,side,'S',saved_heads())
    resets = market_resets(bars,at,side,end).get('0.5',[]) if end>=90 else []
    return plain(dict(spans=spans, counts=counts, entry_sha=worker.deps.digest(ctx.dataset),
                      band=prices, price_facts=priced.facts,
                      visits=reactions, unit=unit, end=end, boundary90=a,
                      head={'grade_from_S':raw, **signal},
                      maturity=mature_box(bars,at,side), resets=resets,
                      extremes={'old_close':c[a], 'selected_start_close':c[start],
                                'end_close':c[end],'terminal':c[at],
                                'selected_low':min(l[start:stop+1]),'selected_high':max(h[start:stop+1]),
                                'old_low':min(l[a:start]) if start>a else None,
                                'old_high':max(h[a:start]) if start>a else None}))


def part(rows,out_dir):
    worker=runtime()
    with worker.deps.threadpool_limits(limits=1):
        for r in rows:
            dest=out_dir/f"{r['id']}.json"
            if dest.exists():
                continue
            live=r['live']['prediction']
            wanted=next(c for c in r['reference']['cells'] if c['dim']=='dl')
            ref=(wanted['at'],wanted['side'])
            actual=(live['bar'],live['direction'])
            ds=r['dataset']
            got=inspect(ds,*actual,worker)
            assert got['entry_sha']==live['entry_sha']
            fixed = got if ref==actual else inspect(ds,*ref,worker)
            assert fixed['entry_sha']==wanted['input_sha']
            test = None
            if ref!=actual or live['grades']['dl'] != wanted['reference']:
                menu=worker.ty.engine.menu(ds)
                test=worker.deps.at(worker.ty.bank,ds,menu,ref)
                from 未完成外沿试探的研究入口 import grade_at,saved_heads
                grade,_=grade_at(ds['bars'][:ref[0]+1],ref[1],test['grades']['dl'],saved_heads())
                test=dict(test,dl_after_head=grade)
                assert test['entry_sha']==wanted['input_sha']
            value=dict(id=r['id'],market=ds['market'],symbol=ds['symbol'],sample=r['sample'],
                       auto=got, fixed=fixed, live=live, truth=wanted, fixed_rating=test)
            tmp=dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False))
            tmp.replace(dest)
    return len(rows)


def main():
    role = sys.argv[1]
    assert role in ('development','validation')
    if role=='validation':
        assert (ROOT/'候选验收冻结.json').is_file()
    out=ROOT/(role+'-实际结构')
    out.mkdir(exist_ok=True)
    rows=read(ROOT/(role+'-冻结输入.json'))
    workers=int(sys.argv[2])
    with ProcessPoolExecutor(workers) as pool:
        futures=[pool.submit(part,rows[i::workers],out) for i in range(workers)]
        for f in futures:
            print(f.result(),flush=True)


if __name__=='__main__':
    main()
