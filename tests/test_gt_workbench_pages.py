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
from web.services import gt_ai_labels as ai, gt_holdout, gt_workbench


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
        self.members = [dict(id='excluded', market_sha='0' * 64)]
        self.membership = self.enterContext(patch.object(gt_holdout, 'membership', return_value=self.members))
        self.enterContext(patch.object(config, 'CHARTS_DIR', self.db.parent))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def page(self, path='/compare', **params):
        response = self.client.get(path, params=params)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('retryCsvSync', response.text)
        self.assertNotIn('service-status-bar', response.text)
        return response.text

    api = '/api/gt/compare/ai'

    def install_ai(self, prompt='p1'):
        entry = gt_workbench.build_workbench(self.db, sample=FIRST)['left']['entry']
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE tags(id, name)")
            conn.execute("INSERT INTO tags VALUES(1,'训练集')")
            conn.execute("CREATE TABLE stock_tags(stock_id, tag_id)")
            conn.execute("INSERT INTO stock_tags VALUES(?,1)", (FIRST,))
            columns = ','.join(d+'_'+f for d in gt_workbench.DIMS for f in ('grade','note'))
            conn.execute(f'CREATE TABLE labels(stock_id,{columns},verdict,reason,created_at,updated_at)')
            conn.execute("INSERT INTO labels(stock_id,pt_grade,reason) VALUES(?,'A','<old>')", (FIRST,))
            ai.migrate(conn)
            for version in ('trial', 'other'):
                ai.register_version(conn, version, model='synthetic', prompt_version=prompt if version == 'trial' else 'p1',
                                    prompt_sha='a'*64, rules_sha='b'*64)
            ai.record_attempt(conn, FIRST, 'trial', entry, holdout=self.members,
                              grades=dict(pt='C', dl='S', lk='S', sf='不适用', ty='不适用', dn='不适用'),
                              evidence=dict(bar_numbers=[1, 20], reason='<proof>'))
        return entry

    def reference(self, **params):
        response = self.client.get(self.api, params=dict({'sample': FIRST, 'ai_version': 'trial'}, **params))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_api_validation_and_unmigrated(self):
        before = self.db.read_bytes()
        for args in ({}, dict(sample=FIRST), dict(ai_version='trial'),
                     dict(sample=' ', ai_version='trial'), dict(sample=FIRST, ai_version=' '),
                     dict(sample=FIRST, ai_version='trial', release='bad')):
            self.assertEqual(self.client.get(self.api, params=args).status_code, 422)
        self.assertEqual(self.client.get(self.api, params=dict(sample='missing', ai_version='x')).status_code, 404)
        for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            self.assertEqual(self.client.request(method, self.api).status_code, 405)
        result = self.reference()
        self.assertIsNone(result['legacy']['labels'])
        self.assertEqual(result['v1']['status'], 'missing_evidence')
        self.assertEqual(result['v2']['status'], 'missing_evidence')
        self.assertEqual(before, self.db.read_bytes())

    def test_ai_readonly(self):
        entry = self.install_ai()
        before = self.db.read_bytes()
        default = self.page()
        self.membership.assert_not_called()
        self.assertIn('&lt;old&gt;', default)
        self.assertNotIn('&lt;proof&gt;', default)
        result = self.reference(release=OLD)
        self.assertEqual(set(result), set('sample ai_version input_sha cutoff release legacy v1 v2'.split()))
        self.assertEqual(result['release'], OLD)
        self.assertEqual(result['input_sha'], entry['input_sha'])
        self.assertEqual(result['v1']['entry'], entry)
        self.assertEqual(result['v1']['status'], 'computed')
        self.assertEqual(result['v2']['status'], 'missing_evidence')
        self.assertIsNone(result['legacy']['version'])
        self.assertIsNone(result['legacy']['entry'])
        self.assertEqual(result['legacy']['labels']['pt_grade'], 'A')
        self.assertNotIn('"bars"', json.dumps(result))
        html = self.page(sample=FIRST, ai_version='trial', q='甲', market='cn')
        for token in ('&lt;proof&gt;', 'K1、K20', 'ai_version=trial', 'a'*64,
                      'V2 未计算，证据不足，无法判差', 'DL S', 'PT C', 'LK S', 'SF 不适用', 'TY 不适用', 'DN 不适用', '已计算'):
            self.assertIn(token, html)
        self.assertNotIn('<proof>', html)
        self.assertEqual(before, self.db.read_bytes())

    def test_pilot_warning_and_missing_reference(self):
        self.install_ai(prompt='gt-blind-p1')
        warning = '旧试点规则曾允许 DL=A/B，仅供追溯，不作为验收依据'
        read = ai.read_reference

        def missing(*args, **kwargs):
            ref = read(*args, **kwargs)
            if ref['status'] == 'computed':
                ref.update(status='missing_evidence', reason='<脱敏原因>')
                ref['grades']['dl'] = 'B'
                ref['attempts'][-1]['status'] = 'missing_evidence'
            return ref

        with patch.object(ai, 'read_reference', missing):
            html = self.page(sample=FIRST, ai_version='trial')
        self.assertIn(warning, html)
        self.assertIn('&lt;脱敏原因&gt;', html)
        self.assertNotIn('DL B', html)
        self.assertNotIn('&lt;proof&gt;', html)
        self.assertIn('&lt;old&gt;', html)
        self.assertNotIn(warning, self.page(sample=FIRST, ai_version='other'))

    def test_single_self_reference_and_missing_entry(self):
        self.install_ai()
        with patch.object(ai, 'read_reference', wraps=ai.read_reference) as read:
            html = self.page(mode='self', sample=FIRST, ai_version='trial')
            self.assertEqual(html.count('&lt;proof&gt;'), 1)
            read.assert_called_once()
            read.reset_mock()
            self.membership.reset_mock()
            page = gt_workbench.build_workbench(self.db, sample=SECOND, ai_version='trial')
            for side in ('v1', 'v2'):
                self.assertEqual(page[side]['status'], 'missing_evidence')
            read.assert_not_called()
            self.membership.assert_not_called()

    def test_exact_binding(self):
        entry = self.install_ai()
        for version in ('other', 'unknown'):
            self.assertEqual(self.reference(ai_version=version)['v1']['status'], 'not_computed')

        def opposite(*args):
            return dict(receipt(*args), entry=dict(entry, direction='short'))

        with patch.object(gt_workbench, 'read_v2', opposite):
            self.assertEqual(self.reference()['v2']['status'], 'not_computed')
            with closing(sqlite3.connect(self.db)) as conn, conn:
                ai.record_attempt(conn, FIRST, 'trial', dict(entry, direction='short'),
                                  holdout=self.members, reason='<timeout>')
            result = self.reference()
            self.assertEqual(result['v1']['status'], 'computed')
            self.assertEqual(result['v2']['status'], 'failed')
            self.assertIn('&lt;timeout&gt;', self.page(ai_version='trial'))
        with patch.object(gt_workbench, 'read_v2', receipt):
            self.assertEqual(self.reference()['v2']['status'], 'computed')
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE gt_current_ratings SET source_sha=?", ('9'*64,))
        with patch.object(gt_workbench, 'read_v2', receipt):
            result = self.reference()
            self.assertEqual(result['v1']['status'], 'missing_evidence')
            self.assertEqual(result['v2']['status'], 'computed')
        self.membership.return_value = []
        with patch.object(gt_workbench, 'read_v2', receipt):
            self.assertEqual(self.reference()['v2']['status'], 'missing_evidence')
        self.membership.return_value = [dict(id=FIRST, market_sha=entry['input_sha'])]
        with patch.object(gt_workbench, 'read_v2', receipt):
            self.assertEqual(self.reference()['v2']['status'], 'missing_evidence')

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
        self.assertIn('历史 labels 表缺失', html)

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
