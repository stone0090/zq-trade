"""Legacy display repair uses only the exact saved input and rule coordinates."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.services.analysis_chart import saved_analysis_chart, restore_card
from core.serializer import scorecard_to_dict
from core.types import ScoreCard, StructureResult, PlatformResult, SqueezeResult, GradeScore


class SavedChartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.input = self.root / 'scan_evidence' / 'request' / 'input.png'
        self.input.parent.mkdir(parents=True)
        self.input.write_bytes(b'original model input')
        bars = [dict(id=i, time=f'2026-10-{i//24+1:02d} {i%24:02d}:00:00',
                     Open=10., High=11., Low=9., Close=10.5, Volume=100.) for i in range(100)]
        dataset = dict(symbol='TEST', market='us', bars=bars)
        card = ScoreCard(symbol='TEST', market='us',
                         dl_result=StructureResult(score=GradeScore.S, passed=True, kline_count=90,
                                                   structure_start_idx=10, structure_end_idx=99),
                         pt_result=PlatformResult(score=GradeScore.A, passed=True,
                                                  resistance_price=11, resistance_zone_low=10.8,
                                                  resistance_zone_high=11.2),
                         ty_result=SqueezeResult(score=GradeScore.A, passed=True, pending=False,
                                                 squeeze_start_idx=86, squeeze_end_idx=89, squeeze_length=4))
        saved = scorecard_to_dict(card)
        saved['input_evidence'] = dict(dataset=dataset, sha256=hashlib.sha256(json.dumps(
            dataset, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
        self.row = dict(symbol='TEST', symbol_name='测试', market='us', chart_path=str(self.input),
                        kline_end_time=bars[-1]['time'], score_card_json=json.dumps(saved))

    def test_render_actual_annotations_without_changing_input_or_result(self):
        from core.report.chart import _build_chart
        seen = []
        def build(frame, card):
            fig = _build_chart(frame, card)
            seen.extend(text.get_text() for text in fig.axes[0].texts)
            return fig
        before = copy.deepcopy(self.row)
        with patch('core.run_full_analysis', side_effect=AssertionError('must not re-score')), \
             patch('core.report.chart._build_chart', side_effect=build):
            path = saved_analysis_chart(self.row, self.root)
        self.assertTrue(any('DL 90K (S)' in text for text in seen), seen)
        self.assertTrue(any('TY' in text for text in seen), seen)
        self.assertTrue(any('11' in text for text in seen), seen)
        self.assertEqual(path.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(self.row, before)
        self.assertEqual(self.input.read_bytes(), b'original model input')
        with patch('core.report.chart._build_chart', side_effect=AssertionError('cache should be reused')):
            self.assertEqual(saved_analysis_chart(self.row, self.root), path)

    def test_corrupt_input_cannot_be_rendered(self):
        saved = json.loads(self.row['score_card_json'])
        saved['input_evidence']['dataset']['bars'][0]['Close'] = 999
        self.row['score_card_json'] = json.dumps(saved)
        with self.assertRaisesRegex(ValueError, '校验失败'):
            saved_analysis_chart(self.row, self.root)

    def test_cutoff_and_symbol_mismatch_cannot_be_rendered(self):
        for key, value in [('symbol', 'OTHER'), ('kline_end_time', '2026-10-10 00:00:00')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                saved_analysis_chart({**self.row, key:value}, self.root)

    def test_existing_annotated_chart_does_not_need_frozen_evidence(self):
        row = {'chart_path':str(self.root/'annotated.png')}
        self.assertEqual(saved_analysis_chart(row, self.root), self.root/'annotated.png')

    def test_chart_endpoint_repairs_legacy_input(self):
        from contextlib import contextmanager
        from unittest.mock import MagicMock
        from web.routes.stocks import get_chart
        from web import config
        connection = MagicMock()
        connection.execute.return_value.fetchone.return_value = self.row
        @contextmanager
        def db():
            yield connection
        with patch('web.routes.stocks.get_db', db), patch.object(config, 'CHARTS_DIR', self.root):
            response = get_chart('test')
            self.assertIn('display_repairs', str(response.path))
            self.assertEqual(Path(response.path).read_bytes()[:8], b'\x89PNG\r\n\x1a\n')

    def test_chart_endpoint_rejects_unverified_data_and_outside_paths(self):
        from contextlib import contextmanager
        from unittest.mock import MagicMock
        from fastapi import HTTPException
        from web.routes.stocks import get_chart
        from web import config
        connection = MagicMock()
        @contextmanager
        def db():
            yield connection
        for row, status in [({**self.row, 'score_card_json':'{}'},409),
                            ({**self.row, 'chart_path':'/private/input.png'},404)]:
            connection.execute.return_value.fetchone.return_value = row
            with patch('web.routes.stocks.get_db', db), patch.object(config, 'CHARTS_DIR', self.root), self.assertRaises(HTTPException) as raised:
                get_chart('test')
            self.assertEqual(raised.exception.status_code, status)

    def test_restore_preserves_pending_and_stored_coordinates(self):
        saved = json.loads(self.row['score_card_json'])
        saved['pt_result']['resistance_score'] = 'S'
        saved['ty_result']['pending'] = True
        restored = restore_card(saved)
        self.assertEqual(restored.pt_result.resistance_score, GradeScore.S)
        self.assertTrue(restored.ty_result.pending)
        self.assertEqual(restored.dl_result.structure_start_idx, 10)
        self.assertEqual(restored.ty_result.squeeze_end_idx, 89)
