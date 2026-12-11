"""Replay cannot silently include a not-yet-closed hour or substitute changing data."""
import copy
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import pandas as pd
from scripts.replay_gt_calibration import load_input, sha


class ReplayInputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'bars.csv'
        frame = pd.DataFrame({'Open':[10.,10.,10.], 'High':[11.,11.,15.],
                              'Low':[9.,9.,9.], 'Close':[10.,10.,14.], 'Volume':[100.,100.,100.]},
                             index=pd.to_datetime(['2026-10-01 10:30','2026-10-01 11:30','2026-10-01 12:30']))
        frame.to_csv(self.path)
        self.row = {'market':'us','cutoff':'2026-10-01T11:30:00-04:00',
                    'data':{'path':str(self.path),'sha256':sha(self.path),'time_label':'end',
                            'period':'1h','timezone':'America/New_York'}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_completed_data_at_exchange_cutoff_enters_engine(self):
        data = load_input(self.row)
        self.assertEqual(len(data),2)
        self.assertEqual(data['High'].max(),11.)
        self.assertEqual(str(data.index[-1]),'2026-10-01 11:30:00')
        utc = copy.deepcopy(self.row); utc['cutoff']='2026-10-01T15:30:00Z'
        pd.testing.assert_frame_equal(data,load_input(utc))

    def test_unconverted_open_labels_and_naive_cutoff_are_rejected(self):
        open_labels = copy.deepcopy(self.row);open_labels['data']['time_label']='start'
        with self.assertRaisesRegex(ValueError,'开盘时间标签'):load_input(open_labels)
        naive = copy.deepcopy(self.row);naive['cutoff']='2026-10-01 11:30:00'
        with self.assertRaisesRegex(ValueError,'含时区'):load_input(naive)

    def test_source_tamper_and_missing_exact_end_bar_are_not_silently_accepted(self):
        bad = copy.deepcopy(self.row);bad['cutoff']='2026-10-01T11:45:00-04:00'
        with self.assertRaisesRegex(ValueError,'实际收盘K线'):load_input(bad)
        self.path.write_bytes(self.path.read_bytes()+b'\n')
        with self.assertRaisesRegex(ValueError,'SHA'):load_input(self.row)

    def test_out_of_scope_market_or_intrabar_period_cannot_enter_hourly_entry(self):
        for change in ('market','period'):
            row = copy.deepcopy(self.row)
            if change=='market':row['market']='crypto'
            else:row['data']['period']='15m'
            with self.assertRaises(ValueError):load_input(row)

    def test_clean_chart_contains_no_algorithm_answer_text(self):
        from core.report.chart import _build_chart
        from core.types import ScoreCard
        import matplotlib.pyplot as plt
        frame=load_input(self.row)
        card=ScoreCard(symbol='TEST',conclusion_lines=['看多：DLS/PTA'],position_size='1R')
        fig=_build_chart(frame,card,show_summary=False)
        try:
            self.assertEqual([text.get_text() for text in fig.texts],[])
        finally:
            plt.close(fig)

    def test_version_replay_rejects_snapshot_changed_after_form_loaded(self):
        from web.services.gt_rule_versions import replay

        output = Path(self.tmp.name) / 'replays'
        with patch('web.services.gt_rule_versions.read_snapshot', return_value={'sha256': 'new'}), \
                patch('web.services.gt_rule_versions.run_worker') as worker:
            with self.assertRaisesRegex(ValueError, '冻结行情已变更'):
                replay(Path('test.db'), Path('.'), output, 'sample', 'V1', expected_sha='old')
        worker.assert_not_called()
        self.assertFalse(output.exists())

    def test_legacy_ny_replay_uses_only_bars_ending_by_frozen_cutoff(self):
        from web.services.gt_rule_versions import legacy_us_closed_prefix

        times = ['2026-03-09 09:30:00', '2026-03-09 14:30:00', '2026-03-09 15:30:00']
        bars = [{'id': idx, 'time': time, 'Close': idx + 10} for idx, time in enumerate(times)]
        original = {
            'sha256': 'original',
            'dataset': {'market': 'us', 'timezone': 'America/New_York', 'cutoff': times[-1],
                        'bar_time_convention': 'provider_hourly_timestamp', 'bars': bars},
            'historical_source': {'kind': 'legacy_local_hourly_cache'},
        }
        frame = pd.DataFrame(bars, index=pd.to_datetime(times))

        derived = legacy_us_closed_prefix(original, frame)

        self.assertEqual([row['time'] for row in derived['dataset']['bars']],
                         ['2026-03-09 10:30:00', '2026-03-09 15:30:00'])
        self.assertEqual([row['Close'] for row in derived['dataset']['bars']], [10, 11])
        self.assertEqual(derived['dataset']['cutoff'], times[-1])
        self.assertEqual(len(original['dataset']['bars']), 3)
        self.assertEqual(derived['historical_source']['original_frozen_sha256'], 'original')
        self.assertIs(legacy_us_closed_prefix(original, frame.drop(frame.index[1])), original)


if __name__=='__main__':
    unittest.main()
