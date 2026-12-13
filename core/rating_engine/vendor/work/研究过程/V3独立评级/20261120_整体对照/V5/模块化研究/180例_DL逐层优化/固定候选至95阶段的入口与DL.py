"""接续 162 版市场选点。每组两个独立行情提名；冲突时保留该组输入。"""
from 固定候选中完整突破与冻结末端的对照 import pick
from 未越同价前的独立回试是否完成 import choose as approach
from 旧区间双侧穿越与随后跳离的候选排序 import proposals as sweep
from 旧突破区间在末根首次完全失守 import choose as returned
from 两次突破间的回试是否守住原起动实体 import choose as retested
from 启动后整理仍在随后单根内的末点评估 import choose as enclosed
from 前根已穿旧极值与末根仅影试的方向 import choose as declined
from 九十根边界仍是原走势还是已反收 import observe


def single_choice(old, proposals):
    alternatives = {point for point in proposals if point != old}
    return alternatives.pop() if len(alternatives) == 1 else old


def choose(ds, initial, coords):
    bars = ds['bars']
    old = tuple(initial)
    picks, _ = pick(ds, old, coords)
    first = single_choice(old, [picks['opposite_reversal'], picks['held_locked']])
    t, side = first
    start, _ = approach(bars, t, side, coords)
    turn, _ = sweep(bars, t, side, coords)
    second = single_choice(first, [(start['retreat'], side), (turn.get('gap/16', t), side)])
    t, side = second
    back, _ = returned(bars, t, side, coords)
    test, _ = retested(bars, t, side, coords)
    third = single_choice(second, [back['new_close'], test['tested_low']])
    t, side = third
    wait, _ = enclosed(bars, t, side, coords)
    reject, _ = declined(bars, t, side, coords)
    fourth = single_choice(third, [wait['outside'], reject['accepted']])
    return first, second, third, fourth


def rate_dl(prefix, side, prior):
    facts = observe(prefix['bars'], side)
    if facts and all(facts[name] for name in ('fresh', 'advance', 'again', 'body', 'retest')):
        return 'C'
    return prior
