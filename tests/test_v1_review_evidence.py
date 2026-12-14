"""Synthetic frozen inputs only. No replay or worker."""
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import Future
from contextlib import closing
from pathlib import Path
from threading import Event, current_thread
from unittest.mock import patch

from fastapi import HTTPException

from core.rating_engine.config import RELEASE_SHA
from web import config
from web.database import get_db
from web.routes.labels import AnnotationReviewUpdate, get_annotation_review, update_annotation_review
from web.services import chart_coordinates, gt_annotation_review, gt_rating
from web.services.gt_rating_display import market_digest


class ReviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(config, DB_PATH=root / 'test.db', CHARTS_DIR=root))
        self.enterContext(patch('web.services.export.sync_csv_projection'))
        ds = dict(period='1h', cutoff='t2', bars=[dict(time='t0'), dict(time='t1'), dict(time='t2')])
        self.snapshot = dict(dataset=ds, sha256=market_digest(ds))
        self.enterContext(patch('web.services.gt_rule_versions.snapshot_from_connection',
                                return_value=self.snapshot))
        self.prepare = self.enterContext(patch.object(chart_coordinates, 'prepare_gt'))
        self.read = self.enterContext(patch.object(chart_coordinates, 'read'))
        self.prepare.return_value = self.read.return_value = {'pt': [0, 1, 10, 12]}
        prefix = market_digest(dict(ds, bars=ds['bars'][:2], cutoff='t1'))
        grades = dict(dl='S', pt='A', lk='B', sf='2nd', ty='S', dn='A')
        self.grades = {k + '_grade': v for k, v in grades.items()}
        self.rating = dict(record=prefix, release=RELEASE_SHA, grades=self.grades,
                           prediction=dict(entry_sha=prefix, direction='long', bar=1, grades=grades))
        with get_db() as db:
            db.executescript("""
                CREATE TABLE stocks(id TEXT PRIMARY KEY,is_gt_sample,kline_end_time,end_date);
                INSERT INTO stocks VALUES ('s',1,'t2','t2');
                CREATE TABLE labels(stock_id);
            """)
            gt_rating.install(db)
            gt_annotation_review.migrate(db)
            db.execute("INSERT INTO gt_current_ratings VALUES ('s',?,?,?,'t2',?)",
                       (RELEASE_SHA, self.snapshot['sha256'], self.snapshot['sha256'], json.dumps(self.rating)))
        self.state = get_annotation_review('s')
        self.assertEqual(self.state['system_entry']['release'], RELEASE_SHA)

    def compare(self, **changes):
        data = {k: self.state[k] for k in ('revision', 'label_etag', 'cutoff', 'system_entry')}
        data.update(action='compare', human=self.grades, system_grades=self.grades)
        data.update(changes)
        return update_annotation_review('s', AnnotationReviewUpdate(**data))

    def reject(self, message, **changes):
        with self.assertRaises(HTTPException) as caught:
            self.compare(**changes)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn(message, caught.exception.detail)
        after = get_annotation_review('s')
        for key in ('revision', 'human', 'status', 'history'):
            self.assertEqual(after[key], self.state[key])

    def replace_rating(self):
        with closing(sqlite3.connect(config.DB_PATH, timeout=0)) as db, db:
            db.execute('UPDATE gt_current_ratings SET result_json=?', (json.dumps(self.rating),))
        return self.read.return_value

    def delayed_prepare(self, result):
        slot = gt_annotation_review._EvidencePreparation(timeout=0.03)
        self.enterContext(patch.object(gt_annotation_review, '_evidence', slot))
        self.addCleanup(slot.pool.shutdown)
        started, release = Event(), Event()
        self.addCleanup(release.set)
        self.read.return_value = None

        def prepare(*_):
            started.set()
            if not release.wait(3):
                raise AssertionError('test did not release preparation')
            self.read.return_value = result
            return result

        self.prepare.side_effect = prepare
        self.pending()
        self.assertTrue(started.wait(1))
        return slot, release

    def pending(self):
        with self.assertRaises(HTTPException) as caught:
            self.compare()
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(caught.exception.detail, 'PT 价带核验中，本次未保存，请稍后重试')
        self.assertEqual(get_annotation_review('s'), self.state)

    def test_timeout_deduplicates_and_only_retry_writes(self):
        marks = self.prepare.return_value
        slot, release = self.delayed_prepare(marks)
        self.pending()
        self.rating['score_card'] = {'special': True}
        self.replace_rating()  # SQLite writer is free during preparation.
        self.pending()
        del self.rating['score_card']
        self.replace_rating()
        self.prepare.assert_called_once_with(config.CHARTS_DIR, self.snapshot, self.rating)
        release.set()
        slot.pool.shutdown()
        self.assertIsNone(slot.active)
        self.assertEqual(get_annotation_review('s'), self.state)
        caller = current_thread()

        def cached(*_):
            self.assertIs(current_thread(), caller)
            return marks

        self.prepare.side_effect = cached
        self.assertEqual(self.compare()['status'], 'accurate')
        self.assertEqual(self.prepare.call_count, 2)

    def test_cached_other_key_bypasses_busy_slot(self):
        marks = self.prepare.return_value
        slot, release = self.delayed_prepare(None)
        self.rating['score_card'] = {'special': True}
        self.replace_rating()
        self.read.return_value = marks
        self.prepare.side_effect = None
        self.assertEqual(self.compare()['status'], 'accurate')
        self.assertIsNotNone(slot.active)
        release.set()

    def test_timeout_then_missing_proof_reported_once(self):
        slot, release = self.delayed_prepare(None)
        release.set()
        slot.pool.shutdown()
        self.reject('缺少可核验')
        self.prepare.assert_called_once()
        self.assertIsNone(slot.failed)

    def test_wait_outside_slot_and_database_locks(self):
        slot = gt_annotation_review._EvidencePreparation(timeout=1)
        self.enterContext(patch.object(gt_annotation_review, '_evidence', slot))
        self.addCleanup(slot.pool.shutdown)
        marks = self.read.return_value
        self.read.return_value = None
        waiting = Event()
        original = Future.result

        def wait(future, timeout=None):
            if timeout is not None:
                waiting.set()
            return original(future, timeout)

        def prepare(*_):
            self.assertTrue(waiting.wait(1))
            self.assertTrue(slot.lock.acquire(blocking=False))
            slot.lock.release()
            self.read.return_value = marks
            return self.replace_rating()

        self.prepare.side_effect = prepare
        with patch.object(Future, 'result', wait):
            self.assertEqual(self.compare()['status'], 'accurate')

    def test_compare_and_recheck(self):
        self.prepare.side_effect = lambda *_: self.replace_rating()
        self.state = self.compare()
        self.assertEqual(self.state['status'], 'accurate')
        self.assertEqual(self.state['review_entry'], self.state['system_entry'])
        self.assertEqual(self.read.call_count, 2)
        self.read.assert_called_with(config.CHARTS_DIR, self.snapshot, self.rating['prediction'],
                                          RELEASE_SHA, gt=True)
        self.assertEqual(self.compare(human=dict(self.grades, lk_grade='A'))['status'], 'doubtful')

    def test_missing_or_changed_proof_preserves_draft(self):
        self.state = self.compare(system_grades=None,
                                  human={'reason': '原说明'})
        for marks in (None, {'pt_candidate': [0, 1, 10, 12]}, {'pt': [0, 2, 10, 12]}):
            self.prepare.return_value = marks
            self.reject('PT')
        self.prepare.return_value = {'pt': [0, 1, 10, 11]}
        self.reject('PT')

    def check_pending_grade(self, dimension, value):
        entry = self.state['system_entry']
        self.rating['grades'] = dict(self.grades, **{dimension + '_grade': value})
        self.rating['prediction']['grades'][dimension] = value
        self.replace_rating()
        self.state = get_annotation_review('s')
        self.assertEqual(self.state['system_entry'], entry)
        self.state = self.compare(system_grades=None, human={'reason': '保留草稿'})
        self.assertEqual(self.state['status'], 'doubtful')
        self.assertEqual(self.state['review_entry'], entry)
        self.assertEqual(self.state['human']['reason'], '保留草稿')
        self.reject('系统六维尚不可完整比较')
        self.prepare.assert_not_called()
        self.read.assert_not_called()

    def test_pending_dn_preserves_draft(self):
        self.check_pending_grade('dn', '待定')

    def test_unformed_ty_preserves_draft(self):
        self.check_pending_grade('ty', '未形成')

    def test_legacy_draft_cannot_verify_without_entry(self):
        fields = {k: self.state[k] for k in ('revision', 'label_etag', 'cutoff')}
        fields.update(action='compare', human=self.grades)
        self.state = update_annotation_review('s', AnnotationReviewUpdate(**fields))
        self.assertEqual(self.state['status'], 'doubtful')
        self.assertIsNone(self.state['review_entry'])
        fields.update(revision=self.state['revision'], system_grades=self.grades)
        with self.assertRaises(HTTPException) as caught:
            update_annotation_review('s', AnnotationReviewUpdate(**fields))
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(get_annotation_review('s'), self.state)
        self.prepare.assert_not_called()

    def test_stale_form(self):
        self.reject('入口', system_entry=None)
        self.reject('版本', system_entry=dict(self.state['system_entry'], release='old'))
        self.reject('评级', system_grades=dict(self.grades, lk_grade='C'))
        self.reject('样本', revision=123)
        self.prepare.assert_not_called()

    def test_prediction_changed_during_prepare(self):
        def change(*_):
            self.rating['prediction']['group'] = 'changed'
            return self.replace_rating()
        self.prepare.side_effect = change
        self.reject('预测')
        self.read.assert_called_once()

    def test_version_changed_during_prepare(self):
        def change(*_):
            with get_db() as db:
                gt_rating.switch_view(db, 'f' * 64)
            return self.read.return_value
        self.prepare.side_effect = change
        self.reject('版本')
        self.read.assert_called_once()

    def test_rating_changed_outside_prediction(self):
        def change(*_):
            self.rating['score_card'] = {'analysis_direction': 'long', 'special': True}
            return self.replace_rating()
        self.prepare.side_effect = change
        self.reject('预测')
        self.read.assert_called_once()

    def test_nonfinite_rating(self):
        for value in (float('nan'), float('inf'), -float('inf')):
            self.rating['score_card'] = {'special': value}
            self.replace_rating()
            self.reject('无效')
        self.prepare.assert_not_called()

    def test_entry_types_for_compare_and_draft(self):
        forged = dict(self.state['system_entry'], bar_number=2.0)
        self.reject('入口', system_entry=forged)
        self.reject('入口', system_entry=forged, system_grades=None)
        self.prepare.assert_not_called()

    def test_incomplete_requires_passing_platform(self):
        self.state = self.compare(system_grades=None, human={'reason': '等待系统结果'})
        self.prepare.assert_not_called()
        self.prepare.return_value = {'pt_candidate': [0, 1, 10, 12]}
        self.reject('PT', human={'dl_grade': 'S'})
        self.prepare.return_value = self.read.return_value
        self.read.return_value = None
        self.reject('PT', human={'reason': '仅说明'})
        self.read.return_value = self.prepare.return_value

        self.state = self.compare(human={'dl_grade': 'S'})
        self.assertEqual(self.state['status'], 'doubtful')
        self.state = self.compare(human=dict(self.grades, lk_grade='待定'))
        self.assertEqual(self.state['status'], 'doubtful')
        self.assertEqual(self.prepare.call_count, 4)
        self.assertEqual(self.read.call_count, 7)

    def test_nonpassing_skips_recovery(self):
        for pt in ('C', '不适用'):
            self.rating['prediction']['grades']['pt'] = self.grades['pt_grade'] = pt
            self.replace_rating()
            self.state = self.compare()
            self.assertEqual(self.state['status'], 'accurate')
        self.prepare.assert_not_called()
        self.read.assert_not_called()

    def test_invalid_binding(self):
        for target, key, value in (
            (self.rating, 'record', 'bad'), (self.rating, 'release', 'bad'),
            (self.rating['prediction'], 'direction', 'bad'), (self.rating['prediction'], 'bar', 0),
            (self.rating['prediction']['grades'], 'pt', 'B'), (self.snapshot['dataset'], 'period', '1d'),
            (self.snapshot['dataset']['bars'][2], 'time', 'changed'),
        ):
            with patch.dict(target, {key: value}):
                self.replace_rating()
                self.reject('刷新')
        self.prepare.assert_not_called()
