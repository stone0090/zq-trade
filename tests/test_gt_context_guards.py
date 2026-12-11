"""Context gates must not convert uncertain or short teacher cases to long."""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.services.gt_context import checked_context, digest, migrate, save_review
from web.services.gt_context_import import gt_snapshot, import_audit


class ContextGuardsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / 'test.db'
        self.package = self.root / 'pkg' / 'package.json'
        self.package.parent.mkdir()
        self.package.write_text('{"source":"original teacher package"}')
        self.frame = self.root / 'frame.png'; self.frame.write_bytes(b'original frame fixture')
        self.context = self.root / 'context.json'; self.context.write_text('{"teacher":"current entry"}')
        import hashlib
        self.ref = lambda p, role: dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest(), role=role)
        self.evidence = dict(dataset=dict(symbol='TEST', market='us', period='1h',
            timezone='America/New_York', bar_time_convention='exchange_local_bar_end',
            cutoff='2026-10-01 10:30:00', bars=[dict(time='2026-10-01 10:30:00',
            Open=10, High=11, Low=9, Close=10.5, Volume=100)]))
        self.evidence['sha256'] = digest(self.evidence['dataset'])
        self.stock = dict(id='teacher', symbol='TEST', market='us', is_gt_sample=1,
            kline_end_time='2026-10-01 10:30:00', score_card_json=json.dumps(dict(input_evidence=self.evidence)))
        conn = sqlite3.connect(self.db);conn.row_factory=sqlite3.Row
        conn.execute('CREATE TABLE stocks(id TEXT PRIMARY KEY,symbol TEXT,market TEXT,is_gt_sample INTEGER,kline_end_time TEXT,score_card_json TEXT)')
        conn.execute('CREATE TABLE labels(stock_id TEXT PRIMARY KEY,verdict TEXT)')
        conn.execute('CREATE TABLE gt_teacher_materials(stock_id TEXT,package_id TEXT,case_id TEXT,source_package_sha256 TEXT,source_root TEXT)')
        conn.execute('INSERT INTO stocks VALUES(:id,:symbol,:market,:is_gt_sample,:kline_end_time,:score_card_json)', self.stock)
        conn.execute("INSERT INTO stocks VALUES('user','USER','us',1,NULL,NULL)")
        conn.executemany('INSERT INTO labels VALUES(?,?)', [('teacher','no'),('user','trusted')])
        self.bind = dict(package_id='pkg', case_id='C001', source_package_sha256=self.ref(self.package,'package')['sha256'])
        conn.execute('INSERT INTO gt_teacher_materials VALUES(?,?,?,?,?)', ('teacher','pkg','C001',self.bind['source_package_sha256'],str(self.root)))
        self.review = dict(schema='gt-context-review-v1', stock_id='teacher', symbol='TEST', market='us',
            origin='weekly_teacher', time_status='confirmed', teacher_decision_time='2026-10-01T10:30:00-04:00',
            period='1h', bar_time_convention='exchange_local_bar_end', direction_status='confirmed', direction='long',
            case_scope='entry', entry_state='closed_bar', teacher_entry_mode='standard', input_sha256=self.evidence['sha256'],
            source_bindings=[self.bind], decision_evidence=[self.ref(self.frame,'decision_frame'),self.ref(self.context,'teacher_context')])
        migrate(conn);save_review(conn,self.review);conn.commit();conn.close()

    def save(self, review):
        with sqlite3.connect(self.db) as conn:
            conn.row_factory=sqlite3.Row
            return save_review(conn,review)

    def test_only_source_bound_closed_hour_allows_replay_and_no_formal_accuracy_upgrade(self):
        self.assertEqual(checked_context(self.stock,self.db)['teacher_decision_time'],self.review['teacher_decision_time'])
        self.assertFalse(self.save(self.review))
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM gt_context_review_history').fetchone()[0],1)
        for change in ({'direction':'short'}, {'direction':'unknown','direction_status':'pending'},
                       {'period':'30m'}, {'entry_state':'intrabar'}, {'case_scope':'holding'},
                       {'teacher_entry_mode':'experience'},
                       {'case_scope':'future_watch_plan','review_status':'future_plan_no_actual_entry'},
                       {'time_status':'pending'}, {'review_status':'source_identity_misattribution'}):
            r=copy.deepcopy(self.review);r.update(change);self.save(r)
            with self.subTest(change=change), self.assertRaises(ValueError): checked_context(self.stock,self.db)

    def test_source_and_market_clock_tampering_block_replay(self):
        self.package.write_text('changed original')
        with self.assertRaisesRegex(ValueError,'指纹'):checked_context(self.stock,self.db)
        self.package.write_text('{"source":"original teacher package"}')
        self.frame.write_bytes(b'changed frame')
        with self.assertRaisesRegex(ValueError,'指纹'):checked_context(self.stock,self.db)
        self.frame.write_bytes(b'original frame fixture')
        for key,value in [('timezone','UTC'),('bar_time_convention','provider_hourly_timestamp')]:
            stock=copy.deepcopy(self.stock);ev=copy.deepcopy(self.evidence)
            ev['dataset'][key]=value;ev['sha256']=digest(ev['dataset'])
            stock['score_card_json']=json.dumps(dict(input_evidence=ev))
            review=copy.deepcopy(self.review);review['input_sha256']=ev['sha256'];self.save(review)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'时区、收线标签'):checked_context(stock,self.db)

    def test_nonstandard_or_missing_mode_never_falls_back_to_standard(self):
        for mode in ('aggressive', 'risk_reduced', 'recovery', 'pullback_prerequisite',
                     'entry_mode_unconfirmed', 'unsupported_future_mode', None):
            review = copy.deepcopy(self.review)
            review['teacher_entry_mode'] = mode
            self.save(review)
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, '模式重放'):
                checked_context(self.stock, self.db)
        review.pop('teacher_entry_mode')
        self.save(review)
        with self.assertRaisesRegex(ValueError, '模式尚未确认'):
            checked_context(self.stock, self.db)

    def test_identified_time_does_not_release_known_source_price_mismatch(self):
        review = copy.deepcopy(self.review)
        review['source_price_basis_status'] = 'mismatch'
        review['source_candle_ohlc'] = dict(Open=10, High=11, Low=8.8, Close=10.7)
        self.save(review)
        with self.assertRaisesRegex(ValueError, '原帧四价与冻结行情不一致'):
            checked_context(self.stock, self.db)
        with sqlite3.connect(self.db) as conn:
            raw = json.loads(conn.execute("SELECT score_card_json FROM stocks WHERE id='teacher'").fetchone()[0])
        self.assertEqual(raw['input_evidence'], self.evidence)

    def test_user_baseline_never_requires_teacher_matching(self):
        r=dict(schema='gt-context-review-v1',stock_id='user',symbol='USER',market='us',origin='user_reference')
        self.save(r)
        with self.assertRaisesRegex(ValueError,'用户主动标注基准'):
            checked_context(dict(id='user'),self.db)

    def ledger(self):
        path=self.root/'review.json';path.write_text(json.dumps(self.review))
        with sqlite3.connect(self.db) as conn:
            conn.row_factory=sqlite3.Row;sha=digest(gt_snapshot(conn))
        ledger=dict(schema='gt-teacher147-source-pass-qualification-ledger-v1',production_gt_labels_sha256=sha,
            teacher_cases=1,user14=dict(stock_ids=['user']),case_rows=[dict(stock_id='teacher',symbol='TEST',
                review_path=str(path),review_sha256=self.ref(path,'audit')['sha256'],time_status='confirmed',
                source_bindings=[dict(package_id='pkg',case_id='C001')],review_status='source_bound_candle_diagnostic_only',
                next_required='remain diagnostic',source_dimensions={},period_branches=[])])
        target=self.root/'ledger.json';target.write_text(json.dumps(ledger));return target

    def test_batch_idempotence_preserves_all_stocks_labels_and_rollback_is_atomic(self):
        path=self.ledger()
        before=import_audit(path,self.db)
        self.assertFalse(before['applied'])
        first=import_audit(path,self.db,apply=True);self.assertEqual(first['changed'],2)
        second=import_audit(path,self.db,apply=True);self.assertEqual(second['changed'],0)
        self.assertEqual(first['gt_and_labels_sha256'],before['gt_and_labels_sha256'])
        self.assertEqual(first['source_context_replay_allowed'],['teacher'])
        import web.services.gt_context_import as module
        original=module.save_review
        def fail_second(conn, review):
            if review['stock_id']=='user':raise ValueError('injected transaction failure')
            edited=copy.deepcopy(review);edited['next_required']='must roll back'
            return original(conn,edited)
        with patch.object(module,'save_review',side_effect=fail_second),self.assertRaisesRegex(ValueError,'injected'):
            import_audit(path,self.db,apply=True)
        self.assertEqual(import_audit(path,self.db,apply=True)['changed'],0)

    def test_changed_user_label_rejects_stale_ledger(self):
        path=self.ledger()
        with sqlite3.connect(self.db) as conn:conn.execute("UPDATE labels SET verdict='edited by user' WHERE stock_id='user'")
        with self.assertRaisesRegex(ValueError,'人工标注已变化'):import_audit(path,self.db,apply=True)


if __name__=='__main__':unittest.main()
