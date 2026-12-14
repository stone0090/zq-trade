"""Long envelope checks with controlled swing confirmation clocks."""
import json
import os
from pathlib import Path
import runpy
import sys
import unittest
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace as NS
from unittest.mock import patch

from pandas import DataFrame

from core.analyzer.structure_cycles import SCALES, confirmed_swings

module = runpy.run_path(str(next(Path('core/rating_engine/vendor').rglob('short_platform.py'))))
review = module['envelope_review']


class EnvelopeTests(unittest.TestCase):
    def measure(self, touches, turns, split=30, end=110, short=False):
        bars = [dict(Open=9, Close=9, High=10 if i in touches else 9.5, Low=8)
                for i in range(end + 2)]
        side, level = 'long', (10, 11)
        if short:
            bars = [dict(Open=11, Close=11, High=12, Low=20 - bar['High']) for bar in bars]
            side, level = 'short', (9, 10)
        pivots = [(i, 'high' if short else 'low', t) for i, t in turns]
        with patch('core.gt_platform_evidence.confirmed_swings', return_value=(pivots, [1]*len(bars))):
            return review(bars, level, 0, split, end, side, pivots, lambda _: True)

    def test_001219_spacing_mirror(self):
        for short in (False, True):
            row = self.measure([15, 48, 84, 85, 89], [(30, 35), (60, 65)], short=short)
            self.assertEqual(row['rounds'], [15, 48, 84])
            self.assertIsNone(row['failure'])
            self.assertEqual(row['gaps'], [33, 36])

    def test_acm_active_97_bars(self):
        row = self.measure([8, 45, 80], [(20, 21), (62, 63)], end=96, split=66)
        self.assertIsNone(row['failure'])
        self.assertEqual(row['coverage'], 72 / 97)

    def test_603308_late_confirmation_and_launch(self):
        row = self.measure([140, 176, 182, 183, 184, 214], [(150, 155), (179, 185)], 160, 213)
        self.assertEqual(row['rounds'], [140, 176])
        self.assertEqual(row['count'], 'upper_bound')
        self.assertEqual(row['touches'][-1], [182, 184])

    def test_concentration_independent_of_ownership(self):
        row = self.measure([60, 80, 100], [(70, 75), (90, 95)], 70)
        self.assertIsNone(row['ownership'])
        self.assertEqual(row['distribution'], 'concentrated')
        self.assertIsNone(row['count'])

    def test_no_prefix(self):
        row = self.measure([31, 60, 100], [(40, 45), (80, 90)])
        self.assertEqual(row['failure'], 'no_prefix_return')
        self.assertIsNone(row['distribution'])

    @unittest.skipUnless(os.getenv('PT_RECEIPT'), 'requires targeted automatic replay')
    def test_frozen_controls(self):
        data = json.loads(Path(os.environ['PT_RECEIPT']).read_text())
        rows = {row['symbol']: row for row in data['cases']}
        for symbol, k, grade in [('001219', 481, 'A'), ('ACM', 495, 'B'), ('603308', 217, 'C')]:
            row = rows[symbol]
            self.assertEqual(row['candidate'], row['baseline'])
            self.assertEqual(row['candidate']['entry_bar'], k - 1)
            self.assertEqual(row['candidate']['grades']['pt'], grade)
        self.assertEqual(rows['TGLS']['candidate']['grades'],
                         dict(dl='S', pt='C', lk='A', sf='不适用', ty='不适用', dn='不适用'))

    def paired_proof(self, prefix_high, uncertain=False):
        # Only the first wick changes. The wide band always sees three visits.
        bars = [dict(Open=9, Close=9, High=9.5, Low=8) for _ in range(105)]
        for i in (10, 48, 84):
            bars[i]['High'] = prefix_high if i == 10 else 10.2
        bands = [((10, 11), dict(source='platform', center=10.5)),
                 ((9.9, 11.1), dict(source='boundary_search', center=10.5))]
        turns = [(30, 'low', 35), (60, 'low', 65)]
        swings = turns, [1]*len(bars)
        conflict = (patch('core.gt_platform_evidence.group_retests', return_value=(None, []))
                    if uncertain else nullcontext())
        with (patch('core.gt_platform_evidence.band_candidates', return_value=bands),
              patch('core.analyzer.structure_cycles.confirmed_swings', return_value=swings),
              patch('core.gt_platform_evidence.confirmed_swings', return_value=swings), conflict):
            return module['short_window_proof'](
                bars, (40, 99, 10.1, 11), 100, 102, 'long', 'US',
                dict(selected_structure=[40, 101], balance_envelope_96=[0, 101]), bool)

    def test_padding_only_prefix(self):
        for high, expected in ((9.95, 'padding_only_prefix'), (10, None)):
            with self.subTest(high=high):
                proof = self.paired_proof(high)
                wide = proof['parents'][0]['comparisons'][0]
                self.assertEqual(wide['rounds'], [10, 48, 84])
                self.assertEqual(wide['standard']['prefix'], [] if expected else [10])
                self.assertEqual(wide['failure'], expected)
                self.assertEqual('replacement' in proof, expected is None)

    def test_uncertain_alternative_blocks_rejection(self):
        self.assertIsNone(self.paired_proof(10, uncertain=True))

    def test_native_revision_precedes_rebind(self):
        proof = self.paired_proof(10)
        parent = dict(prediction=dict(bar=102, direction='long', entry_sha='frozen',
                                      grades=dict(dl='S', pt='A', lk='A')),
                      ty_observation=dict(launch=100), basis=dict(pt_mark=proof['mark']))
        engine = NS(observations=lambda *args: (NS(dataset='frozen'), {}, None, None))
        worker = NS(ty=NS(engine=engine), deps=NS(digest=str))
        market = dict(bars=[{}]*105, market='US')
        qualification = runpy.run_path(str(next(Path('core/rating_engine/vendor').rglob('gt_rating_qualification.py'))))
        scope = qualification['install'].__globals__
        scope['rescore_waiting_platform'] = lambda m, r, *args: r
        scope['platform_qualification'] = lambda *args: revised
        module['install'](qualification)
        with (patch.dict(module['qualify'].__globals__, short_window_proof=lambda *args: proof),
              patch.dict(module['qualify'].__globals__, rebind=self.fail)):
            for revised in (dict(parent, prediction=dict(parent['prediction'], grades={'pt': 'C'})),
                            dict(parent)):
                selected = scope['rescore_waiting_platform'](market, parent, worker, bool)
                self.assertIs(selected, parent)
                self.assertIs(scope['platform_qualification'](market, selected, worker, bool), revised)

    def test_rebind_full_chain(self):
        proof = self.paired_proof(10)
        price = proof['replacement']
        self.assertEqual((price['span'], price['band'], price['center']), ([0, 99], [9.9, 11.1], 10.5))
        entry = dict(bar=102, direction='long', entry_sha='frozen')
        grades = dict(dl='S', pt='A', lk='A', sf='2nd', ty='C', dn='不适用')
        before = dict(prediction=dict(entry, grades=grades), ty_observation=dict(entry, launch=100),
                      basis=dict(pt_mark=[40, 99, 10.1, 11]), ty_reason='old')
        market = dict(bars=[{}]*105, market='US')
        active, calls = [], []

        @contextmanager
        def bind(engine, worker, prediction, selected):
            self.assertEqual(selected, price)
            active.append(selected)
            try:
                yield
            finally:
                active.pop()

        def measure(bank, data, menu, point):
            self.assertEqual(point, (102, 'long'))
            self.assertEqual(menu, price)
            calls.append('DL/LK')
            return dict(entry, grades=dict(grades, lk='B'))

        def fixed(bank, data, menu, pred, edits):
            if active:
                self.assertEqual(edits, dict(pt='B', lk='B'))
                calls.append('PT')
            return dict(effective=True, result=dict(pred, grades=dict(pred['grades'], **edits)))

        def release(data, pred):
            self.assertEqual(active, [price])
            calls.append('SF')
            return dict(prediction=dict(pred, grades=dict(pred['grades'], sf='1st')),
                        sf_observation=dict(entry, sf='1st'))

        def tail(data, row):
            self.assertEqual(active, [price])
            calls.append('TY/DN')
            return dict(row, prediction=dict(entry, grades=dict(row['prediction']['grades'], ty='A', dn='S')),
                        ty_observation=dict(entry, ty='A', launch=100))

        engine = NS(observations=lambda *args: (NS(dataset='frozen'), {}, None, None),
                    menu=lambda data: active[0] if active else None)
        worker = NS(ty=NS(engine=engine, bank=None, sf=NS(rate=release)), rate=tail,
                    deps=NS(digest=str, at=measure, with_reference_letters=fixed,
                            threadpool_limits=lambda **kwargs: nullcontext()))

        def stage(name):
            def verify(data, row, current_worker, retained):
                if name == 'qualification' and not active:
                    self.assertIs(row, before)
                    calls.append('original')
                    return row
                self.assertEqual(active, [price])
                self.assertEqual(row['basis']['pt_mark'], [0, 99, 9.9, 11.1])
                calls.append(name)
                return row
            return verify

        qualification = runpy.run_path(str(next(Path('core/rating_engine/vendor').rglob('gt_rating_qualification.py'))))
        scope = qualification['install'].__globals__
        scope.update(use_selected_band=bind, rescore_waiting_platform=lambda m, r, *args: r,
                     rescore_reentered_parent=lambda m, r, *args: r,
                     platform_qualification=stage('qualification'), standard_tail=stage('standard_tail'))
        module['install'](qualification)
        upstream = NS(clock=NS(runtime=lambda: worker))
        runtime = {'rate': lambda: None}
        with (patch.dict(module['qualify'].__globals__, short_window_proof=lambda *args: proof),
              patch.dict(sys.modules, {'完整窗口介入': NS(upstream=upstream)}),
              patch.dict(runtime['rate'].__globals__, load_candidate=lambda: (lambda job: {'new': before}, None))):
            qualification['install'](runtime, stage('release'), bool)
            evaluate, _ = runtime['rate'].__globals__['load_candidate']()
            after = evaluate({'chart': market})['new']
        self.assertEqual(active, [])
        self.assertEqual(calls, ['original', 'DL/LK', 'PT', 'SF', 'TY/DN', 'qualification', 'release', 'standard_tail'])
        self.assertEqual(after['prediction'], dict(entry, grades=dict(
            dl='S', pt='B', lk='B', sf='1st', ty='A', dn='S')))
        self.assertEqual(after['basis']['pt_mark'], [0, 99, 9.9, 11.1])
        self.assertEqual(after['basis']['pt_rebind_reason'], 'no_prefix_return')
        self.assertEqual(after['basis']['changed_dimensions'], ['pt', 'lk', 'sf', 'ty', 'dn'])
        self.assertIsNone(after['ty_reason'])

    @unittest.skipUnless(os.getenv('PT_SNAPSHOT'), 'requires read-only GT snapshot')
    def test_frozen_tgls(self):
        from scripts.replay_pt_acceptance import connect, inventory, BASE
        path = Path(os.environ['PT_SNAPSHOT'])
        db = connect(path)
        self.addCleanup(db.close)
        market = inventory(db, path.parent, ('sqlite',), BASE, 'TGLS')[0]['market']
        bars = market['bars']
        turns = [p for p in confirmed_swings(DataFrame(bars[:334]), SCALES[-1])[0] if p[1] == 'low']
        original = (38.85199966430664, 38.987996673583986)
        alternative = (38.622, 38.922)
        for left in (204, 265):
            for level in (original, alternative):
                row = module['coarse_upper_bound'](bars, level, left, 333, 'long', turns, bool)
                if level == original:
                    self.assertEqual(row['touches'], [[274,274],[280,280],[293,293],[323,324],[329,329]])
                    self.assertEqual(row['possible_separators'], [285, 321])
                else:
                    self.assertEqual(row['possible_separators'], [251, 308] if left == 204 else [308])
        alt = review(bars, alternative, 204, 265, 333, 'long', turns, bool)
        self.assertEqual(alt['prefix'], [238])
        self.assertEqual(alt['count'], 'insufficient')
        proof = module['short_window_proof'](bars, (265, 333, *original), 334, 336, 'long',
                    market['market'], dict(selected_structure=[265,335], balance_envelope_96=[204,335]), bool)
        parent = proof['parents'][0]
        self.assertEqual(parent['original']['failure'], 'no_prefix_return')
        self.assertEqual(parent['comparisons'][0]['failure'], 'padding_only_prefix')


if __name__ == '__main__':
    unittest.main()
