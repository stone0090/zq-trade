"""One repeatable, market-only inference path with fixed component models."""
from collections import Counter
import sys
from functools import lru_cache
from unittest.mock import patch

import joblib
import numpy as np

from scripts.v3_benchmark.v3_event_locator import proposals
from 原始行情推理 import OldMarket, clock_gate
from 纯行情整链 import ChartRater, select, choose, measured, measure_entry
from 未完成外沿试探的研究入口 import at, choose_market_point, grade_at, predict as rate_original, saved_heads

import held_outer_clock_revisited
import market_events_v57
from choose_held_impulse import choose_impulse
from earlier_stronger_departure import choose as confirmed_departure
from pending_after_full_reset import choose as pending_after_reset
from prepared_before_dislocation import choose as earlier_prepared
from short_balance_grade import short_balance
from pending_edge_side import choose as pending_edge_side
from accepted_short_balance_clock import choose as shorter_active_release
from outer_close_clock import confirmed_outer, live_retested_launch
from connected_old_box import mature_box
from failed_spike_pending import choose as failed_spike_pending
from gap_is_continuation import choose as gap_continuation
from rejected_launch_pending import choose as rejected_launch
from weak_terminal_followthrough import choose as weak_terminal


def point_of(prediction):
    return prediction['bar'], prediction['direction']


class MarketRuntime:
    def __init__(self, banks):
        self.engine = ChartRater.frozen()
        self.banks = {profile: ChartRater(OldMarket(profile), {k: joblib.load(p) for k,p in spec.items()})
                      for profile,spec in sorted(banks.items())}

    @staticmethod
    def locate(ds, engine, menu, starts):
        market = engine.engine
        seed = point_of(market.natural(ds, menu))
        early = select(ds, seed, menu, market.original, engine.heads['dense'])
        middle = choose(ds, menu, starts, early['flat'], early['back'], engine.heads['votes'])
        obs = lru_cache(None)(lambda t,side: market.observations(ds,t,side))
        tail = measured(ds,menu,starts,middle,early,lambda t,s:obs(t,s)[1]['selected_structure'],
                        market.pt,market.original)
        return choose_market_point(ds, tuple(tail['point171']), menu)

    def rate(self, ds):
        bars = ds['bars']
        coords, x = clock_gate.proposals(ds)
        augmented = clock_gate.enrich(ds, coords, x)
        starts = [t+1-int(measure_entry(bars[:t+1], side)['proposal_bars']) for t,side,*_ in coords]

        def make_menu(market):
            original = market.original.predict_proba(x)
            new = market.b10.clock_head.predict_proba(augmented)
            gate = clock_gate.choose(original,new,augmented[:,-1])
            probability = (new if gate['apply_augmented'] else original)[:,1]
            order = np.argsort(-probability,kind='stable').tolist()
            return dict(sha=common['sha'], coords=common['coords'], original16=common['original16'],
                        order=order, selected=list(coords[order[0]][:2]),gate=gate,
                        probabilities=probability.tolist())

        # Price geometry is shared. Each locator still uses its own sealed heads.
        from scripts.v3_benchmark.modular_v5.contracts import digest
        common = dict(sha=digest(ds),coords=[list(c) for c in coords],original16=np.asarray(x).tolist())
        core_menu = make_menu(self.engine.engine)
        with patch.object(self.engine.engine,'menu',return_value=core_menu):
            versions, trace = self.engine.run(ds)
        base = rate_original(ds, self.engine, versions, trace)
        coords, _ = proposals(ds)
        pool = [tuple(c[:2]) for c in coords]

        def menu():
            return core_menu

        def at_point(point):
            t,side = point
            pred = at(self.engine, ds, menu(), point)
            current_grade = pred['grades']['dl']
            grade, _ = grade_at(bars[:t+1],side,current_grade,saved_heads())
            return pred if grade==current_grade else at(self.engine,ds,menu(),point,grade)

        def apply_short(pred, point, facts):
            if pred['grades']['dl']!='S':
                return pred, facts
            t,side = point
            layer = market_events_v57.short_evidence(bars,t,side)
            if not layer:
                return pred, facts
            _,signals = grade_at(bars[:t+1],side,'S',saved_heads())
            if signals['long']:
                return pred, facts
            return at(self.engine,ds,menu(),point,'C'), {**facts,'short_layer':layer}

        point, facts = market_events_v57.choose(bars, pool, point_of(base))
        pred = base if point==point_of(base) else at_point(point)
        pred, facts = apply_short(pred, point, facts)
        if pred!=base and not market_events_v57.accept(base,pred,facts):
            pred=base

        before = point_of(pred)
        clock, evidence = held_outer_clock_revisited.choose(bars,pool,before)
        if clock!=before:
            pred, _ = apply_short(at_point(clock),clock,evidence)
        confirmed_market_change = point_of(pred)!=point_of(base)
        ballots = {profile:self.locate(ds, model, make_menu(model.engine), starts)
                   for profile,model in self.banks.items()}
        consensus, count = Counter(ballots.values()).most_common(1)[0]
        if count>=3 and not confirmed_market_change and consensus[1]!=pred['direction']:
            vote = base if consensus==point_of(base) else at_point(consensus)
            # A same-close change of direction supported by votes alone
            # cannot upgrade a stopped setup into a qualified one.
            promotion = (vote['bar']==pred['bar'] and pred['grades']['dl']=='C'
                         and vote['grades']['dl']=='S')
            if not promotion:
                pred = vote
        if count<3:
            point,_=choose_impulse(bars,ballots,point_of(pred))
            if point!=point_of(pred):
                pred=at_point(point)
            point,_=confirmed_departure(bars,ballots,point_of(pred))
            if point!=point_of(pred):
                pred=at_point(point)
        point, _ = pending_after_reset(bars,ballots,point_of(pred))
        if point!=point_of(pred):
            pred=at(self.engine,ds,menu(),point,'C')
        prepared, _ = earlier_prepared(bars,pool,point_of(pred))
        if prepared!=point_of(pred):
            pred = at_point(prepared)
        incumbent = point_of(pred)
        corrected, _ = pending_edge_side(bars, ballots, incumbent, pred['grades']['dl'])
        if corrected != incumbent:
            pred = at_point(corrected)
        incumbent = point_of(pred)
        released, release_evidence = shorter_active_release(bars, incumbent, pred['grades']['dl'], pool)
        if released != incumbent:
            pred = at(self.engine, ds, menu(), released, 'C')
        incumbent = point_of(pred)
        clock, _ = confirmed_outer(bars, incumbent, pool)
        if clock == incumbent:
            clock, _ = live_retested_launch(bars, incumbent, pool, pred['grades']['dl'])
        if clock != incumbent:
            pred, _ = apply_short(at_point(clock), clock, {})
        incumbent = point_of(pred)
        grade = pred['grades']['dl']
        point, _ = rejected_launch(bars, incumbent, pool, grade)
        if point != incumbent:
            pred = at(self.engine, ds, menu(), point, 'C')
        else:
            point, _ = failed_spike_pending(bars, incumbent, ballots)
            if point == incumbent:
                point, _ = weak_terminal(bars, incumbent, pool, grade)
            # An independently released short balance remains the active
            # setup. An earlier gap continuation belongs to the prior move.
            active_short_release = bool(release_evidence) and incumbent == released
            if point == incumbent and not active_short_release:
                point, _ = gap_continuation(bars, incumbent, pool, grade)
            if point != incumbent:
                pred, _ = apply_short(at_point(point), point, {})
        final_point = point_of(pred)
        grade = pred['grades']['dl']
        if grade == 'S' and short_balance(bars, *final_point):
            pred = at(self.engine, ds, menu(), final_point, 'C')
        elif grade == 'C' and mature_box(bars, *final_point):
            pred = at(self.engine, ds, menu(), final_point, 'S')
        return pred, ballots


# Register the original methods at the end of this module's initialization.
from core.rating_engine.observation import register_market_runtime

register_market_runtime(MarketRuntime, OldMarket, sys.modules['v5_joint_replay'],
                        sys.modules['原始行情推理'].PriceContours)
