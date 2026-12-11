"""List/detail actions share APIs; all mutations use a temporary database."""
import socket
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient
from web.app import app
from web.database import get_db
from test_workflow_fixes import WorkflowFixture


class DetailActionTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.client=TestClient(app)
        for name in ('connect','connect_ex'):
            blocker=patch.object(socket.socket,name,side_effect=AssertionError('must remain offline'))
            blocker.start();self.addCleanup(blocker.stop)
        with get_db() as conn:
            conn.execute("UPDATE stocks SET monitoring_state='enabled',symbol_name='原品种名称' WHERE id='s'")
            conn.execute("INSERT INTO stocks(id,symbol,symbol_name,market,end_date,is_gt_sample,status,created_at) VALUES ('gt','TEST','原GT名称','us','2026-10-02 15:30:00',1,'completed','2026-10-02')")
            conn.execute("INSERT INTO labels(id,stock_id,dl_grade,reason,created_at,updated_at) VALUES ('gt-label','gt','C','人工理由','2026-10-02','2026-10-02')")

    def test_actions_follow_record_identity_even_with_wrong_entry_parameter(self):
        instrument=self.client.get('/stocks/s?from_page=stocks').text
        gt=self.client.get('/stocks/gt?from_page=universe').text
        for button in ('detail-edit-instrument','detail-toggle-scanning','btn-add-gt','detail-remove-record'):
            self.assertIn('id="'+button+'"',instrument)
        for button in ('detail-edit-instrument','detail-toggle-scanning','btn-add-gt'):
            self.assertNotIn('id="'+button+'"',gt)
        self.assertIn('id="detail-remove-record"',gt)
        self.assertIn('修改标签',gt)
        self.assertEqual(self.client.get('/api/stocks/s').json()['monitoring_state'],'enabled')

    def test_metadata_edit_changes_instrument_only_and_manual_override_survives(self):
        response=self.client.put('/api/scanner/instruments/s/metadata',json={'name':'人工品种名称','tags':['重点关注']})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.client.get('/api/stocks/s').json()['symbol_name'],'人工品种名称')
        self.assertEqual(self.client.get('/api/stocks/s').json()['tags'],['重点关注'])
        gt=self.client.get('/api/stocks/gt').json()
        self.assertEqual(gt['symbol_name'],'原GT名称')
        self.assertEqual(gt['label']['reason'],'人工理由')
        self.assertEqual(self.client.put('/api/scanner/instruments/gt/metadata',json={'name':'禁止串改','tags':[]}).status_code,404)

    def test_remove_instrument_cancels_scan_intent_preserves_gt_and_can_restore(self):
        now=datetime.now();today=now.date().isoformat();stamp=now.isoformat()
        with get_db() as conn:
            conn.execute("INSERT INTO scan_daily_targets(day,stock_id,state) VALUES (?,'s','queued')",(today,))
            conn.execute("INSERT INTO scan_daily_targets(day,stock_id,state) VALUES ('2000-01-01','s','cancelled')")
            conn.execute("INSERT INTO scan_focus VALUES ('s','result',?,?,?,?, '关注')",(stamp,stamp,(now+timedelta(days=1)).isoformat(),stamp))
            conn.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,state,created_at) VALUES ('queued-task','batch','s','TEST','queued',?)",(stamp,))
        archived=self.client.put('/api/scanner/instruments/state',json={'stock_ids':['s'],'state':'archived'})
        self.assertEqual(archived.status_code,200,archived.text)
        self.assertEqual(self.client.get('/api/scanner/instruments?state=current').json()['total'],0)
        self.assertEqual(self.client.get('/api/scanner/instruments?state=archived').json()['total'],1)
        self.assertEqual(self.client.get('/api/stocks/gt').json()['label']['reason'],'人工理由')
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT state FROM analysis_tasks WHERE id='queued-task'").fetchone()[0],'cancelled')
            self.assertEqual(conn.execute("SELECT state FROM scan_daily_targets WHERE day=?",(today,)).fetchone()[0],'cancelled')
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM scan_focus WHERE stock_id='s'").fetchone()[0],0)
        self.assertEqual(self.client.put('/api/scanner/instruments/state',json={'stock_ids':['s'],'state':'enabled'}).status_code,200)
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT state FROM scan_daily_targets WHERE day=?",(today,)).fetchone()[0],'pending')
            self.assertEqual(conn.execute("SELECT state FROM scan_daily_targets WHERE day='2000-01-01'").fetchone()[0],'cancelled')

    def test_remove_gt_does_not_remove_matching_instrument(self):
        self.assertEqual(self.client.delete('/api/stocks/gt').status_code,200)
        self.assertEqual(self.client.get('/api/stocks/gt').status_code,404)
        self.assertEqual(self.client.get('/api/stocks/s').status_code,200)
        with get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM labels WHERE stock_id='gt'").fetchone()[0],0)


if __name__=='__main__':
    unittest.main()
