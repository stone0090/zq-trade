"""Frozen laboratory prototype using the real market clock and the chosen event's own prefix."""
from functools import lru_cache
from unittest.mock import patch
from 跨九十根同价往返的行情构件 import evidence,saved_heads
from 未完成回落的当前外沿测试与过去动作 import quote_tests
from 按当次两次实际退离幅度核前一摆 import proposal
from 旧层脱离到当前新价位的最大根数 import market_resets
from 同区往返的源外技术验证 import measure_entry
import 固定行情入口的六维输出 as fixed


def choose_market_point(ds, incumbent, menu, size=2.):
    t,s=incumbent;last=len(ds['bars'])-1
    frontier=(last,s)
    pool={tuple(menu['coords'][i][:2]) for i in menu['order'][:6]}
    if t==last or frontier not in pool:return incumbent
    events=quote_tests(ds['bars'],s,t,last,size)
    if any(e['completed'] or e['outstanding'] for e in events):return frontier
    return incumbent


def grade_at(bars,s,prior,heads,add_displacement=True):
    end=len(bars)-1-int(measure_entry(bars,s)['proposal_bars'])
    long_signal=evidence(bars,s,heads)['supported']
    old_layer=any(v['wide'] for v in market_resets(bars,len(bars)-1,s,end).get('0.5',[]))
    shifted=bool(proposal(bars,s).get('options',{}).get('fixed')) if add_displacement else False
    short_signal=old_layer or shifted
    grade=prior if long_signal==short_signal else 'S' if long_signal else 'C'
    return grade,dict(long=long_signal,reset=old_layer,displacement=shifted)


def at(engine, ds, menu, choice, desired=None):
    obs=lru_cache(None)(lambda t,s:engine.engine.observations(ds,t,s))
    def evaluate():
        return fixed.predict_at(engine.engine,ds,menu,choice,lambda:engine.heads['starts'],obs,['171'])['171']
    if desired is None:return evaluate()
    with patch.object(fixed,'rate171',return_value=desired):out=evaluate()
    assert out['grades']['dl']==desired
    return out


def predict(ds,engine,versions,trace):
    base=versions['171'];incumbent=(base['bar'],base['direction'])
    bars=ds['bars'];last=len(bars)-1;t,s=incumbent
    @lru_cache(None)
    def market_menu():return engine.engine.menu(ds)
    events=quote_tests(bars,s,t,last,2.) if t<last else []
    if any(e['completed'] or e['outstanding'] for e in events):
        pt=choose_market_point(ds,incumbent,market_menu())
    else:
        pt=incumbent
    original=base if pt==incumbent else at(engine,ds,market_menu(),pt)
    t,s=pt;grade,_=grade_at(bars[:t+1],s,original['grades']['dl'],saved_heads())
    return original if grade==original['grades']['dl'] else at(engine,ds,market_menu(),pt,grade)
