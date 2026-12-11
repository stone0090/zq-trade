"""Existing label saves retain history and reject stale source corrections."""
import json
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.routes.labels import router


class SourceRevisionTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        app=FastAPI();app.include_router(router)
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        r=self.client.put('/api/stocks/s/label',json=dict(dl_grade='S',verdict='user original',reason='keep me'))
        self.assertEqual(r.status_code,200)

    def rows(self):
        with get_db() as conn:
            return [dict(r) for r in conn.execute('SELECT * FROM label_revision_history ORDER BY rowid')]

    def test_matching_etag_preserves_identity_and_before_after_history(self):
        original=self.client.get('/api/stocks/s/label');etag=original.headers['etag']
        with get_db() as conn:
            old=dict(conn.execute("SELECT * FROM labels WHERE stock_id='s'").fetchone())
        corrected=original.json();corrected.update(dl_grade='待定',reason='source withdrawn')
        r=self.client.put('/api/stocks/s/label',json=corrected,headers={'If-Match':etag,'X-Label-Revision-Reason':'source-correction:checked-source-sha'})
        self.assertEqual(r.status_code,200)
        new=self.client.get('/api/stocks/s/label');self.assertNotEqual(new.headers['etag'],etag)
        rows=self.rows();self.assertEqual(len(rows),2)
        self.assertEqual(json.loads(rows[-1]['before_json']),old)
        after=json.loads(rows[-1]['after_json']);self.assertEqual(after['id'],old['id']);self.assertEqual(after['created_at'],old['created_at'])
        self.assertEqual(rows[-1]['revision_reason'],'source-correction:checked-source-sha')

    def test_stale_etag_cannot_overwrite_an_intervening_user_edit(self):
        original=self.client.get('/api/stocks/s/label');etag=original.headers['etag']
        edited=original.json();edited['reason']='new user correction'
        self.assertEqual(self.client.put('/api/stocks/s/label',json=edited).status_code,200)
        count=len(self.rows())
        stale=original.json();stale['reason']='stale machine patch'
        r=self.client.put('/api/stocks/s/label',json=stale,headers={'If-Match':etag})
        self.assertEqual(r.status_code,412)
        self.assertEqual(self.client.get('/api/stocks/s/label').json(),edited)
        self.assertEqual(len(self.rows()),count)

    def test_all_pending_withdrawal_is_saved_and_not_replaced_by_system_grades(self):
        original=self.client.get('/api/stocks/s/label')
        withdrawn={d+'_grade':'待定' for d in ('dl','pt','lk','sf','ty','dn')}
        withdrawn.update(verdict='待定',reason='Prior source belongs to another symbol')
        r=self.client.put('/api/stocks/s/label',json=withdrawn,headers={'If-Match':original.headers['etag']})
        self.assertEqual(r.status_code,200)
        saved=self.client.get('/api/stocks/s/label').json()
        self.assertTrue(all(saved[d+'_grade']=='待定' for d in ('dl','pt','lk','sf','ty','dn')))
        self.assertEqual(saved['verdict'],'待定')

    def test_failed_revision_write_rolls_back_label_and_stock_timestamp(self):
        original=self.client.get('/api/stocks/s/label').json();stock=self.stock();count=len(self.rows())
        with patch('web.services.label_history.record',side_effect=RuntimeError('history unavailable')):
            with self.assertRaisesRegex(RuntimeError,'history unavailable'):
                self.client.put('/api/stocks/s/label',json=dict(dl_grade='C',reason='must roll back'))
        self.assertEqual(self.client.get('/api/stocks/s/label').json(),original)
        self.assertEqual(self.stock(),stock);self.assertEqual(len(self.rows()),count)

    def test_clearing_label_retains_old_history_and_repeated_identical_save_adds_no_revision(self):
        original=self.client.get('/api/stocks/s/label');count=len(self.rows())
        self.client.put('/api/stocks/s/label',json=original.json())
        self.assertEqual(len(self.rows()),count)
        self.assertEqual(self.client.put('/api/stocks/s/label',json={}).status_code,200)
        self.assertIsNone(self.client.get('/api/stocks/s/label').json())
        self.assertIsNone(self.rows()[-1]['after_json'])
        self.assertEqual(json.loads(self.rows()[-1]['before_json'])['reason'],'keep me')


if __name__=='__main__':unittest.main()
