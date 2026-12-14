"""Synthetic hourly responses and an isolated attention ledger. No worker or HTTP."""
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from test_workflow_fixes import WorkflowFixture
from web import config
from web.database import get_db
from web.services import normal_quotes, opportunities, premarket_schedule, research_quotes, scanner
from web.services.opportunity_horizon import next_due


def local(day, hour=5, minute=10):
    stamp = datetime(2026, 12, day, hour, minute, tzinfo=ZoneInfo('Asia/Shanghai'))
    return stamp.astimezone().replace(tzinfo=None)


START = local(12)
NEXT = local(15)
OLD = '2026-10-05'
FRESH = '2026-12-11'


def yahoo(day):
    zone = 'America/New_York'
    start = datetime.fromisoformat(day + 'T15:30:00').replace(tzinfo=ZoneInfo(zone))
    quote = {'open':[10], 'high':[11], 'low':[9], 'close':[10], 'volume':[100]}
    response = Mock(status_code=200, _zq_source_receipt=None)
    response.json.return_value = {'chart': {'result': [{
        'meta': {'exchangeTimezoneName':zone, 'regularMarketTime':int(start.timestamp()) + 1801},
        'timestamp':[int(start.timestamp())], 'indicators':{'quote':[quote]},
    }]}}
    return response, 'query1', []


class StaleBackoffTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        with get_db() as conn:
            conn.execute("UPDATE stocks SET monitoring_state='enabled',opportunity_horizon='other' WHERE id='s'")
        self.error = self.rejection(START)

    def quotes(self, now, day):
        with patch.object(research_quotes, '_fetch_yahoo_response', return_value=yahoo(day)), \
             patch.object(research_quotes, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = now.astimezone()
            return normal_quotes.fetch_bars('TEST', 'us', now=now.astimezone())

    def rejection(self, now, day=OLD):
        with self.assertRaises(ValueError) as caught:
            self.quotes(now, day)
        return str(caught.exception)

    def submit(self, now, *, manual=False, expected=1, source=None):
        day = now.date().isoformat()
        with get_db() as conn:
            premarket_schedule.refresh(conn, now)
            conn.execute("INSERT OR IGNORE INTO scan_daily_targets(day,stock_id) VALUES(?,'s')", (day,))
        with patch.object(scanner, 'datetime') as clock, patch.object(scanner, 'get_task_manager') as manager:
            clock.now.return_value = now
            run = scanner.submit_scan(['s'] if manual else None, automatic=not manual,
                                      layer='attention', day=day, source=source)
            self.assertEqual(run['submitted'], expected)
            self.assertEqual(manager.return_value.submit.call_count, expected)
        return {'id':'task-' + run['run_id'], 'stock_id':'s', 'scan_run_id':run['run_id']}

    def record_failed_scan(self, now, error=None, **kwargs):
        task = self.submit(now, **kwargs)
        with patch.object(opportunities, 'datetime') as clock, get_db() as conn:
            clock.now.return_value = now
            opportunities.record_failure(conn, task, error or self.error)
        return self.stock()

    def ledger(self, now):
        with get_db() as conn:
            return dict(conn.execute("SELECT * FROM scan_daily_targets WHERE day=? AND stock_id='s'",
                                     (now.date().isoformat(),)).fetchone())

    def test_weekend_retry_survives_refresh_and_two_midnights(self):
        self.assertIn('行情未更新到最近一个交易日', self.error)
        self.assertIn('Yahoo', self.error)
        self.assertIn('2026-10-05T16:00:00-04:00', self.error)
        self.assertIn('2026-12-11T16:00:00-05:00', self.error)
        pending = {'joint_judgement':{'decision':'UNKNOWN', 'issues':[{'code':'visual_review_pending'}]}}
        with get_db() as conn:
            conn.execute("UPDATE stocks SET score_card_json=? WHERE id='s'", (json.dumps(pending),))
        retry = START + timedelta(minutes=2)
        self.assertEqual(self.record_failed_scan(START)['next_scan_at'], retry.isoformat())
        self.assertEqual(self.ledger(START)['retry_at'], retry.isoformat())
        self.submit(retry - timedelta(seconds=1), expected=0)
        stock = self.record_failed_scan(retry, self.rejection(retry))
        self.assertEqual(stock['next_scan_at'], NEXT.isoformat())
        self.assertIn('退避', stock['scan_error'])
        self.assertEqual(self.ledger(retry)['retry_at'], NEXT.isoformat())
        self.assertEqual(self.ledger(retry)['error'], stock['scan_error'])
        for now in [local(13, 0, 1), local(14, 0, 1), local(14, 21, 59), NEXT - timedelta(seconds=1)]:
            self.submit(now, expected=0)
            self.assertEqual(self.stock()['next_scan_at'], NEXT.isoformat())
        self.assertFalse((config.DB_PATH.parent / 'normal_quote_cache').exists())
        with get_db() as conn:
            self.assertFalse(conn.execute('SELECT 1 FROM scan_results').fetchone())
            self.assertFalse(conn.execute('SELECT 1 FROM notification_outbox').fetchone())
        fresh_reference = self.rejection(NEXT)
        self.assertIn('2026-12-14T16:00:00-05:00', fresh_reference)
        self.assertEqual(self.record_failed_scan(NEXT, fresh_reference)['next_scan_at'], (NEXT + timedelta(minutes=8)).isoformat())
        self.assertEqual(self.ledger(NEXT)['retry_at'], self.stock()['next_scan_at'])

    def test_changed_hour_and_unrelated_errors_keep_normal_retry_and_cap(self):
        changed = self.rejection(START, '2026-10-30')
        now = START
        for minutes, error in [(2, self.error), (4, changed), (8, 'offline'), (16, changed)]:
            stock = self.record_failed_scan(now, error)
            now += timedelta(minutes=minutes)
            self.assertEqual(stock['next_scan_at'], now.isoformat())
        self.assertIsNone(self.ledger(START)['retry_at'])
        self.assertIn('上限', self.ledger(START)['error'])
        self.submit(now, expected=0)

    def test_only_consecutive_same_reference_inside_window_counts(self):
        for minute in (5, 7):
            stock = self.record_failed_scan(local(12, 5, minute), manual=True)
            self.assertEqual(stock['scan_error'], self.error)
        first = self.record_failed_scan(START, manual=True)
        self.assertEqual(first['next_scan_at'], local(12, 5, 18).isoformat())
        changed = self.record_failed_scan(local(12, 5, 18), self.rejection(NEXT))
        self.assertEqual(changed['next_scan_at'], local(12, 5, 34).isoformat())

    def test_soon_and_research_are_excluded(self):
        with get_db() as conn:
            conn.execute("UPDATE stocks SET opportunity_horizon='soon' WHERE id='s'")
        self.record_failed_scan(START)
        self.assertEqual(self.record_failed_scan(local(12, 5, 12))['next_scan_at'], local(12, 5, 16).isoformat())
        with get_db() as conn:
            conn.execute("UPDATE stocks SET opportunity_horizon='week' WHERE id='s'")
        stock = self.record_failed_scan(local(12, 5, 16))
        self.assertEqual(stock['next_scan_at'], local(12, 5, 24).isoformat())
        self.assertEqual(self.record_failed_scan(local(12, 5, 17), manual=True, source='research_manual'), stock)
        with patch.object(research_quotes, '_fetch_yahoo_response', return_value=yahoo(OLD)):
            with self.assertRaises(ValueError) as caught:
                research_quotes.fetch_research_bars('TEST', 'us', START.astimezone())
        self.assertEqual(str(caught.exception), '行情未更新到最近一个交易日，请刷新行情后重试')

    def test_calendar_failure_preserves_rejection(self):
        self.record_failed_scan(START)
        with patch.object(premarket_schedule, 'following_plan', side_effect=ValueError('no calendar')):
            stock = self.record_failed_scan(local(12, 5, 12))
        self.assertEqual(stock['next_scan_at'], local(12, 5, 16).isoformat())
        self.assertEqual(stock['scan_error'], self.error)

    def test_selected_recheck_can_recover_before_next_window(self):
        self.record_failed_scan(START)
        self.assertEqual(self.record_failed_scan(local(12, 5, 12))['next_scan_at'], NEXT.isoformat())
        now = local(12, 5, 14)
        task = self.submit(now, manual=True)
        _, meta = self.quotes(now, FRESH)
        self.assertEqual(meta['mode'], 'closed')
        result = {'direction':'long', 'score_card':{'scan_execution_policy':'attention-v4'},
                  'grades':{'dl_grade':'C'}, 'market':'us', 'last_data_time':meta['closed_bar_end'],
                  'last_price':meta['price'], 'engine':'rules', 'schema_version':1, 'chart_path':None}
        validate = normal_quotes.analysis_mode
        with patch.object(normal_quotes, 'analysis_mode', side_effect=lambda m,t: validate(m,t,now.astimezone())), \
             get_db() as conn:
            opportunities.record_result(conn, task, result, config.CHARTS_DIR, now.isoformat())
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM scan_results').fetchone()[0], 1)
            self.assertFalse(conn.execute('SELECT 1 FROM notification_outbox').fetchone())
        stock = self.stock()
        self.assertEqual((stock['scan_failures'], stock['scan_error']), (0, None))
        self.assertEqual(stock['next_scan_at'], next_due('us', 'other', now.isoformat()))
        ledger = self.ledger(now)
        self.assertEqual((ledger['state'], ledger['failures'], ledger['retry_at'], ledger['error']),
                         ('completed', 0, None, None))

    def test_legacy_scan_failures_start_a_new_attention_window(self):
        with get_db() as conn:
            conn.execute("UPDATE stocks SET scan_failures=100, scan_error='旧原始文案' WHERE id='s'")
        retry = START + timedelta(hours=1)
        self.assertEqual(self.record_failed_scan(START)['next_scan_at'], retry.isoformat())
        self.assertEqual(self.record_failed_scan(local(12, 6, 11))['next_scan_at'], NEXT.isoformat())
        for day, hour, minute in (
            (12, 7, 12), (12, 8, 13),
            (13, 0, 0), (13, 1, 1), (13, 2, 2), (13, 3, 3),
            (14, 0, 0), (14, 1, 0), (14, 2, 1), (14, 3, 2),
        ):
            self.submit(local(day, hour, minute), expected=0)
        self.submit(NEXT, expected=1)
