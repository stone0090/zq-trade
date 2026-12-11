import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from web import config
from web.app import app
from web.database import init_db
from web.services.gt_holdout import batch_dir, publish, membership
from scripts.v3_benchmark.gt_development_scope import select_rows


class TestHoldout(unittest.TestCase):
    def test_gated_membership_and_versioned_gt_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'source'
            src.mkdir()
            ident = str(uuid4())
            member = dict(id=ident, market_sha='1'*64)
            grades = dict(dl='C')
            card = dict(id=ident, symbol='SYNTHETIC-HOLDOUT', market='us', cutoff='2025-01-02',
                        grades=grades, notes={'dl':'测试备注'}, opportunity_group='近两周没机会', chart='chart.png')
            for name, row in [('exclusion',member), ('catalog',card)]:
                (src/(name+'.json')).write_text(json.dumps(dict(batch_id='01',sample_usage='test',cases=[row])))
            (src/'chart.png').write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(32))
            with patch.multiple(config, DATA_DIR=root, DB_PATH=root/'library.db', LABELED_CASES_CSV=root/'labels.csv',
                                SCHEDULER_ENABLED=False, IMPORT_LABELED_CASES=False):
                init_db()
                result = publish(src)
                self.assertEqual(publish(src), result)
                self.assertEqual(membership(), [member])
                client = TestClient(app)
                self.assertEqual(client.get('/api/stocks').json()['total'], 0)
                self.assertNotIn(card['symbol'], client.get('/api/export').text)
                library = client.get('/annotations').text
                test_list = client.get('/annotations/test-set').text
                for page in (library, test_list):
                    self.assertIn('id="tag-chips"', page)
                    self.assertIn('id="stock-tbody"', page)
                    self.assertIn('训练集', page)
                    self.assertIn('验证集', page)
                    self.assertIn('测试集', page)
                    self.assertNotIn('aria-label="样本用途"', page)
                self.assertNotIn(card['symbol'], library)
                self.assertIn('id="export-link"', test_list)
                merged = client.get('/api/stocks?include_test=true').json()
                self.assertEqual(merged['total'], 1)
                self.assertEqual(merged['items'][0]['id'], ident)
                self.assertIn(card['symbol'], client.get('/api/export?include_test=true').text)
                self.assertEqual(client.get('/api/stocks?include_test=true&tag=训练集').json()['total'], 0)
                self.assertNotIn(card['symbol'], client.get('/annotations/test-set?group=other').text)
                detail = f'/annotations/test-set/01/{ident}'
                sealed = {name: (batch_dir('01') / name).read_bytes() for name in ('catalog.json', 'exclusion.json')}
                page = client.get(detail).text
                self.assertIn('id="label-form"', page)
                self.assertEqual(merged['items'][0]['human_gt']['dl_note'], '测试备注')
                self.assertNotIn('原封存标注', page)
                self.assertIn('id="human-review-form"', page)
                body = {'revision': 0, 'dl_grade': 'A', 'dl_note': '第一条修订'}
                saved = client.post(detail + '/label', json=body)
                self.assertEqual(saved.status_code, 200)
                self.assertEqual(saved.json()['revision'], 1)
                self.assertEqual(client.post(detail + '/label', json=body).status_code, 409)
                body.update(revision=1, dl_note='第二条修订')
                self.assertEqual(client.post(detail + '/label', json=body).json()['revision'], 2)
                body.update(revision=2, dl_grade='X')
                self.assertEqual(client.post(detail + '/label', json=body).status_code, 422)
                self.assertEqual(client.post(f'/annotations/test-set/01/{uuid4()}/label', json={'revision': 0}).status_code, 404)
                page = client.get(detail).text
                self.assertIn('第一条修订', page)
                self.assertIn('第二条修订', page)
                self.assertIn('修订历史（2）', page)
                current = client.get('/api/stocks?include_test=true').json()['items'][0]
                self.assertEqual(current['human_gt']['dl_grade'], 'A')
                endpoint = detail + '/annotation-review'
                review = client.get(endpoint).json()
                request = {key: review[key] for key in ('revision', 'label_etag', 'cutoff')}
                review = client.post(endpoint, json=dict(request, action='compare', human={'dl_grade':'C'}))
                self.assertEqual(review.status_code, 200)
                self.assertEqual(review.json()['status'], 'doubtful')
                self.assertEqual(client.get('/api/stocks?include_test=true&human_unlabeled=true').json()['total'], 0)
                request = {key:review.json()[key] for key in request}
                self.assertEqual(client.post(endpoint, json=dict(request, action='clear')).status_code, 200)
                self.assertEqual(client.get('/api/stocks?include_test=true&human_unlabeled=true').json()['total'], 1)
                for name, content in sealed.items():
                    self.assertEqual((batch_dir('01') / name).read_bytes(), content)
                self.assertEqual(client.get(f'/annotations/test-set/01/{ident}/chart').content, (src/'chart.png').read_bytes())
                self.assertEqual(client.get(f'/api/stocks/{ident}').status_code, 404)
                rows=[dict(id=str(uuid4()),sha='2'*64,split='development'),dict(id=str(uuid4()),sha='3'*64,split='validation')]
                def scope(mode):
                    file=root/'old.json'
                    file.write_text(json.dumps(rows))
                    return select_rows(file,mode=mode,receipt_dir=root/'runs',expected_sha=hashlib.sha256(file.read_bytes()).hexdigest())
                self.assertEqual(scope('development'), rows[:1])
                self.assertEqual(scope('regression'), rows)
                rows[0]['sha']=member['market_sha']
                with self.assertRaisesRegex(ValueError,'overlap'):
                    scope('development')
                rows[0].update(sha='4'*64,id=ident)
                with self.assertRaisesRegex(ValueError,'overlap'):
                    scope('regression')
