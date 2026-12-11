"""Closed synthetic trajectories exercise lifecycle and independent readout modes."""
from copy import deepcopy
from dataclasses import asdict
import unittest
from .contracts import Context
from .price_bound_events_v2 import ReactionEventLedger
from .valid_prior_price_readout import assess


def trajectory(side='long', gap=False, returned=False):
    bars = [dict(time=str(i), Open=9., High=9.2, Low=8.8, Close=9., Volume=1)
            for i in range(46)]
    for i in (3, 8, 13):
        bars[i].update(Open=9.7, High=10., Low=9.6, Close=9.7)
    bars[41].update(Open=10.3 if gap else 9.8, High=10.7,
                    Low=10.25 if gap else 9.7, Close=10.6)
    for i in range(42, 46):
        bars[i].update(Open=10.6, High=10.9, Low=10.5, Close=10.8)
    if returned:
        bars[42].update(Open=10.6, High=10.7, Low=9.7, Close=9.9)
    if side == 'short':
        for b in bars:
            o, h, l, c = (b[k] for k in ('Open', 'High', 'Low', 'Close'))
            b.update(Open=20-o, High=20-l, Low=20-h, Close=20-c)
    ds = dict(schema_version=1, symbol='SYNTH', market='test', period='1h',
              timezone='UTC', bar_time_convention='closed', cutoff='45', bars=bars)
    ctx = Context.freeze(ds, 41, side)
    obs = dict(at=41, side=side, status='measured', context_key=ctx.key,
               facts=dict(value=.6, selected_center=10., selected_band=[9.9, 10.1],
                          selected_pivots=[3, 8, 13], candidate_at=41,
                          measurement_cutoff=40), spans=dict(parent=[0, 40]))
    return ds, obs


def missing(ctx):
    return dict(at=ctx.at, side=ctx.side, status='missing_evidence',
                context_key=ctx.key, facts=dict(value=None), spans={})


class PriorReadoutTests(unittest.TestCase):
    def run_point(self, at=42, side='long', gap=False, returned=False):
        ds, source = trajectory(side, gap, returned)
        ctx = Context.freeze(ds, at, side)
        events = asdict(ReactionEventLedger(ds, [source]).assess(ctx))
        obs = missing(ctx)
        return ctx, obs, events

    def test_prior_only_fills_missing_and_mirrors_without_touch_requirement(self):
        for side in ('long', 'short'):
            ctx, obs, ev = self.run_point(side=side, gap=True)
            before = deepcopy((obs, ev))
            self.assertIsNone(assess(ctx, obs, ev, 'current_only').facts['value'])
            r = assess(ctx, obs, ev, 'current_or_valid_prior')
            self.assertEqual(r.facts['origin'], 'valid_prior_binding')
            self.assertAlmostEqual(r.facts['value'], 2.)
            self.assertIsNone(r.facts['selection']['first_range_contact'])
            self.assertIsNone(r.grade)
            self.assertFalse(r.facts['PT_grade_certified'])
            self.assertEqual(before, (obs, ev))

    def test_real_zero_negative_and_stale_current_always_win(self):
        ctx, obs, ev = self.run_point()
        for value in (0., -4., 100.):
            obs.update(status='measured'); obs['facts']['value'] = value
            r = assess(ctx, obs, ev, 'current_or_valid_prior')
            self.assertEqual(r.facts['origin'], 'current')
            self.assertEqual(r.facts['value'], value)

    def test_return_or_fourth_bar_does_not_restart(self):
        for at, returned in ((42, True), (43, True), (44, False), (45, False)):
            ctx, obs, ev = self.run_point(at=at, returned=returned)
            self.assertIsNone(assess(ctx, obs, ev, 'current_or_valid_prior').facts['value'])
        ctx, obs, ev = self.run_point(at=43)
        self.assertEqual(assess(ctx, obs, ev, 'current_or_valid_prior').facts['origin'],
                         'valid_prior_binding')

    def test_current_binding_and_parent_overlap_not_carried(self):
        ctx, obs, ev = self.run_point(at=41)
        self.assertIsNone(assess(ctx, obs, ev, 'current_or_valid_prior').facts['value'])
        ctx, obs, ev = self.run_point()
        ev['facts']['hypotheses'][0]['landmarks']['center']['first_reach_overlaps_raw_parent'] = True
        self.assertIsNone(assess(ctx, obs, ev, 'current_or_valid_prior').facts['value'])

    def test_foreign_binding_prefix_or_direction_rejected(self):
        ctx, obs, ev = self.run_point()
        for field, value in (('reaction_prefix_sha', 'bad'),
                             ('binding_context_key', 'bad'), ('side', 'short'),
                             ('center', 10.01)):
            wrong = deepcopy(ev); wrong['facts']['hypotheses'][0][field] = value
            with self.assertRaises(ValueError):
                assess(ctx, obs, wrong, 'current_or_valid_prior')

    def test_future_label_expected_bounds_and_missing_zero_rejected(self):
        ctx, obs, ev = self.run_point()
        wrong = deepcopy(ev); wrong['facts']['input_sha'] = 'future'
        with self.assertRaises(ValueError):assess(ctx, obs, wrong, 'current_only')
        wrong = deepcopy(obs); wrong['facts']['reference'] = 'A'
        with self.assertRaises(ValueError):assess(ctx, wrong, ev, 'current_only')
        wrong = deepcopy(obs); wrong['facts']['value'] = 0.
        with self.assertRaises(ValueError):assess(ctx, wrong, ev, 'current_only')
        bounded = Context.freeze(ctx.dataset, ctx.at, ctx.side, parent=(0, 40))
        with self.assertRaises(ValueError):assess(bounded, obs, ev, 'current_only')


if __name__ == '__main__':unittest.main()
