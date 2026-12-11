import unittest
from unittest.mock import patch
from .contracts import Context,ModuleResult
from . import lk_departure_cutoff as m,lk_partial


def dataset():
    bars=[dict(time=str(i),Open=9.4,High=10.,Low=9.,Close=9.5,Volume=1) for i in range(21)]
    return dict(symbol='synthetic',period='1h',timezone='UTC',bars=bars,cutoff='20')


def price(ctx):
    return ModuleResult('pt',ctx.key,'fixture','measured',dict(selected_band=[10,11],selected_center=10.5,launch_hypothesis=18),dict(parent=[0,20])).validate(ctx)


class TestLKDepartureCutoff(unittest.TestCase):
    def test_unconfirmed_exit_can_retain_current_parent_without_grade(self):
        ds=dataset();blank=Context.freeze(ds,20,'long');e=m.measure(blank,price(blank));c=Context.freeze(ds,20,'long',[0,20]);old=Context.freeze(ds,20,'long',[0,17],18)
        with patch.object(m,'ORIGINAL_CUTOFF',return_value=old):r,t=m.choose_context(c,e,'conditional')
        self.assertEqual(r.parent,(0,20));self.assertIsNone(r.launch);self.assertTrue(t['applied']);self.assertIsNone(e.grade)

    def test_outside_close_and_failed_opening_gap_preserve_cutoff(self):
        for opened,closed in [(10.8,11.2),(11.4,10.7)]:
            ds=dataset();ds['bars'][18].update(Open=opened,Close=closed,High=11.5);blank=Context.freeze(ds,20,'long');e=m.measure(blank,price(blank));c=Context.freeze(ds,20,'long',[0,20]);old=Context.freeze(ds,20,'long',[0,17],18)
            with patch.object(m,'ORIGINAL_CUTOFF',return_value=old):r,t=m.choose_context(c,e,'conditional')
            self.assertIs(r,old);self.assertFalse(t['applied']);self.assertTrue(e.facts['departure_evidence_observed'])

    def test_already_outside_boundary_is_evidence(self):
        ds=dataset();ds['bars'][17].update(Close=11.2,High=11.3);c=Context.freeze(ds,20,'long');r=m.measure(c,price(c));self.assertTrue(r.facts['boundary_previous_close_beyond']);self.assertTrue(r.facts['departure_evidence_observed'])

    def test_missing_PT_does_not_invent_no_startup(self):
        ds=dataset();blank=Context.freeze(ds,20,'long');missing=ModuleResult('pt',blank.key,'fixture','missing_evidence',{},{});e=m.measure(blank,missing);c=Context.freeze(ds,20,'long',[0,20]);old=Context.freeze(ds,20,'long',[0,17],18)
        with patch.object(m,'ORIGINAL_CUTOFF',return_value=old):r,t=m.choose_context(c,e,'conditional')
        self.assertIs(r,old);self.assertEqual(e.status,'missing_evidence');self.assertNotIn('departure_evidence_observed',e.facts)

    def test_expected_bounds_and_other_object_rejected(self):
        ds=dataset();blank=Context.freeze(ds,20,'long')
        with self.assertRaises(ValueError):m.produce(Context.freeze(ds,20,'long',[0,20]),None)
        bad=ModuleResult('pt','different','fixture','measured',{},{});
        with self.assertRaises(ValueError):m.measure(blank,bad)

    def test_legacy_control_stays_exact(self):
        ds=dataset();blank=Context.freeze(ds,20,'long');e=m.measure(blank,price(blank));c=Context.freeze(ds,20,'long',[0,20]);old=Context.freeze(ds,20,'long',[0,17],18)
        with patch.object(m,'ORIGINAL_CUTOFF',return_value=old):r,t=m.choose_context(c,e,'legacy')
        self.assertIs(r,old);self.assertFalse(t['applied'])

    def test_future_prefix_and_positive_affine_evidence(self):
        ds=dataset();c=Context.freeze(ds,20,'long');a=m.measure(c,price(c));ds['bars'].append(dict(time='future',Open=0,High=1e9,Low=-1e9,Close=0,Volume=1));b=m.measure(Context.freeze(ds,20,'long'),price(c));self.assertEqual(a,b)
        scaled=dataset()
        for bar in scaled['bars']:
            for k in ('Open','High','Low','Close'):bar[k]=3*bar[k]+7
        c2=Context.freeze(scaled,20,'long');obj=price(c2);obj.facts.update(selected_band=[37,40],selected_center=38.5);z=m.measure(c2,obj);self.assertEqual(a.facts['state'],z.facts['state'])

    def test_scope_restores_on_exception(self):
        old=lk_partial.legacy_cutoff
        with self.assertRaises(RuntimeError):
            with m.candidate_scope(None,'conditional'):raise RuntimeError('sentinel')
        self.assertIs(lk_partial.legacy_cutoff,old)
