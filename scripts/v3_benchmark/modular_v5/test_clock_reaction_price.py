import unittest
from dataclasses import dataclass
from unittest.mock import patch
import numpy as np
from .contracts import Context
from . import clock_reaction_price as m


def dataset():
    highs=([8,9,12,9,8,9,12,9,8,9,12,9,8,9]*4)+[13]
    bars=[dict(time=str(i),Open=h-1.5,High=h,Low=h-2,Close=h-1.5,Volume=1) for i,h in enumerate(highs)]
    return dict(symbol='synthetic',period='1h',timezone='UTC',bars=bars,cutoff=bars[-1]['time'])


class TestClockReactionPrice(unittest.TestCase):
    def test_bound_price_and_closed_reactions(self):
        ds=dataset();c=Context.freeze(ds,56,'long');r=m.measure(c,[0,55])
        self.assertEqual(r.status,'measured');self.assertEqual(r.facts['selected_center'],12.)
        self.assertTrue(all(p<56 for p in r.facts['selected_pivots']));self.assertIsNone(r.grade)

    def test_missing_is_not_zero_or_a_negative_grade(self):
        c=Context.freeze(dataset(),56,'long');r=m.measure(c,None)
        self.assertEqual(r.status,'missing_evidence');self.assertIsNone(r.facts['value']);self.assertIsNone(r.grade)

    def test_supplied_or_future_parent_rejected(self):
        ds=dataset()
        with self.assertRaises(ValueError):m.assess(Context.freeze(ds,56,'long',[0,55]))
        with self.assertRaises(ValueError):m.measure(Context.freeze(ds,56,'long'),[0,56])

    def test_mirror_maps_actual_prices_and_preserves_fact(self):
        ds=dataset();old=m.measure(Context.freeze(ds,56,'long'),[0,55])
        for b in ds['bars']:
            o,h,l,c=(b[k] for k in ('Open','High','Low','Close'));b.update(Open=40-o,High=40-l,Low=40-h,Close=40-c)
        new=m.measure(Context.freeze(ds,56,'short'),[0,55])
        self.assertEqual(old.facts['value'],new.facts['value']);self.assertEqual(new.facts['selected_center'],40-old.facts['selected_center']);self.assertEqual(old.facts['selected_pivots'],new.facts['selected_pivots'])

    def test_later_bars_do_not_change_evidence(self):
        ds=dataset();a=m.measure(Context.freeze(ds,56,'long'),[0,55]);ds['bars'].append(dict(time='future',Open=0,High=1e9,Low=-1e9,Close=0,Volume=1))
        self.assertEqual(a,m.measure(Context.freeze(ds,56,'long'),[0,55]))

    def test_public_parent_is_produced_not_supplied(self):
        with patch.object(m,'parent_assess') as p:
            p.return_value.spans={'parent':[0,55]};r=m.assess(Context.freeze(dataset(),56,'long'))
        self.assertEqual(r.status,'measured');p.assert_called_once()

    def test_native_missing_mapping_keeps_original_sixteen_columns(self):
        old=np.zeros((1,16))
        with patch.object(m,'assess') as call:
            call.return_value.facts={'value':None};z=m.enrich(dataset(),[(56,'long',12,5)],old)
        np.testing.assert_array_equal(z[:,:16],old);self.assertTrue(np.isnan(z[0,-1]))

    def test_clock_install_retains_all_recipe9_wrappers(self):
        from .clock_reaction_price_benchmark import install_clock
        @dataclass
        class Base:
            original:tuple
            pt:object
        @dataclass
        class Envelope:
            previous:object
            variant:str
        base=Base(({'locator':object(),'untouched':object()},object()),object());b=base
        for name in ['v5','v7','v8','v9']:b=Envelope(b,name)
        x=np.zeros((1,16));prob=np.array([[.1,.9]]);new=install_clock(b,x,prob)
        for name in ['v9','v8','v7','v5']:
            self.assertEqual(new.variant,name);new=new.previous
        self.assertIs(new.pt,base.pt);self.assertIs(new.original[1],base.original[1]);self.assertIs(new.original[0]['untouched'],base.original[0]['untouched']);np.testing.assert_array_equal(new.original[0]['locator'].predict_proba(x),prob)
