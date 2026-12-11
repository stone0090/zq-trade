import unittest
from copy import deepcopy
from dataclasses import replace
from .contracts import Context
from .lk_partial import partial
from .lk_head_center_shift import measure,NAME,FEATURES


class HeadCenterShiftTest(unittest.TestCase):
    def fixture(self):
        close=[12.,11.,10.,9.,8.,9.,13.,14.,15.]
        ds=dict(bars=[dict(time=str(i),Open=c-.1,High=c+.2,Low=c-.2,Close=c) for i,c in enumerate(close)],cutoff='8')
        ctx=Context.freeze(ds,8,'long');obs=partial(Context.freeze(ds,8,'long',parent=[0,8]))
        return ctx,obs

    def test_one_value_appended_without_changing_old_facts_or_head(self):
        ctx,obs=self.fixture();r=measure(ctx,obs);after=r.facts['observation']
        self.assertEqual(tuple(after['facts']),FEATURES)
        for k,v in obs['facts'].items():self.assertEqual(after['facts'][k],v)
        self.assertEqual(after['head'],obs['head']);self.assertEqual(after['span'],obs['span'])
        self.assertEqual(after['head'],3) # Keep the old median3 tie choice, not the raw minimum4.
        self.assertAlmostEqual(r.facts['value'],2./r.facts['width'])

    def test_mirror_and_affine_preserve_scalar_and_old_scale_check(self):
        ctx,obs=self.fixture();value=measure(ctx,obs).facts['value']
        for a,b,side in [(7.,100.,'long'),(-1.,50.,'short')]:
            ds=deepcopy(ctx.dataset)
            for r in ds['bars']:
                o,h,l,c=[r[k] for k in ('Open','High','Low','Close')]
                r.update(Open=a*o+b,Close=a*c+b,High=max(a*h+b,a*l+b),Low=min(a*h+b,a*l+b))
            other=Context.freeze(ds,8,side);self.assertAlmostEqual(measure(other,obs).facts['value'],value)

    def test_confirmation_and_future_quotes_do_not_change_owned_measurement(self):
        ctx,obs=self.fixture();ds=deepcopy(ctx.dataset)
        for i in range(9,12):ds['bars'].append(dict(time=str(i),Open=100.,High=110.,Low=99.,Close=109.))
        later=Context.freeze(ds,11,'long')
        self.assertEqual(measure(ctx,obs).facts,measure(later,obs).facts)

    def test_missing_is_not_zero_and_reference_or_changed_window_rejected(self):
        ctx,obs=self.fixture();self.assertEqual(measure(ctx,None).status,'missing_evidence')
        with self.assertRaises(ValueError):measure(replace(ctx,parent=(0,8)),obs)
        bad=deepcopy(obs);bad['head']+=1
        with self.assertRaises(ValueError):measure(ctx,bad)


if __name__=='__main__':unittest.main()
