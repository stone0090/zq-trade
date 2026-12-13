"""Short-window PT controls. Optional integration inputs are local frozen data."""
import os
from pathlib import Path
import runpy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.rating_engine.config import RatingEngineConfig


def module(name):
    return runpy.run_path(str(RatingEngineConfig.vendored().patch_path(name)))


short = module('short_platform')
settled = module('qualification')['settled_platform_traversal']
disjoint = module('disjoint_protection')
disjoint['install'](short)


class Recovery(unittest.TestCase):
    def review(self, closes, mirror=False, end=None):
        rows = []
        for close in closes:
            row = dict(Open=9, High=9.5, Low=8, Close=9) if close == 9 else dict(
                Open=10.5, High=12, Low=10, Close=close)
            if mirror:
                row = dict(Open=21-row['Open'], High=21-row['Low'],
                           Low=21-row['High'], Close=21-row['Close'])
            rows.append(row)
        return short['recovery'](rows, (10, 11), 0, len(rows)-1 if end is None else end,
                                 'short' if mirror else 'long', settled)

    def test_interrupted_run_and_launch_cutoff(self):
        for mirror in (False, True):
            proof = self.review([9, 12, 12, 10, 9, 10, 9], mirror, end=3)
            self.assertEqual((proof['run'], proof['status'], proof['departures']),
                             ([1, 2], 'failed', []))
            self.assertEqual(proof['reset']['span'], [1, 3])

    def test_single_wick_ordinary_and_direct_launch(self):
        for mirror in (False, True):
            for closes in ([9, 12, 10], [9, 10, 10], [9, 10], [9, 12, 12]):
                self.assertIsNone(self.review(closes, mirror)['run'])
            self.assertEqual(self.review([9, 12, 10], mirror)['status'], 'insufficient')

    def test_independent_returns_require_confirmation(self):
        closes = [9, 12, 12, 10, 9, 10, 9, 9, 10, 9]
        for mirror in (False, True):
            with patch('core.gt_platform_evidence.group_retests',
                       return_value=([[[5, 5]], [[8, 8]]], [])):
                result = self.review(closes, mirror)
                self.assertEqual(result['departures'], [6, 9])
                self.assertEqual(result['status'], 'passed')
            with patch('core.gt_platform_evidence.group_retests', return_value=(None, [])):
                self.assertEqual(self.review(closes, mirror)['status'], 'insufficient')


    def test_failed_alternatives_use_native_control_and_stop_tail(self):
        grades = dict(dl='S', pt='B', lk='B', sf='2nd', ty='A', dn='A')
        point = dict(bar=228, direction='short', entry_sha='fixed', grades=grades)
        revised = dict(point, grades=dict(grades, pt='C', sf='不适用', ty='不适用', dn='不适用'))
        fixed = Mock(side_effect=[dict(effective=True, result=p) for p in (point, revised)])
        worker = Mock()
        worker.deps.with_reference_letters = fixed
        worker.deps.digest.return_value = 'fixed'
        worker.ty.engine.observations.return_value = (SimpleNamespace(dataset={}), {}, None, None)
        result = dict(prediction=point, ty_observation=dict(launch=228),
                      basis=dict(pt_mark=[176, 227, 5.105, 5.135]), ty_reason='old', dn_reason='old')
        proof = dict(interrupted=True, parents=[dict(original={}, comparisons=[dict(status='failed')])])
        qualify = short['qualify']
        with patch.dict(qualify.__globals__, short_window_proof=lambda *args: proof):
            changed = qualify(dict(bars=[], market='cn'), result, worker, None, settled, None)
        self.assertEqual(changed['prediction'], revised)
        self.assertEqual(fixed.call_count, 2)
        self.assertIsNone(changed['ty_reason'])
        self.assertIsNone(changed['dn_reason'])
        self.assertIsNone(changed['ty_observation']['launch'])


def evaluate_frozen(market):
    from core.rating_engine.pipeline import evaluate_market, build_runtime
    return evaluate_market(market, runtime=build_runtime(verify=False))


@unittest.skipUnless(os.getenv('PT_FROZEN_DIR'), 'requires a local replay snapshot')
class FrozenControls(unittest.TestCase):
    def test_300140_and_600332(self):
        from concurrent.futures import ProcessPoolExecutor
        import multiprocessing
        from scripts import replay_pt_acceptance as replay
        root = Path(os.environ['PT_FROZEN_DIR'])
        with replay.connect(root/'zqtrade.db') as db:
            rows = replay.inventory(db, root, ('sqlite',), replay.BASE, '300140,600332')
        for row in rows:
            with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context('spawn')) as pool:
                receipt = pool.submit(evaluate_frozen, row['market']).result()
            actual = replay.prediction(receipt)
            self.assertEqual(actual['entry_bar'], row['baseline']['entry_bar'])
            if row['symbol'] == '600332':
                self.assertEqual(actual, row['baseline'])
                self.assertEqual([actual['grades'][d] for d in replay.DIMS],
                                 ['S', 'C', 'B', '不适用', '不适用', '不适用'])
                continue
            selected = receipt['reselected_platform']
            self.assertEqual(selected['measured'], actual['grades'])
            self.assertEqual(receipt['basis']['pt_mark'], selected['span'] + selected['band'])
            self.assertEqual(actual['direction'], 'short')
            market = row['market']
            spans = dict(selected_structure=[176, 228], balance_envelope_32=[52, 228],
                         balance_envelope_64=[44, 228], balance_envelope_96=[0, 228])
            proof = short['qualify'].__globals__['short_window_proof'](
                market['bars'], [176, 227, 5.105, 5.135], 228, 228, 'short', 'cn', spans, settled)
            self.assertEqual(proof['disjoint']['band'], [5.035, 5.063])
            self.assertEqual(proof['parents'][0]['original']['run'], [223, 227])
            for parent, band in [(0, [5.077, 5.113]), (2, [5.076, 5.114])]:
                review = next(x for x in proof['parents'][parent]['comparisons'] if x['band'] == band)
                self.assertEqual(review['rounds'], [[[171, 172]], [[212, 212]]])
                self.assertEqual(review['status'], 'passed')
