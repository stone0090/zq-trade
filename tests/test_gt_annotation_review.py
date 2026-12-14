"""Review drafts stay out of the effective GT until a case is reconciled."""
import csv
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.test_workflow_fixes import WorkflowFixture
from web.app import app
from web.database import get_db


class AnnotationReviewTests(WorkflowFixture, unittest.TestCase):
    endpoint = '/api/stocks/s/annotation-review'
    label_endpoint = '/api/stocks/s/label'
    grades = dict(dl_grade='S', pt_grade='B', lk_grade='A', sf_grade='2nd', ty_grade='A', dn_grade='S')

    def setUp(self):
        super().setUp()
        with get_db() as conn:
            conn.execute("UPDATE stocks SET is_gt_sample=1,end_date=kline_end_time WHERE id='s'")
            conn.execute("""
                INSERT INTO stocks(id,symbol,market,monitoring_state,created_at)
                VALUES ('live','LIVE','us','enabled','2026-10-03')
            """)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.assertEqual(self.client.put(self.label_endpoint, json=self.grades).status_code, 200)

    def review(self, action, expected=200, state=None, **fields):
        if state is None:
            state = self.client.get(self.endpoint).json()
        version = {key: state[key] for key in ('revision', 'label_etag', 'cutoff')}
        result = self.client.post(self.endpoint, json={'action': action, **version, **fields})
        self.assertEqual(result.status_code, expected, result.text)
        return result.json()

    def tagged(self, name):
        return self.client.get('/api/stocks', params={'tag': name}).json()['items']

    def test_compare_saves_human_and_tags_against_current_system(self):
        original = self.client.get(self.label_endpoint).json()
        system = {**self.grades, 'lk_grade': 'B'}
        with patch('web.routes.labels.saved_system_grades', return_value=system):
            matching = self.review('compare', human={**system, 'reason': '对照系统'}, system_grades=system)
            self.assertEqual(matching['status'], 'accurate')
            self.assertEqual(matching['human'], {**system, 'reason': '对照系统'})
            self.assertEqual(self.client.get(self.endpoint).json(), matching)
            self.assertEqual(self.client.get(self.label_endpoint).json(), original)
            self.assertIn('结果准确', self.tagged('结果准确')[0]['tags'])
            self.client.put(self.label_endpoint, json={**self.grades, 'pt_grade': 'S'})
            self.assertIn('结果准确', self.tagged('结果准确')[0]['tags'])
            self.review('compare', expected=409, human=self.grades, system_grades=self.grades)
            self.assertEqual(self.client.get(self.endpoint).json()['human'], matching['human'])
            different = self.review('compare', human=self.grades, system_grades=system)

        self.assertEqual(different['status'], 'doubtful')
        self.assertEqual(different['human']['lk_grade'], 'A')
        self.assertEqual(self.tagged('结果准确'), [])
        row, = self.tagged('结果存疑')
        self.assertIn('结果存疑', row['tags'])
        self.assertEqual(row['human_gt']['pt_grade'], 'S')
        self.assertEqual(row['human_review']['pt_grade'], 'B')

    def test_compare_preserves_incomplete_reviews_as_doubtful(self):
        with patch('web.routes.labels.saved_system_grades', return_value=self.grades):
            partial = self.review('compare', human={'dl_grade': 'S'}, system_grades=self.grades)
            self.assertEqual(partial['status'], 'doubtful')
        row, = self.tagged('结果存疑')
        self.assertEqual(row['human_review']['dl_grade'], 'S')
        self.assertIsNone(row['human_review']['pt_grade'])
        missing_system = self.review('compare', human={'reason': '等待系统结果'})
        self.assertEqual(missing_system['status'], 'doubtful')
        self.assertEqual(missing_system['human']['reason'], '等待系统结果')

    def test_compare_requires_bound_passing_platform(self):
        from core.rating_engine.config import RELEASE_SHA

        entry = dict(input_sha='a' * 64, entry_sha='b' * 64, bar_number=233,
                     time='2026-11-20 10:30:00', direction='short', release=RELEASE_SHA)
        pred = dict(entry_sha=entry['entry_sha'], bar=232, direction='short',
                    grades={k.removesuffix('_grade'): v for k, v in self.grades.items()})
        rating = dict(grades=self.grades, prediction=pred, release=RELEASE_SHA, record=entry['entry_sha'])
        loaded = ({'sha256': entry['input_sha']}, rating, entry)
        with (patch('web.services.gt_annotation_review._load', return_value=loaded),
              patch('web.services.chart_coordinates.prepare_gt', return_value={'pt_candidate': [0, 90, 1, 2]}) as prepare,
              patch('web.services.chart_coordinates.read', return_value={'pt': [0, 90, 1, 2]}) as coordinates):
            draft = self.review('compare', human=self.grades)
            self.assertEqual(draft['status'], 'doubtful')
            fields = dict(human=self.grades, system_grades=self.grades, system_entry=entry)
            error = self.review('compare', state=draft, expected=409, **fields)
            self.assertIn('PT', error['detail'])
            self.assertEqual(self.client.get(self.endpoint).json()['revision'], draft['revision'])
            coordinates.assert_not_called()
            prepare.return_value = coordinates.return_value
            confirmed = self.review('compare', state=draft, **fields)
            self.assertEqual(confirmed['status'], 'accurate')
            coordinates.assert_called_once()

    def test_compare_records_entry_and_rejects_new_entry_with_identical_grades(self):
        from core.rating_engine.config import RELEASE_SHA

        original_entry = dict(input_sha='a' * 64, entry_sha='b' * 64, release=RELEASE_SHA,
                              bar_number=233, time='2026-11-20 10:30:00', direction='short')
        new_entry = dict(original_entry, entry_sha='c' * 64, bar_number=234,
                         time='2026-11-20 11:30:00')

        def loaded(entry):
            pred = dict(entry_sha=entry['entry_sha'], bar=entry['bar_number'] - 1, direction=entry['direction'],
                        grades={k.removesuffix('_grade'): v for k, v in self.grades.items()})
            rating = dict(grades=self.grades, prediction=pred, release=RELEASE_SHA, record=entry['entry_sha'])
            return {'sha256': entry['input_sha']}, rating, entry

        marks = {'pt': [0, 90, 1, 2]}
        with (patch('web.services.gt_annotation_review._load', return_value=loaded(original_entry)) as load,
              patch('web.services.chart_coordinates.prepare_gt', return_value=marks),
              patch('web.services.chart_coordinates.read', return_value=marks)):
            legacy = self.review('compare', human=self.grades)
            self.assertEqual(legacy['status'], 'doubtful')
            self.assertIsNone(legacy['review_entry'])
            self.assertEqual(legacy['system_entry'], original_entry)
            bound = self.review('compare', state=legacy, human=self.grades,
                                system_grades=self.grades, system_entry=original_entry)
            self.assertEqual(bound['status'], 'accurate')
            self.assertEqual(bound['review_entry'], original_entry)
            self.assertEqual(bound['human'], {**self.grades, 'reason': ''})
            load.return_value = loaded(new_entry)
            error = self.review('compare', expected=409, state=bound, human=self.grades,
                                system_grades=self.grades, system_entry=original_entry)
            self.assertIn('入口', error['detail'])
            state = self.client.get(self.endpoint).json()
            self.assertEqual(state['system_entry'], new_entry)
            self.assertEqual(state['review_entry'], original_entry)
            self.assertEqual(state['revision'], bound['revision'])
            self.assertEqual(state['status'], bound['status'])
            self.assertEqual(state['human'], bound['human'])

    def test_saving_ai_rating_applies_stop_conditions(self):
        scenarios = (
            ('dl_grade', 'C', ('pt_grade', 'lk_grade', 'sf_grade', 'ty_grade', 'dn_grade')),
            ('pt_grade', 'C', ('sf_grade', 'ty_grade', 'dn_grade')),
            ('lk_grade', 'C', ('sf_grade', 'ty_grade', 'dn_grade')),
            ('sf_grade', '3rd', ('ty_grade', 'dn_grade')),
            ('ty_grade', 'C', ('dn_grade',)),
        )
        for field, value, blocked in scenarios:
            with self.subTest(field=field):
                original = {**self.grades, field: value, 'dn_note': '动能观察原文'}
                saved = self.client.put(self.label_endpoint, json=original)
                self.assertEqual(saved.status_code, 200, saved.text)
                expected = dict.fromkeys(blocked, '不适用')
                self.assertEqual(saved.json()['corrected_grades'], expected)
                label = self.client.get(self.label_endpoint).json()
                for key, grade in {**original, **expected}.items():
                    self.assertEqual(label[key], grade)
                self.assertIsNone(self.client.get(self.endpoint).json()['human'])

    def test_resolving_review_compares_the_corrected_ai_grades(self):
        original = self.client.get(self.label_endpoint).json()
        self.review('compare', human={'ty_grade': 'C', 'dn_grade': 'S'})
        self.review('resolve', expected=409, ai={**original, 'ty_grade': 'C'}, note='确认 TY 不满足')
        self.review('compare', human={'ty_grade': 'C', 'dn_grade': '不适用'})
        cleared = self.review('resolve', ai={**original, 'ty_grade': 'C'}, note='确认 TY 不满足')
        self.assertEqual(cleared['ai']['dn_grade'], '不适用')

    def test_empty_legacy_confirmation_is_inactive_in_detail_and_list(self):
        with get_db() as conn:
            conn.execute("""
                INSERT INTO gt_annotation_reviews(stock_id,status,cutoff,label_updated_at,created_at)
                SELECT s.id,'accurate',s.kline_end_time,l.updated_at,s.created_at
                FROM stocks s JOIN labels l ON l.stock_id=s.id WHERE s.id='s'
            """)
        state = self.client.get(self.endpoint).json()
        self.assertIsNotNone(state['revision'])
        self.assertIsNone(state['human'])
        self.assertIsNone(state['status'])
        row, = self.client.get('/api/stocks').json()['items']
        self.assertIsNone(row['review_status'])
        self.assertEqual(self.tagged('结果准确'), [])
        self.review('accurate', expected=422)
        self.assertEqual(self.client.get(self.endpoint).json(), state)

    def test_tag_manager_lists_fixed_groups_and_protects_them(self):
        self.review('doubtful')
        with get_db() as conn:
            conn.execute("INSERT INTO tags(id,name,created_at) VALUES ('training','训练集','2026-12-06')")
        ordinary = self.client.post('/api/tags', json={'name': '待复盘'}).json()
        with patch('web.routes.tags.membership', return_value=[{'id': str(i)} for i in range(3)]):
            tags = {
                tag['name']: tag for tag in
                self.client.get('/api/tags', params={'include_fixed': True}).json()
            }
        for name, count in {'训练集': 0, '验证集': 0, '测试集': 3, '结果存疑': 1, '结果准确': 0}.items():
            with self.subTest(name=name):
                self.assertEqual(tags[name]['stock_count'], count)
                self.assertTrue(tags[name]['locked_reason'])
                url = '/api/tags/' + tags[name]['id']
                self.assertEqual(self.client.delete(url).status_code, 409)
                self.assertEqual(self.client.put(url, json={'name': '已重命名'}).status_code, 409)
        self.assertIsNone(tags['待复盘']['locked_reason'])
        url = '/api/tags/' + ordinary['id']
        self.assertEqual(self.client.put(url, json={'name': '结果存疑'}).status_code, 409)
        self.assertEqual(self.client.put(url, json={'name': '已复盘'}).status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 200)
        for scope in ('annotations', 'universe'):
            visible = self.client.get('/api/tags', params={'scope': scope, 'include_fixed': scope == 'universe'}).json()
            self.assertTrue({'测试集', '结果存疑', '结果准确'}.isdisjoint(tag['name'] for tag in visible))

    def test_independent_review_with_atomic_resolution_and_history(self):
        original = self.client.get(self.label_endpoint).json()
        self.assertIsNone(self.review('doubtful')['human'])
        self.assertIn('结果存疑', self.tagged('结果存疑')[0]['tags'])
        self.review('save', expected=422, human={'reason': '  '})
        self.review('save', human={**self.grades, 'pt_grade': 'A'})
        self.assertEqual(self.client.get(self.label_endpoint).json(), original)
        self.review('resolve', expected=409, note='比对冻结裸图')
        self.review('accurate', expected=422)
        closed = self.review('resolve', ai={**original, 'pt_grade': 'A', 'pt_note': 'K126–K170 三轮试价'},
                             note='复核确认同一整理段及平台价带')
        self.assertIsNone(closed['human'])
        self.assertEqual(closed['history'][0]['human']['pt_grade'], 'A')
        self.assertEqual(self.client.get(self.label_endpoint).json()['pt_grade'], 'A')
        self.assertEqual(self.tagged('结果存疑'), [])
        self.assertEqual(self.tagged('结果准确'), [])
        with patch('web.routes.labels.saved_system_grades', return_value=self.grades):
            self.review('compare', human=self.grades, system_grades=self.grades)
        self.assertIn('结果准确', self.tagged('结果准确')[0]['tags'])

    def test_partial_review_and_note_only_can_be_saved(self):
        original = self.client.get(self.label_endpoint).json()
        self.review('doubtful')
        note_only = self.review('save', human={'reason': '复查整理段'})
        self.assertTrue(all(note_only['human'][key] is None for key in self.grades))
        draft = self.review('save', human={'dl_grade': 'C', 'pt_grade': '', 'reason': '整理段偏短'})
        self.assertEqual(draft['human']['dl_grade'], 'C')
        self.assertIsNone(draft['human']['pt_grade'])
        self.assertEqual(self.client.get(self.endpoint).json()['human'], draft['human'])
        self.assertEqual(self.client.get(self.label_endpoint).json(), original)
        self.review('resolve', expected=409, note='DL 仍需订正')
        closed = self.review('resolve', ai={**original, 'dl_grade': 'C'}, note='已核对冻结图')
        self.assertEqual(closed['history'][0]['human'], draft['human'])
        self.assertIsNone(closed['human'])
        self.assertEqual(self.client.get(self.label_endpoint).json()['pt_grade'], '不适用')

    def test_clear_review_status_and_resume_saved_draft(self):
        def list_status():
            row, = self.client.get('/api/stocks').json()['items']
            self.assertEqual(row['label_status'], 'labeled')
            return row['review_status']

        self.assertIsNone(list_status())
        self.review('doubtful')
        self.assertEqual(list_status(), 'doubtful')
        draft = self.review('save', human={'dl_grade': 'C', 'reason': '复查整理段'})
        cleared = self.review('clear')
        self.assertIsNone(cleared['status'])
        self.assertIsNone(cleared['human'])
        self.assertEqual(cleared['history'], [])
        self.assertEqual(self.tagged('结果存疑'), [])
        self.assertIsNone(list_status())
        self.assertEqual(self.review('doubtful')['human'], draft['human'])
        self.review('clear')
        with patch('web.routes.labels.saved_system_grades', return_value=self.grades):
            self.review('compare', human=self.grades, system_grades=self.grades)
        self.assertEqual(len(self.tagged('结果准确')), 1)
        self.assertEqual(list_status(), 'accurate')
        self.assertIsNone(self.review('clear')['status'])
        self.assertEqual(self.tagged('结果准确'), [])
        self.assertIsNone(list_status())
        self.assertEqual(self.client.get(self.endpoint).json()['history'], [])

    def test_exclude_tag_matches_list_and_export_with_other_filters(self):
        self.review('doubtful')
        self.assertEqual(self.client.put('/api/stocks/s', json={'tags': ['待复盘']}).status_code, 200)
        with get_db() as conn:
            conn.execute("""
                INSERT INTO stocks(id,symbol,market,is_gt_sample,created_at)
                VALUES ('other','OTHER','us',1,'2026-10-03')
            """)
        for tag in ('结果存疑', '待复盘'):
            with self.subTest(tag=tag):
                params = {'exclude_tag': tag, 'market': 'us'}
                rows = self.client.get('/api/stocks', params=params).json()
                self.assertEqual(rows['total'], 1)
                self.assertEqual([row['id'] for row in rows['items']], ['other'])
                response = self.client.get('/api/export', params=params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual([row['symbol'] for row in csv.DictReader(response.text.splitlines())], ['OTHER'])
                params['search'] = 'no-match'
                self.assertEqual(self.client.get('/api/stocks', params=params).json()['total'], 0)

    def test_revisions_and_library_scope(self):
        old = self.review('doubtful')
        self.review('save', human=self.grades)
        self.review('save', state=old, expected=409, human=self.grades)
        self.assertEqual(self.client.get('/api/stocks/live/annotation-review').status_code, 404)
        self.assertNotIn('id="label-form"', self.client.get('/stocks/live').text)
        self.assertIn('id="btn-add-gt"', self.client.get('/stocks/live').text)
        tags = self.client.get('/api/tags', params={'include_reviews': True}).json()
        self.assertIn(('结果存疑', 1), [(tag['name'], tag['stock_count']) for tag in tags])
        live_tags = self.client.get('/api/tags', params={'include_reviews': True, 'scope': 'universe'}).json()
        self.assertNotIn('结果存疑', [tag['name'] for tag in live_tags])
        self.review('resolve', note='对照冻结图，六维一致')
        with patch('web.routes.labels.saved_system_grades', return_value=self.grades):
            self.review('compare', human=self.grades, system_grades=self.grades)
        with get_db() as conn:
            conn.execute("UPDATE stocks SET kline_end_time='2026-03-10 15:30:00' WHERE id='s'")
        self.assertEqual(self.tagged('结果准确'), [])
