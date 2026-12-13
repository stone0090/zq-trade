"""在冻结图末根回看历史启动；调用方提供同来源隔离的定位器及 150 版原选点。"""
from 从150版接续的行情选点与DL模块 import choose
from 同次启动先后穿过两道足长报价 import quotes, measure_entry
from 第一次影试与后续收过外沿的动作归属 import pair
from 旧外沿在当前之前或之后的首次实体突破 import observed


def launch_start(bars, at, side):
    length = int(measure_entry(bars[:at+1], side)['proposal_bars'])
    return at + 1 - length


def first_quote(bars, at, side):
    start = launch_start(bars, at, side)
    last = quotes(bars, at, side, start-1)
    if last:
        sign = 1 if side == 'long' else -1
        for j in range(start, at):
            earlier = quotes(bars, j, side, start-1)
            if earlier:
                if max(sign*x for x in earlier) < min(sign*x for x in last):
                    return j, side
                break
    return at, side


def held_probe(bars, at, side):
    start = launch_start(bars, at, side)
    probe = pair(bars, start, side)
    if probe and probe['held']:
        if probe['adjacent']:
            return start, side
        if probe['retreated']:
            return probe['cross'], side
    return at, side


def old_edge(bars, at, side, coords):
    future, past = observed(bars, at, side, [c[:2] for c in coords])
    proposals = set()
    if future and len(future['failed']) >= 2 and future['held']:
        proposals.add(future['j'])
    earlier = [p['i'] for p in past if p['touch'] and p['stalled']]
    if earlier:
        proposals.add(max(earlier))
    return (proposals.pop() if len(proposals) == 1 else at), side


def select(ds, initial, coords, starts, native_point, active_native, model):
    original = choose(ds, initial, coords, starts, native_point, active_native, model)
    bars = ds['bars']
    price = first_quote(bars, *original[-1])
    probe = held_probe(bars, *price)
    edge = old_edge(bars, *probe, coords)
    return (*original, price, probe, edge)
