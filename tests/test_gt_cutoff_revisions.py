"""Historical corrections trim exact prefixes, retain history and isolate modes."""
import copy
import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services.gt_context import checked_context, digest, save_review
from web.services.gt_cutoff_revisions import apply_revision


class CutoffRevisionTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root=Path(self.tmp.name)
        package=self.root/'pkg'/'package.json';package.parent.mkdir();package.write_text('{"case":"original"}')
        frame=self.root/'frame.png';frame.write_bytes(b'original source-frame fixture')
        context=self.root/'context.json';context.write_text('{"time":"reviewed first hour"}')
        self.ref=lambda p,role:dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),role=role)
        self.package=package
        data=dict(schema_version=1,symbol='TEST',market='us',period='1h',timezone='America/New_York',
            bar_time_convention='exchange_local_bar_end',cutoff='2026-10-01 12:30:00',
            bars=[dict(id=i,time='2026-10-01 '+time,Open=10+i,High=11+i,Low=9+i,Close=10.5+i,Volume=100)
                  for i,time in enumerate(['10:30:00','11:30:00','12:30:00'])])
        ev=dict(dataset=data,sha256=digest(data))
        prefix=copy.deepcopy(data);prefix.update(bars=prefix['bars'][:1],cutoff='2026-10-01 10:30:00')
        self.old_context=dict(schema='gt-context-review-v1',stock_id='s',symbol='TEST',market='us',origin='weekly_teacher',time_status='pending')
        self.review=dict(schema='gt-context-review-v1',stock_id='s',symbol='TEST',market='us',origin='weekly_teacher',
            time_status='confirmed',teacher_decision_time='2026-10-01T10:30:00-04:00',period='1h',bar_time_convention='exchange_local_bar_end',
            direction='long',direction_status='confirmed',entry_state='closed_bar',case_scope='entry',
            teacher_entry_mode='standard',input_sha256=digest(prefix),formal_teacher_GT_approved=False,blind_test_ready=False,
            source_bindings=[dict(package_id='pkg',case_id='C001',source_package_sha256=self.ref(package,'package')['sha256'])],
            decision_evidence=[self.ref(frame,'decision_frame'),self.ref(context,'teacher_context')],source_audit=self.ref(context,'source_audit'))
        with get_db() as conn:
            conn.execute("UPDATE stocks SET is_gt_sample=1,gt_source_key='pkg/C001',end_date=?,kline_end_time=?,score_card_json=?,dl_grade='C' WHERE id='s'",(data['cutoff'],data['cutoff'],json.dumps(dict(input_evidence=ev))))
            conn.execute("INSERT INTO labels(id,stock_id,verdict,reason,created_at,updated_at) VALUES('original-label','s','可做','source independent','original','original')")
            conn.execute('''INSERT INTO gt_teacher_materials(package_id,case_id,stock_id,original_stock_id,source_root,source_package_sha256,materials_json,created_at)
                VALUES('pkg','C001','s','s',?,?, '{}','original')''',(str(self.root),self.review['source_bindings'][0]['source_package_sha256']))
            save_review(conn,self.old_context)
            self.original=dict(conn.execute("SELECT * FROM stocks WHERE id='s'").fetchone())
            self.label=dict(conn.execute("SELECT * FROM labels WHERE stock_id='s'").fetchone())
        self.args=(digest(self.original),digest(self.label),digest(self.old_context))

    def apply(self,review=None,args=None):
        return apply_revision(config.DB_PATH,review or self.review,*(args or self.args))

    def test_exact_prefix_retains_old_record_identity_and_all_manual_labels(self):
        out=self.apply();self.assertEqual(out['removed_future_bars'],2)
        current=self.stock();self.assertEqual(current['id'],self.original['id']);self.assertEqual(current['gt_source_key'],'pkg/C001')
        self.assertEqual(current['kline_end_time'],'2026-10-01 10:30:00')
        self.assertIsNone(current['dl_grade']);self.assertIsNone(current['chart_path']);self.assertEqual(current['status'],'pending')
        from web.routes.stocks import _stock_decision
        self.assertIsNone(_stock_decision(current,json.loads(current['score_card_json'])))
        evidence=json.loads(current['score_card_json'])['input_evidence']
        self.assertEqual(len(evidence['dataset']['bars']),1)
        self.assertEqual(checked_context(current,config.DB_PATH),self.review)
        from web.services.gt_inputs import verifies_revision
        original_sha=json.loads(self.original['score_card_json'])['input_evidence']['sha256']
        self.assertTrue(verifies_revision(current,original_sha,evidence['sha256'],config.DB_PATH))
        self.assertFalse(verifies_revision(current,'unrelated import',evidence['sha256'],config.DB_PATH))
        with get_db() as conn:
            self.assertEqual(dict(conn.execute("SELECT * FROM labels WHERE stock_id='s'").fetchone()),self.label)
            row=conn.execute('SELECT * FROM gt_cutoff_revision_history').fetchone()
            self.assertEqual(json.loads(row['before_stock_json']),self.original)
            self.assertEqual(json.loads(row['before_label_json']),self.label)

    def test_idempotence_does_not_clear_a_subsequently_recomputed_result(self):
        self.apply()
        with get_db() as conn:conn.execute("UPDATE stocks SET status='completed',dl_grade='S',conclusion='new local replay' WHERE id='s'")
        before=self.stock();self.assertFalse(self.apply()['changed']);self.assertEqual(self.stock(),before)

    def test_stale_label_or_running_analysis_blocks_correction(self):
        with self.assertRaisesRegex(ValueError,'已变化'):self.apply(args=(self.args[0],'wrong',self.args[2]))
        with get_db() as conn:
            conn.execute("INSERT INTO analysis_tasks(id,batch_id,stock_id,symbol,end_date,state,created_at) VALUES('t','b','s','TEST',?,'queued','now')",(self.original['end_date'],))
        with self.assertRaisesRegex(ValueError,'已有分析任务'):self.apply()
        self.assertEqual(self.stock(),self.original)

    def test_tampered_prefix_or_source_and_wrong_period_are_rejected(self):
        for key,value in [('input_sha256','forged'),('period','30m'),('teacher_decision_time','2026-10-01T11:45:00-04:00')]:
            r=copy.deepcopy(self.review);r[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.apply(r)
            self.assertEqual(self.stock(),self.original)
        self.package.write_text('changed original source')
        with self.assertRaisesRegex(ValueError,'指纹'):self.apply()
        self.assertEqual(self.stock(),self.original)

    def test_experience_close_can_be_bound_but_cannot_run_as_standard(self):
        r=copy.deepcopy(self.review);r['teacher_entry_mode']='experience';self.apply(r)
        self.assertEqual(self.stock()['kline_end_time'],'2026-10-01 10:30:00')
        with self.assertRaisesRegex(ValueError,'经验型'):checked_context(self.stock(),config.DB_PATH)

    def test_price_mismatch_keeps_exact_prefix_without_claiming_replay_readiness(self):
        review = copy.deepcopy(self.review)
        review['source_price_basis_status'] = 'mismatch'
        review['source_candle_ohlc'] = dict(Open=10, High=11, Low=8.8, Close=10.7)
        self.apply(review)
        current = self.stock()
        self.assertEqual(current['kline_end_time'], '2026-10-01 10:30:00')
        self.assertIn('行情不一致', current['conclusion'])
        evidence = json.loads(current['score_card_json'])['input_evidence']
        original = json.loads(self.original['score_card_json'])['input_evidence']
        self.assertEqual(evidence['dataset']['bars'], original['dataset']['bars'][:1])
        with self.assertRaisesRegex(ValueError, '原帧四价与冻结行情不一致'):
            checked_context(current, config.DB_PATH)
        before = self.stock()
        self.assertFalse(self.apply(review)['changed'])
        self.assertEqual(self.stock(), before)

    def test_failed_context_save_rolls_back_cutoff_and_history(self):
        with patch('web.services.gt_cutoff_revisions.save_review',side_effect=RuntimeError('context failure')):
            with self.assertRaisesRegex(RuntimeError,'context failure'):self.apply()
        self.assertEqual(self.stock(),self.original)
        with get_db() as conn:
            table=conn.execute("SELECT 1 FROM sqlite_master WHERE name='gt_cutoff_revision_history'").fetchone()
            self.assertFalse(table)

    def test_recovery_close_preserved_without_standard_task_or_stale_scores(self):
        review = copy.deepcopy(self.review)
        review['teacher_entry_mode'] = 'recovery'
        self.apply(review)
        current = self.stock()
        self.assertEqual(current['kline_end_time'], '2026-10-01 10:30:00')
        self.assertIsNone(current['dl_grade'])
        self.assertIsNone(current['position_size'])
        self.assertIn('不能套用标准模式', current['conclusion'])
        with self.assertRaisesRegex(ValueError, '恢复入口'):
            checked_context(current, config.DB_PATH)


if __name__=='__main__':unittest.main()
