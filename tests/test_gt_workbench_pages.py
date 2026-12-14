"""Offline page tests. TestClient is deliberately used without lifespan."""
from contextlib import closing
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient

from tests.test_gt_workbench import ACTIVE, FIRST, OLD, SECOND, receipt, seed
from web import config
from web.app import app
from web.services import gt_workbench


class WorkbenchPages(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'test.db'
        with closing(sqlite3.connect(self.db)) as conn:
            seed(conn)
        db_patch = patch.object(config, 'DB_PATH', self.db)
        db_patch.start()
        self.addCleanup(db_patch.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def page(self, path='/compare', **params):
        response = self.client.get(path, params=params)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('retryCsvSync', response.text)
        self.assertNotIn('service-status-bar', response.text)
        return response.text

    def test_stable_entry_points(self):
        root = self.client.get('/', follow_redirects=False)
        stable = self.client.get('/v1', follow_redirects=False)
        self.assertEqual((root.status_code, stable.status_code), (200, 200))
        self.assertEqual(root.text, stable.text)
        self.assertIn(f'V1 稳定版 <code>{ACTIVE[:12]}</code>', root.text)
        for path, label in (('/v1', 'V1 稳定版'), ('/v2', 'V2 只读预览'), ('/compare', '版本对照')):
            self.assertRegex(root.text, f'href="{path}"[^>]*>{label}')

    def test_readonly_compare(self):
        before = self.db.read_bytes()
        html = self.page()
        self.assertIn(ACTIVE[:12] + ' · 活动', html)
        self.assertIn('未计算 · 裸图', html)
        self.assertIn('V2 未计算，证据不足，无法判差', html)
        self.assertEqual(html.count('<td>未计算</td>'), 6)
        self.assertIn('独立参考标注 · 不参与判差', html)
        self.assertIn('/static/gt-workbench.js', html)
        self.assertEqual(html.count('data-wb-chart'), 2)
        self.assertEqual(html.count('data-entry="20"'), 1)
        self.assertEqual(html.count('data-band="[10, 11]"'), 1)
        bars = json.loads(re.search(r'id="wb-bars" type="application/json">(.*?)</script>', html)[1])
        self.assertEqual(len(bars), 20)
        self.assertTrue({'time', 'Open', 'High', 'Low', 'Close'} <= bars[0].keys())
        for path in ('/compare', '/v2'):
            self.page(path)
            for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
                self.assertEqual(self.client.request(method, path).status_code, 405)
        self.assertEqual(before, self.db.read_bytes())

    def test_navigation_and_modes(self):
        args = dict(q='TEST', market='us', sample=SECOND, release=OLD)
        html = self.page(mode='self', **args)
        self.assertNotIn('合成甲', html)
        self.assertIn('合成乙', html)
        self.assertIn('复用已存同一回执', html)
        self.assertEqual(html.count('data-entry="35"'), 2)
        self.assertIn('已核对项一致', html)
        query = f'?sample={SECOND}&q=TEST&market=us&release={OLD}'
        self.assertIn('href="/v2' + query + '"', unescape(html))
        self.assertIn('href="/compare' + query + '"', unescape(html))
        preview = self.page('/v2', mode='self', **args)
        self.assertEqual(preview.count('data-wb-chart'), 1)
        self.assertNotIn('data-entry=', preview)
        self.assertNotIn('首个确证差异', preview)
        self.assertIn('未计算', preview)

    def test_unknown_and_empty(self):
        for args in (dict(sample='unknown'), dict(q='"><script>bad()</script>'),
                     dict(sample=FIRST, market='us')):
            html = self.page(**args)
            self.assertIn('未找到样本', html)
            self.assertNotIn('data-wb-chart', html)
            self.assertNotIn('<script>bad()', html)

    def test_missing_and_failure(self):
        with patch.object(gt_workbench, 'read_v2', side_effect=RuntimeError):
            html = self.page()
            self.assertIn('回执读取失败', html)
            self.assertIn('V2 失败，证据不足，无法判差', html)
            self.assertEqual(html.count('<td>失败</td>'), 6)
        with patch.object(gt_workbench, 'read_v2', return_value={'version': 'V2'}):
            html = self.page()
            self.assertIn('V2 缺证，证据不足，无法判差', html)
            self.assertEqual(html.count('<td>缺证</td>'), 6)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE stocks SET score_card_json='{}'")
        html = self.page()
        self.assertIn('冻结', html)
        self.assertNotIn('data-wb-chart', html)

    def test_confirmed_difference(self):
        def changed(*args):
            row = receipt(*args)
            row['grades']['pt'] = 'A'
            return row

        with patch.object(gt_workbench, 'read_v2', changed):
            html = self.page()
        self.assertIn('B → A', html)
        self.assertIn('暂无标注', html)

    def test_same_grade_different_pt_band(self):
        def changed(*args):
            return dict(receipt(*args), pt_band=[10, 12])

        with patch.object(gt_workbench, 'read_v2', changed):
            html = self.page()
        self.assertIn('首个确证差异</strong> PT 价带 10 – 11 → 10 – 12', ' '.join(html.split()))
        row = html.split('<tr><th>PT</th>')[1].split('</tr>')[0]
        self.assertEqual(row.count('<strong>B</strong>'), 2)
        self.assertIn('<span class="same">一致</span> / <span class="different">不同</span>', row)
        for band in ('[10, 11]', '[10, 12]'):
            self.assertEqual(html.count(f'data-band="{band}"'), 1)


if __name__ == '__main__':
    unittest.main()
