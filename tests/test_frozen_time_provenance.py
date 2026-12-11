"""A frozen replay must keep the source clock and reject altered input bars."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

import pandas as pd

from web.services.analysis import _rule_analyze_stock
from web.services.gt_replay import analyze_frozen_sample, frozen_frame


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


class FrozenTimeProvenanceTests(unittest.TestCase):
    def setUp(self):
        times = ['2026-10-01 '+t for t in ('10:30:00', '11:30:00', '12:30:00',
                                         '13:30:00', '14:30:00', '15:30:00', '16:00:00')]
        bars = [dict(id=i, time=t, Open=20+i/10, High=21+i/10,
                     Low=19+i/10, Close=20.2+i/10, Volume=100)
                for i, t in enumerate(times)]
        dataset = dict(schema_version=1, symbol='AAPL', market='us', period='1h',
                       timezone='America/New_York',
                       bar_time_convention='exchange_local_bar_end',
                       cutoff=times[-1], bars=bars)
        self.evidence = dict(dataset=dataset, sha256=digest(dataset))
        self.stock = dict(id='offline-test', symbol='AAPL', market='us',
                          symbol_name='Apple', kline_end_time=times[-1],
                          score_card_json=json.dumps(dict(input_evidence=self.evidence)))

    def frame(self):
        frame, evidence = frozen_frame(self.stock)
        self.assertEqual(evidence, self.evidence)
        return frame

    def analyze(self, frame, end=None):
        # No provided-frame path may fall back to prices or name lookup.
        with patch('web.services.analysis.fetch_kline', side_effect=AssertionError('network fallback')), \
                patch('web.services.analysis.get_stock_name', side_effect=AssertionError('name lookup')):
            return _rule_analyze_stock('AAPL', end or self.stock['kline_end_time'],
                                       frame=frame, symbol_name='Apple')

    def test_real_engine_preserves_exact_source_hash_clock_and_integer_encoding(self):
        frame = self.frame()
        result = self.analyze(frame)
        self.assertEqual(result['score_card']['input_evidence'], self.evidence)
        self.assertEqual(result['last_data_time'], self.stock['kline_end_time'])
        self.assertEqual(frame.attrs['_zq_frozen_input_evidence'], self.evidence)
        # The returned evidence is isolated from both caller and original stock.
        result['score_card']['input_evidence']['dataset']['timezone'] = 'changed'
        self.assertEqual(frame.attrs['_zq_frozen_input_evidence']['dataset']['timezone'],
                         'America/New_York')

    def test_tampered_prices_are_rejected_before_engine_or_chart(self):
        frame = self.frame()
        frame.iloc[-1, frame.columns.get_loc('Close')] += 0.5
        with patch('web.services.analysis.run_full_analysis') as engine:
            with self.assertRaisesRegex(ValueError, '数值与冻结输入不符'):
                self.analyze(frame)
            engine.assert_not_called()

    def test_cleaning_cannot_silently_forward_fill_frozen_prices(self):
        frame = self.frame()
        frame.iloc[1, frame.columns.get_loc('Close')] = float('nan')
        with patch('web.services.analysis.run_full_analysis') as engine:
            with self.assertRaisesRegex(ValueError, '数值与冻结输入不符'):
                self.analyze(frame)
            engine.assert_not_called()

    def test_source_metadata_tamper_and_requested_cutoff_change_are_rejected(self):
        frame = self.frame()
        frame.attrs['_zq_frozen_input_evidence']['dataset']['timezone'] = 'UTC'
        with self.assertRaisesRegex(ValueError, '来源指纹不符'):
            self.analyze(frame)
        with self.assertRaisesRegex(ValueError, '请求截止'):
            self.analyze(self.frame(), '2026-10-01 15:30:00')

    def test_truncated_or_shifted_frame_cannot_keep_the_old_fingerprint(self):
        with self.assertRaisesRegex(ValueError, '数量不符'):
            self.analyze(self.frame().iloc[:-1])
        frame = self.frame()
        frame.index = frame.index + pd.Timedelta(minutes=30)
        with self.assertRaisesRegex(ValueError, '时间与冻结输入不符'):
            self.analyze(frame)

    def test_unverified_frame_is_not_upgraded_to_exchange_close_semantics(self):
        frame = self.frame()
        frame.attrs = {}
        evidence = self.analyze(frame)['score_card']['input_evidence']
        self.assertEqual(evidence['dataset']['bar_time_convention'], 'provider_hourly_timestamp')
        self.assertNotIn('timezone', evidence['dataset'])
        self.assertNotEqual(evidence['sha256'], self.evidence['sha256'])

    def test_replay_path_verifies_instead_of_overwriting_wrong_output(self):
        with patch('web.services.gt_replay.replay_availability', return_value=(True, None)), \
                patch('web.services.analysis._rule_analyze_stock',
                      return_value={'score_card': {'input_evidence': {'wrong': True}}}):
            with self.assertRaisesRegex(ValueError, '拒绝事后覆盖'):
                analyze_frozen_sample(copy.deepcopy(self.stock), None)


if __name__ == '__main__':
    unittest.main()
