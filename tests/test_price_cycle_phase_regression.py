"""Frozen geometry regressions; passing does not certify teacher methodology."""
import json
from pathlib import Path
import unittest

import pandas as pd
from core.analyzer.scorer import run_full_analysis


class PhaseRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = json.loads((Path(__file__).parent/'fixtures/price_cycle_phase_cases.json').read_text())
        cls.cards = {}
        for case in fixture['cases']:
            frame = pd.DataFrame(case['bars']).set_index('time')
            frame.index = pd.to_datetime(frame.index)
            cls.cards[case['symbol']] = run_full_analysis(
                frame, symbol=case['symbol'], market=case['market'], direction='auto')

    def test_coarse_scale_cannot_bridge_AVGO_intervening_release(self):
        self.assertGreaterEqual(self.cards['AVGO'].dl_result.structure_start_idx, 258)

    def test_guoyao_does_not_rejoin_the_pre_november_release(self):
        self.assertGreaterEqual(self.cards['600511'].dl_result.structure_start_idx, 208)

    def test_snow_retains_the_earlier_september_returns(self):
        self.assertLessEqual(self.cards['SNOW'].dl_result.structure_start_idx, 394)
        self.assertGreaterEqual(self.cards['SNOW'].pt_result.touch_count, 3)

    def test_old_EFOR_round_trip_cannot_justify_its_own_inclusion(self):
        self.assertGreaterEqual(self.cards['EFOR'].dl_result.structure_start_idx, 220)

    def test_ctri_deep_head_is_not_reduced_to_the_last_right_hand_range(self):
        self.assertLessEqual(self.cards['CTRI'].dl_result.structure_start_idx, 160)

    def test_jiadian_alternative_resistance_is_not_hidden_by_support(self):
        card = self.cards['000922']
        self.assertLessEqual(card.dl_result.structure_start_idx, 328)
        self.assertEqual(card.pt_result.platform_type, 'resistance')
        self.assertTrue(12 < card.pt_result.platform_price < 12.5)

    def test_shapu_keeps_the_august_unit_and_GPRE_uses_bearish_DN(self):
        self.assertLessEqual(self.cards['603168'].dl_result.structure_start_idx, 375)
        card = self.cards['GPRE']
        self.assertEqual(card.analysis_direction, 'short')
        self.assertEqual(card.dn_result.direction, 'bearish')
        self.assertEqual(card.pt_result.platform_type, 'support')


if __name__ == '__main__':
    unittest.main()
