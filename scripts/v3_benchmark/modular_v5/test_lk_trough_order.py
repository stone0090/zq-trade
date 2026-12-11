from copy import deepcopy
import unittest
from .contracts import Context
from .lk_partial import partial
from .lk_trough_order import measure, FEATURE


def fixture(levels):
    close = [10., 8., 8., 8., 10., 12., 12., 12.]
    for value in levels:close += [value]*3+[12.]*3
    close += [12.]*4
    bars = [dict(time=str(i), Open=v-.05, High=v+.2, Low=v-.2, Close=v, Volume=1)
            for i, v in enumerate(close)]
    ds = dict(bars=bars, cutoff=bars[-1]['time'], symbol='SYNTH', market='test',
              period='1h', timezone='UTC')
    ctx = Context.freeze(ds, len(bars)-1, 'long')
    obs = partial(Context.freeze(ds, ctx.at, 'long', (0, ctx.at)))
    return ctx, obs


class TroughOrderTests(unittest.TestCase):
    def test_rising_falling_and_true_zero_preserve_original15(self):
        for levels, sign in (([9., 10., 11.], 1), ([11., 10., 9.], -1), ([10., 10., 10.], 0)):
            ctx, obs = fixture(levels); before = deepcopy(obs)
            result = measure(ctx, obs)
            self.assertEqual(result.status, 'measured')
            value = result.facts['value']
            self.assertTrue(value > 0 if sign > 0 else value < 0 if sign < 0 else value == 0)
            self.assertEqual({k:v for k,v in result.facts['observation']['facts'].items()
                              if k != FEATURE}, obs['facts'])
            self.assertEqual(obs, before)
            self.assertIsNone(result.grade)
            self.assertEqual(result.facts['shoulder_coordinates'], 'not_inferred')

    def test_one_trough_is_missing_not_measured_zero(self):
        ctx, obs = fixture([10.])
        r = measure(ctx, obs)
        self.assertEqual(r.status, 'missing_evidence')
        self.assertIsNone(r.facts['value'])

    def test_affine_and_long_short_mirror(self):
        ctx, obs = fixture([9., 10., 11.]); expected = measure(ctx, obs).facts['value']
        for scale, shift, side in ((7., 100., 'long'), (-1., 40., 'short')):
            ds = deepcopy(ctx.dataset)
            for b in ds['bars']:
                o,h,l,c = [b[k] for k in ('Open','High','Low','Close')]
                b.update(Open=scale*o+shift, High=max(scale*h+shift,scale*l+shift),
                         Low=min(scale*h+shift,scale*l+shift), Close=scale*c+shift)
            other = Context.freeze(ds,ctx.at,side)
            actual_obs = partial(Context.freeze(ds,ctx.at,side,tuple(obs['span'])))
            self.assertAlmostEqual(measure(other,actual_obs).facts['value'],expected,places=9)

    def test_future_changes_do_not_change_closed_measurement(self):
        ctx, obs = fixture([9., 10., 11.]); ds = deepcopy(ctx.dataset)
        ds['bars'].append(dict(time='future',Open=100.,High=101.,Low=99.,Close=100.,Volume=1))
        closed = Context.freeze(ds,ctx.at,'long')
        self.assertEqual(measure(ctx,obs),measure(closed,obs))

    def test_foreign_observation_label_and_expected_bounds_rejected(self):
        ctx, obs = fixture([9., 10., 11.])
        for key,value in (('head',obs['head']+1),('reference','A')):
            wrong=deepcopy(obs);wrong[key]=value
            with self.assertRaises((ValueError,AssertionError)):measure(ctx,wrong)
        wrong=deepcopy(obs);wrong['facts'][next(iter(wrong['facts']))]+=1
        with self.assertRaises(AssertionError):measure(ctx,wrong)
        bounded=Context.freeze(ctx.dataset,ctx.at,ctx.side,(0,ctx.at))
        with self.assertRaises(ValueError):measure(bounded,obs)


if __name__=='__main__':unittest.main()
