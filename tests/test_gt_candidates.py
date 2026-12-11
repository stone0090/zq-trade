"""Candidate imports stay separate from human labels and cannot approve GT."""
import base64
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from web import config
from web.app import app
from web.services import gt_candidates as service


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / 'gt-candidates'
        frame = self.base / 'frame.png'
        frame.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jfl8AAAAASUVORK5CYII='))
        audio = self.base / 'audio.m4a'
        audio.write_bytes(b'unit-test-audio-not-semantic-evidence')
        self.package = {'schema': service.SCHEMA, 'episode': '2026-10-03', 'case_count': 1,
                        'formal_GT_approved_count': 0, 'blind_ready_count': 0,
                        'cases': [{'id': 'W20261003-C001', 'symbol': None, 'market': None,
                                   'direction': None, 'period': None, 'market_cutoff_time': None,
                                   'case_category': '条件性', 'teacher_conclusion_from_existing_ASR': '等待条件',
                                   'mode_or_intent_subtype': None, 'dimensions': ['TY'], 'reasons': ['条件未出现'],
                                   'experience_conditions': [], 'video_range_seconds': [1, 3], 'judgment_seconds': [2, 3],
                                   'chart_observed_cursor_time': None, 'ASR_quotation_status': '机器转写待核听',
                                   'ASR_quotation_as_written': '条件还没有出来', 'judgment_ASR_context': [],
                                   'additional_limits': ['无精确截止'],
                                   'original_frame': {'path': str(frame), 'sha256': service.sha(frame), 'actual_s': 2},
                                   'GT_qualification': {'formal_GT_approved': False, 'blind_test_ready': False, 'blind_limit': ['未来走势可见']},
                                   'local_evidence': {'source_video': 'local.mp4', 'source_sha256': 'a' * 64,
                                                      'ASR_file': 'local.jsonl', 'ASR_sha256': 'b' * 64,
                                                      'audio_clip_receipt': {'path': str(audio), 'sha256': service.sha(audio)}}}]}
        self.source = self.base / 'source.json'
        self.write()
        self.patch = patch.object(config, 'DATA_DIR', self.base)
        self.patch.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def write(self):
        self.source.write_text(json.dumps(self.package, ensure_ascii=False), encoding='utf-8')

    def test_import_idempotent_private_assets_and_routes(self):
        first = service.import_package(self.source, root=self.root)
        self.assertFalse(first['already_imported'])
        second = service.import_package(self.source, root=self.root)
        self.assertTrue(second['already_imported'])
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(len(list(self.root.glob('*/manifest.json'))), 1)
        ident = first['id']
        self.assertEqual(self.client.get('/api/gt-candidates').json()['packages'][0]['case_count'], 1)
        self.assertEqual(self.client.get('/api/gt-candidates/' + ident).json()['blind_ready_count'], 0)
        page = self.client.get('/annotations/candidates/' + ident)
        self.assertEqual(page.status_code, 200)
        self.assertIn('尚未按真实OHLC重绘', page.text)
        self.assertIn('未确认', page.text)
        self.assertIn('GT库', self.client.get('/annotations').text)
        self.assertEqual(self.client.get(f'/api/gt-candidates/{ident}/cases/W20261003-C001/assets/frame').status_code, 200)
        self.assertEqual(self.client.get(f'/api/gt-candidates/{ident}/cases/W20261003-C001/assets/audio').status_code, 200)
        self.assertEqual(self.client.post('/api/gt-candidates/' + ident + '/approve').status_code, 404)

    def test_sha_rejection_has_no_partial_import(self):
        for kind in ('frame', 'audio'):
            package = copy.deepcopy(self.package)
            if kind == 'frame': self.package['cases'][0]['original_frame']['sha256'] = '0' * 64
            else: self.package['cases'][0]['local_evidence']['audio_clip_receipt']['sha256'] = '0' * 64
            self.write()
            with self.assertRaisesRegex(ValueError, 'SHA'): service.import_package(self.source, root=self.root)
            self.package = package
        self.assertFalse(self.root.exists())

    def test_bad_schema_duplicates_and_claimed_approval_rejected(self):
        original = copy.deepcopy(self.package)
        mutations = [lambda p: p.update(schema='wrong'),
                     lambda p: (p['cases'].append(copy.deepcopy(p['cases'][0])), p.update(case_count=2)),
                     lambda p: p['cases'][0]['GT_qualification'].update(formal_GT_approved=True)]
        for mutate in mutations:
            self.package = copy.deepcopy(original); mutate(self.package); self.write()
            with self.assertRaises(ValueError): service.import_package(self.source, root=self.root)

    def test_paths_tamper_and_symlink_blocked(self):
        result = service.import_package(self.source, root=self.root)
        ident = result['id']
        for wrong in ('../outside', '..', '/tmp/outside'):
            with self.assertRaises(ValueError): service.asset(wrong, 'W20261003-C001', 'frame', root=self.root)
        with self.assertRaises(ValueError): service.asset(ident, '../outside', 'frame', root=self.root)
        with self.assertRaises(ValueError): service.asset(ident, 'W20261003-C001', 'package.json', root=self.root)
        target = service.asset(ident, 'W20261003-C001', 'frame', root=self.root)
        target.write_bytes(b'tampered')
        self.assertEqual(self.client.get(f'/api/gt-candidates/{ident}/cases/W20261003-C001/assets/frame').status_code, 404)
        with self.assertRaises(ValueError): service.import_package(self.source, root=self.root)

    def test_independent_evaluation_bound_and_labels_unchanged(self):
        database = self.base / 'labels.db'
        with sqlite3.connect(database) as conn:
            conn.execute('CREATE TABLE labels(id TEXT PRIMARY KEY, reason TEXT)')
            conn.execute("INSERT INTO labels VALUES('original','human judgement')")
        before = database.read_bytes()
        csv = self.base / 'labeled_cases.csv'; csv.write_bytes(b'original csv\n')
        evaluation = {'schema': 'gt-candidate-visual-evaluation-v1', 'package_sha256': service.sha(self.source),
                      'summary': {'reviewed': 1}, 'cases': [{'case_id': 'W20261003-C001', 'verdict': '条件性', 'summary': '不能视为已触发', 'blockers': ['未核听']}]}
        evaluation_path = self.base / 'evaluation.json'; evaluation_path.write_text(json.dumps(evaluation))
        result = service.import_package(self.source, root=self.root, evaluation_path=evaluation_path)
        page = self.client.get('/annotations/candidates/' + result['id'])
        self.assertEqual(page.status_code, 200); self.assertIn('不能视为已触发', page.text)
        self.assertEqual(database.read_bytes(), before); self.assertEqual(csv.read_bytes(), b'original csv\n')
        evaluation['package_sha256'] = '0' * 64; evaluation_path.write_text(json.dumps(evaluation))
        with self.assertRaises(ValueError): service.import_package(self.source, root=self.root, evaluation_path=evaluation_path)

    def test_removed_video_routes_stay_removed(self):
        for route in ('/video-case-review', '/video-research', '/api/video-case-review/status'):
            self.assertEqual(self.client.get(route).status_code, 404)
        self.assertFalse(any('video' in getattr(r, 'path', '') for r in app.routes))

    def test_cn_us_scope_excludes_other_markets_and_keeps_holding_separate(self):
        prototype = copy.deepcopy(self.package['cases'][0])
        self.package['cases'] = []
        for index, (market, symbol, category) in enumerate([
            ('A股', '301525', '反例'), ('美股', 'TDAY', '正例'),
            ('A股', '688023', '持仓动作反例'), ('加密永续', 'PAUSEDUSDT.P', '反例'),
        ], 1):
            case = copy.deepcopy(prototype)
            case.update(id=f'W20261003-C{index:03d}', market=market, symbol=symbol, case_category=category)
            self.package['cases'].append(case)
        self.package['case_count'] = 4
        self.write()
        imported = service.import_package(self.source, root=self.root)
        packet = self.root / imported['id'] / 'package.json'
        frozen = packet.read_bytes()
        scoped = service.scoped_view(service.detail(imported['id'], root=self.root), 'cn-us')
        self.assertEqual(scoped['case_count'], 4)
        self.assertEqual(scoped['visible_case_count'], 3)
        self.assertEqual(scoped['excluded_case_count'], 1)
        self.assertEqual(scoped['visible_evaluation_summary']['counts']['持仓动作（单独校核）'], 1)
        self.assertEqual(scoped['visible_evaluation_summary']['counts']['开仓或条件讨论'], 2)
        page = self.client.get('/annotations/candidates/' + imported['id'] + '?scope=cn-us')
        self.assertEqual(page.status_code, 200)
        self.assertNotIn('PAUSEDUSDT.P', page.text)
        self.assertIn('688023', page.text)
        self.assertEqual(packet.read_bytes(), frozen)
        self.assertEqual(self.client.get('/api/gt-candidates/' + imported['id'] + '?scope=crypto').status_code, 422)


if __name__ == '__main__':
    unittest.main()
