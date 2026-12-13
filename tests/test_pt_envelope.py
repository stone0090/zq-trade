"""Long envelope checks with controlled swing confirmation clocks."""
import json
import os
from pathlib import Path
import runpy
import unittest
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

    def test_independent_alternative_blocks_rejection(self):
        proof = module['short_window_proof']
        bands = [((10, 11), dict(source='platform', center=10.5)),
                 ((9.9, 11.1), dict(source='boundary_search', center=10.5))]
        valid = dict(failure=None, reset=None, upper_rounds=3, required=3, prefix=[10])
        original = dict(valid, failure='no_prefix_return', prefix=[])
        for state in (None, 'insufficient'):
            alternate = dict(valid, failure=state)
            with patch('core.gt_platform_evidence.band_candidates', return_value=bands), \
                    patch('core.analyzer.structure_cycles.confirmed_swings', return_value=([], [])), \
                    patch.dict(proof.__globals__, envelope_review=lambda bars, level, *args:
                               original if level == (10.1, 11) else alternate):
                self.assertIsNone(proof([{}]*105, (40, 99, 10.1, 11), 100, 102, 'long', 'US',
                                        dict(selected_structure=[40,101], balance_envelope_96=[0,101]), bool))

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
