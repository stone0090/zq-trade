"""GT samples use the same persisted rows, effective ratings and filter contract.

All data, CSV projections and charts live under a temporary directory.  These
checks exercise user operations through the real routes with network disabled.
"""
import csv
import io
import json
import socket
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from web import config
from web.app import app
from web.database import init_db


class GTQualificationTests(unittest.TestCase):
    def test_saved_joint_platform_shows_the_same_consolidation_for_dl_pt_and_lk(self):
        from web.services.gt_rating_basis import saved
        from web.services.gt_rating_display import market_digest

        bars = [{'time': str(i), 'Low': 10.0, 'High': 10.3} for i in range(101)]
        bars[25].update(Low=10.4, High=10.6)
        bars[70].update(Low=10.4, High=10.6)
        dataset = {'bars': bars, 'cutoff': bars[-1]['time']}
        prediction = {'bar': 100, 'direction': 'long', 'entry_sha': market_digest(dataset),
                      'grades': {'dl': 'S', 'pt': 'C', 'lk': 'B'}}
        proof = {'span': [0, 99], 'band': [10.4, 10.5], 'comparison_band': [10.45, 10.55],
                 'rounds': [[25, 25, 26], [70, 70, 71]]}
        rating = {'prediction': prediction, 'joint_platform': proof}

        basis = saved(None, {'dataset': dataset}, rating)
        self.assertEqual(basis['marks']['dl'], basis['marks']['lk'])
        self.assertEqual(basis['marks']['pt'][:2], basis['marks']['dl'])
        self.assertIn('K71 触价，K72 退离', basis['lines']['pt'])

        bars[71]['High'] = 10.5
        prediction['entry_sha'] = market_digest(dataset)
        with self.assertRaisesRegex(ValueError, '尚未从两个候选价带退离'):
            saved(None, {'dataset': dataset}, rating)

    def test_incomplete_launch_stays_marked_as_a_candidate_in_evidence(self):
        from web.services.gt_rating_display import ty_span_line

        evidence = {'span': [490, 497], 'launch': 498}
        self.assertEqual(ty_span_line(evidence), '尾部 K491–K498，启动 K499。')
        self.assertEqual(ty_span_line({**evidence, 'launch_confirmed': False}),
                         '尾部候选 K491–K498，K499 为拟启动点，评估收线尚未确认穿越平台。')

    def test_sf_excludes_prior_releases_only_outside_the_same_structure(self):
        from web.services.sf_band_reentry import qualified, releases_before_structure

        mark = [110, 219, 12.3, 12.5]
        parent = [110, 220]
        bars = [{'Open': 12.4, 'High': 12.4, 'Low': 12.4, 'Close': 12.4} for _ in range(221)]
        earlier = [(30, 109, .8), (120, 135, .44)]
        observed = releases_before_structure(bars, 'long', mark, parent, 220, earlier)
        self.assertEqual(observed['older_structure_runs'], [(30, 109)])
        overlap = [*earlier, (109, 130, .7)]
        observed = releases_before_structure(bars, 'long', mark, parent, 220, overlap)
        self.assertEqual(observed['older_structure_runs'], [(30, 109), (109, 130)])
        self.assertIsNone(releases_before_structure(bars, 'long', mark, parent, 220,
                                                   [*earlier, (110, 130, .7)]))
        self.assertIsNone(releases_before_structure(bars, 'long', mark, [100, 220], 220, earlier))
        self.assertIsNone(releases_before_structure(bars, 'long', [110, 170, 12.3, 12.5],
                                                   parent, 220, earlier))
        bars[115]['Close'] = 12.51
        self.assertIsNone(releases_before_structure(bars, 'long', mark, parent, 220, overlap))
        self.assertIsNotNone(releases_before_structure(bars, 'short', mark, parent, 220, overlap))
        bars[116]['Close'] = 12.29
        self.assertIsNone(releases_before_structure(bars, 'short', mark, parent, 220, overlap))

        entry = {'bar': 220, 'direction': 'long', 'entry_sha': 'fixed'}
        prediction = {**entry, 'grades': {'dl': 'S', 'pt': 'A', 'lk': 'B', 'sf': '2nd'}}
        self.assertTrue(qualified(prediction, {**entry, 'sf': '1st'}))
        self.assertFalse(qualified(prediction, {**entry, 'bar': 219, 'sf': '1st'}))

    def test_platform_recalculates_the_same_proven_band_for_a_and_b(self):
        from web.services.gt_rating_qualification import platform_qualification

        entry = dict(bar=120, direction='short', entry_sha='fixed')
        grades = dict(dl='S', pt='A', lk='B', sf='2nd', ty='A', dn='A')
        prediction = {**entry, 'grades': grades}
        result = {'prediction': prediction, 'ty_observation': {'launch': 120}}
        context = SimpleNamespace(dataset='fixed')
        price = SimpleNamespace(facts={})
        engine = SimpleNamespace(observations=lambda *_: (context, {'selected_structure': [0, 119]}, {}, price),
                                 menu=lambda _: [])
        verified = {**grades, 'pt': 'C', 'sf': '不适用', 'ty': '不适用', 'dn': '不适用'}

        def branch(_, __, ___, current, reference):
            control = {**grades, 'dn': 'S'}
            return {'effective': True, 'result': {**current, 'grades': verified if reference['pt'] == 'C' else control}}

        worker = SimpleNamespace(ty=SimpleNamespace(engine=engine, bank=None),
                                 deps=SimpleNamespace(digest=lambda value: value, with_reference_letters=branch))
        market = {'bars': [{'Close': 7}] * 120 + [{'Close': 5}]}
        with patch('web.services.gt_rating_qualification.completed_platform_rounds', return_value=[]):
            self.assertIs(platform_qualification(market, result, worker, lambda *_: None), result)
            self.assertIs(platform_qualification(market, result, worker, lambda *_: [40, 119, 6, 7]), result)
            watching = {'bars': [*market['bars'][:-1], {'Close': 6.2}]}
            self.assertIs(platform_qualification(watching, result, worker, lambda *_: [0, 119, 6, 7]), result)
            corrected = platform_qualification(market, result, worker, lambda *_: [0, 119, 6, 7])
            self.assertEqual(corrected['prediction']['grades'], verified)
            result['prediction']['grades']['pt'] = 'B'
            corrected = platform_qualification(market, result, worker, lambda *_: [0, 119, 6, 7])
            self.assertEqual(corrected['prediction']['grades'], verified)
            self.assertEqual(corrected['basis']['pt_mark'], [0, 119, 6, 7])
            saved = {**result, 'basis': {'pt_mark': [0, 119, 6, 7]}}
            self.assertEqual(platform_qualification(market, saved, worker)['prediction']['grades'], verified)
        price.facts['selected_band'] = (6, 8)
        with patch('web.services.gt_rating_qualification.completed_platform_rounds',
                   side_effect=[[], [(0, 1, 2), (5, 6, 7), (8, 9, 10)]]):
            self.assertIs(platform_qualification(market, result, worker, lambda *_: [0, 119, 6, 7]), result)

    def test_reviewed_short_dl_is_drawn_with_its_failed_grade(self):
        from web.services.chart_coordinates import sanitize

        reviewed = {'dl_review': [164, 233]}
        failed = {'bar': 236, 'grades': {'dl': 'C'}}
        self.assertEqual(sanitize(reviewed, failed), reviewed)
        passing = {**failed, 'grades': {'dl': 'S'}}
        self.assertEqual(sanitize(reviewed, passing), {})

    def test_frozen_adjudication_is_kept_only_at_the_verified_entry(self):
        from web.services import gt_rating

        verified = dict(bar=3, direction='short', entry_sha='reviewed')
        frozen = {'sha256': 'market'}
        previous = {'prediction': verified, 'adjudication': {'source': 'prior reviewed range'}}
        with (patch.object(gt_rating, 'read_snapshot', return_value=frozen),
              patch.object(gt_rating, 'saved', return_value=previous),
              patch.object(gt_rating, 'evaluate', return_value={'prediction': verified}) as evaluate,
              patch.object(gt_rating, 'record', side_effect=lambda _, stock, snapshot, result: result)):
            self.assertEqual(gt_rating.rate('db', 'stock'), {**previous, 'input_sha': 'market'})
            next_result = {'prediction': {**verified, 'bar': 4, 'entry_sha': 'new-entry'}}
            evaluate.return_value = next_result
            self.assertIs(gt_rating.rate('db', 'stock'), next_result)

    def test_platform_rounds_merge_adjacent_touches_and_ignore_launch(self):
        from web.services.gt_rating_qualification import completed_platform_rounds

        market = [
            {'High': high, 'Low': low, 'Close': close}
            for high, low, close in (
                (10.1, 9.9, 10), (10.18, 9.98, 10.12), (9.7, 9.5, 9.6),
                (10.1, 9.9, 10), (9.7, 9.5, 9.6), (10.2, 9.9, 10.12),
            )
        ]
        close = completed_platform_rounds(market, 0, 5, (10, 10.15), 'long')
        self.assertEqual(close, [(0, 1, 2), (3, 3, 4)])
        mirrored = [{name: -row[source] for name, source in (
            ('High', 'Low'), ('Low', 'High'), ('Close', 'Close'))} for row in market]
        self.assertEqual(completed_platform_rounds(mirrored, 0, 5, (-10.15, -10), 'short'), close)

    def test_platform_recovery_requires_evidence_at_the_same_band(self):
        from web.services.gt_rating_basis import saved
        from web.services.gt_rating_display import market_digest
        from web.services.gt_rating_qualification import (
            recovery_before_adjustment,
            unconfirmed_platform_recovery,
        )

        closes = [9.4] * 80 + [9.4, 9.7, 10.1, 9.7, 9.4, 9.8, 10.1, 9.5, 9.3, 9.7,
                               10.55, 10.45, 9.55, 9.7, 9.9, 10.04, 10.02, 9.8, 9.6, 10.5]
        opens = [closes[0], *closes[:-1]]
        bars = [{'id': i, 'time': str(datetime(2026, 1, 1) + timedelta(hours=i)),
                 'Open': opened, 'Close': closed, 'High': max(opened, closed) + .1,
                 'Low': min(opened, closed) - .1, 'Volume': 100}
                for i, (opened, closed) in enumerate(zip(opens, closes))]
        comparison = SimpleNamespace(resistance_zone_low=9.98, resistance_zone_high=10.22)
        with patch('core.analyzer.platform.analyze_platform', return_value=comparison):
            proof = unconfirmed_platform_recovery(bars, 0, 99, 99, (10, 10.2), 'long', 'us', None)
            self.assertEqual(proof['evaluated']['reset'], [92, 92])
            self.assertEqual(proof['evaluated']['rounds'], [[94, 97, 98]])
            gap = [*bars[:92], {**bars[92], 'Open': 9.55, 'High': 9.65}, *bars[93:]]
            self.assertIsNone(unconfirmed_platform_recovery(gap, 0, 99, 99, (10, 10.2), 'long', 'us', None))

            tail_bars = bars[:99]
            for index, (opened, closed) in enumerate(
                [(9.6, 9.72), (9.72, 9.95), (9.95, 9.78), (9.78, 9.6), (9.6, 10.5)], 99
            ):
                tail_bars.append({
                    'id': index, 'time': str(datetime(2026, 1, 1) + timedelta(hours=index)),
                    'Open': opened, 'Close': closed, 'High': max(opened, closed) + .1,
                    'Low': min(opened, closed) - .1, 'Volume': 100,
                })
            args = (tail_bars, 0, 103, 103, (10, 10.2), 'long', 'us', None)
            adjusted = recovery_before_adjustment(*args, {'span': [99, 102], 'launch': 103})
            self.assertEqual(adjusted['evaluated'], proof['evaluated'])
            self.assertEqual(adjusted['adjustment'], [99, 102])
            self.assertIsNone(recovery_before_adjustment(*args, {'span': [99, 101], 'launch': 102}))
            continuing_contact = [*tail_bars]
            for index in (98, 99):
                continuing_contact[index] = {**continuing_contact[index], 'High': 10.05}
            self.assertIsNone(recovery_before_adjustment(
                continuing_contact, *args[1:], {'span': [99, 102], 'launch': 103}
            ))

            comparison.resistance_zone_low, comparison.resistance_zone_high = 10.25, 10.45
            self.assertIsNone(unconfirmed_platform_recovery(bars, 0, 99, 99, (10, 10.2), 'long', 'us', None))

        dataset = {'bars': bars, 'cutoff': bars[-1]['time']}
        prediction = {'bar': 99, 'direction': 'long', 'entry_sha': market_digest(dataset),
                      'grades': {'dl': 'S', 'pt': 'C'}}
        rating = {'prediction': prediction, 'platform_recovery': {**proof, 'span': [0, 98]}}
        evidence = saved(None, {'dataset': dataset}, rating)
        self.assertEqual(evidence['marks']['pt'], [0, 98, 10, 10.2])
        self.assertIn('K95–K98', evidence['lines']['pt'])
        proof['evaluated']['contacts'] = [[93, 97]]
        with self.assertRaisesRegex(ValueError, '后续触价与冻结行情不符'):
            saved(None, {'dataset': dataset}, rating)

    def test_platform_reset_requires_contact_to_have_ended(self):
        from web.services.gt_rating_qualification import settled_platform_traversal

        event = {'span': [94, 98], 'body_reaches_far_side': [96],
                 'role': 'unbounded_contact', 'next_bar': None, 'origin_side_closed_beyond': [96]}
        self.assertFalse(settled_platform_traversal(event))
        completed = {**event, 'role': 'crossed_and_returned', 'next_bar': 99}
        self.assertTrue(settled_platform_traversal(completed))
        self.assertFalse(settled_platform_traversal({**completed, 'origin_side_closed_beyond': []}))
        self.assertTrue(settled_platform_traversal({**completed, 'role': 'through_toward_origin'}))

    def test_boxed_release_can_confirm_on_third_bar_but_old_break_prevents_reset(self):
        from web.services.sf_band_reentry import contained_release_runs

        market = [{'Close': price, 'Open': price, 'Low': price}
                  for price in [11.5, 11, 10, 10.7, 11, 10.2, 10.8, 10.3, 10.5, 10.8, 11.3]]
        market[4]['Low'] = 9.9
        prediction = {'bar': 10, 'direction': 'long'}
        runs = [(2, 3, .7), (5, 6, .7)]
        self.assertEqual(contained_release_runs(market, prediction, (0, 7, 11, 11.1), 8, runs), [(2, 3), (5, 6)])
        self.assertEqual(contained_release_runs(market, prediction, (0, 7, 11, 11.1), 8, runs[:1]), [])
        market[3]['Close'] = 11.2
        self.assertEqual(contained_release_runs(market, prediction, (0, 7, 11, 11.1), 8, runs), [])

    def test_first_gap_preserves_earlier_independent_price_departure(self):
        from web.services.sf_band_reentry import first_gap_from_range

        bars = [dict(Open=o, High=h, Low=low, Close=c) for o, h, low, c in (
            (10.8, 11.2, 10.2, 11), (10.3, 10.45, 10.2, 10.4), (10.4, 10.85, 10.3, 10.8),
            (10.8, 11.12, 10.7, 11.05), (10.7, 10.8, 10.3, 10.5), (10.5, 10.7, 10.4, 10.6),
            (11.5, 11.7, 11.0, 11.65), (11.65, 11.9, 11.6, 11.85),
        )]
        prediction = {'bar': 7, 'direction': 'long'}
        platform = (0, 5, 11.1, 11.3)
        overlapping = [(1, 2, .83), (1, 3, .78), (2, 3, .73)]
        self.assertEqual(first_gap_from_range(bars, prediction, platform, 6, overlapping),
                         [(1, 2), (1, 3), (2, 3)])
        bars[3] = {**bars[3], 'High': 11.27, 'Close': 11.25}
        self.assertEqual(first_gap_from_range(bars, prediction, platform, 6, overlapping), [])

    def test_same_entry_tail_rejection_recalculates_formal_dn(self):
        from web.services.gt_rating_qualification import standard_tail

        prediction = dict(bar=4, direction='short', entry_sha='fixed', grades=dict(ty='A', dn='A'))
        observation = dict(bar=4, direction='short', entry_sha='fixed', ty='C', span=[0, 3], launch=4)
        worker = SimpleNamespace(ty=SimpleNamespace(frame=lambda *_: {'launch': 4},
            editor=lambda *args, **kwargs: {**prediction, 'grades': {'ty': kwargs['grade'], 'dn': '不适用'}}))
        result = {'prediction': prediction, 'ty_observation': observation, 'ty_reason': '尾部重新扩张'}
        corrected = standard_tail({'bars': [None]*5}, result, worker)
        self.assertEqual(corrected['prediction']['grades'], dict(ty='C', dn='不适用'))
        other = {**result, 'ty_observation': {**observation, 'entry_sha': 'other'}}
        self.assertIs(standard_tail({'bars': [None]*5}, other, worker), other)

    def test_pending_tail_checks_opposing_candle_against_bound_platform(self):
        from web.services.gt_rating_qualification import standard_tail

        grades = {'dl': 'S', 'pt': 'B', 'lk': 'B', 'sf': '2nd', 'ty': 'B', 'dn': '待定'}
        prediction = dict(bar=4, direction='short', entry_sha='fixed', grades=grades)
        observation = dict(bar=4, direction='short', entry_sha='fixed', ty='B', span=[0, 3], launch=4)
        result = {'prediction': prediction, 'ty_observation': observation}
        worker = SimpleNamespace(ty=SimpleNamespace(frame=lambda *_: {'launch': 4}, editor=Mock(
            return_value={**prediction, 'grades': {**grades, 'ty': '不适用', 'dn': '不适用'}})))
        bars = [dict(Close=price) for price in (2.32, 2.30, 2.32, 2.31)]
        bars.append(dict(Open=2.32, Low=2.32, High=2.34, Close=2.33))
        market = {'bars': bars}

        corrected = standard_tail(market, result, worker, lambda *_: (0, 3, 2.288, 2.292))
        self.assertEqual(corrected['prediction']['grades'], {**grades, 'ty': '不适用', 'dn': '不适用'})
        self.assertIsNone(corrected['ty_observation']['launch'])
        self.assertIsNone(corrected['ty_observation']['span'])
        self.assertIs(standard_tail(market, result, worker, lambda *_: (0, 3, 2.35, 2.36)), result)
        self.assertIs(standard_tail(market, result, worker, lambda *_: None), result)


class GTLibraryListTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gt-unified-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.database = self.base / 'library.db'
        self.csv = self.base / 'labels.csv'
        self.charts = self.base / 'charts'
        self.charts.mkdir()
        config_patch = patch.multiple(
            config, DATA_DIR=self.base, DB_PATH=self.database,
            LABELED_CASES_CSV=self.csv, CHARTS_DIR=self.charts,
            LOG_DIR=self.base / 'logs', IMPORT_LABELED_CASES=False,
            SCHEDULER_ENABLED=False)
        config_patch.start()
        self.addCleanup(config_patch.stop)
        for function in ('connect', 'connect_ex'):
            blocker = patch.object(socket.socket, function,
                                   side_effect=AssertionError('GT tests must stay offline'))
            blocker.start()
            self.addCleanup(blocker.stop)
        init_db()
        self.client = TestClient(app)
        with sqlite3.connect(self.database) as conn:
            specs = [
                # Partial human evaluation must suppress the whole system group.
                ('human', '300162', '原人工样本', 'cn', '2026-10-02 15:00:00', 'completed', 1, 'entry'),
                ('system', 'EFOR', '周会开仓样本', 'us', '2026-10-01 10:30:00', 'completed', 1, 'entry'),
                ('empty', 'IRDM', '空标注行', 'us', '2026-09-30 10:30:00', 'error', 1, 'entry'),
                ('notes', 'ALGM', '只有维度备注', 'us', '2026-09-29 10:30:00', 'pending', 1, 'entry'),
                # Membership must not depend on whether a cutoff is confirmed.
                ('unknown', 'TDAY', '截止尚未确认', 'us', None, 'pending', 1, 'entry'),
                ('holding', '688023', '周会持仓样本', 'cn', '2026-09-28 10:30:00', 'completed', 1, 'holding'),
                ('universe', '600000', '品种库记录', 'cn', None, 'completed', 0, 'entry'),
            ]
            for index, row in enumerate(specs):
                conn.execute('''INSERT INTO stocks
                    (id,symbol,symbol_name,market,end_date,status,is_gt_sample,sample_purpose,
                     kline_end_time,dl_grade,pt_grade,lk_grade,sf_grade,ty_grade,dn_grade,
                     conclusion,position_size,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,'S','S','A','1st','A','S',
                            '系统结论','1R做',?)''',
                    (*row, row[4], f'2026-10-01T00:00:{index:02d}'))
                if row[6] and row[4]:
                    from web.services.gt_rating import RELEASE_SHA
                    source = 'frozen-' + row[0]
                    evidence = {'dataset': {'period': '1h'}, 'sha256': source}
                    conn.execute('INSERT INTO gt_analysis_inputs VALUES (?,?,?,?,?,?)',
                                 (row[0],row[4],None,json.dumps(evidence),'{}',row[4]))
                    result = {'grades': {'dl_grade':'S','pt_grade':'S','lk_grade':'A',
                                         'sf_grade':'1st','ty_grade':'A','dn_grade':'S'},
                              'score_card': {'conclusion_lines': ['系统结论']}}
                    conn.execute('INSERT INTO gt_current_ratings VALUES (?,?,?,?,?,?)',
                                 (row[0],RELEASE_SHA,source,source,row[4],json.dumps(result)))
            conn.execute("UPDATE stocks SET monitoring_state='enabled',watch_status='watching' WHERE id='universe'")
            for label_id, stock_id, dl, note, verdict, reason in [
                ('human-label', 'human', 'B', '人工只填DL', None, ''),
                ('empty-label', 'empty', None, '', None, ''),
                ('notes-label', 'notes', None, '提醒以后看量', None, ''),
            ]:
                conn.execute('''INSERT INTO labels
                    (id,stock_id,dl_grade,dl_note,verdict,reason,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,'2026-10-01','2026-10-01')''',
                    (label_id, stock_id, dl, note, verdict, reason))
            for tag_id, name in [('old-tag', '原标签'), ('weekly-tag', '周会 2026-10-03'),
                                 ('unused-tag', '空标签'), ('universe-tag', '仅品种库')]:
                conn.execute('INSERT INTO tags VALUES (?,?,?)', (tag_id, name, '2026-10-01'))
            for pair in [('human', 'old-tag'), ('system', 'weekly-tag'),
                         ('unknown', 'weekly-tag'), ('holding', 'weekly-tag'),
                         ('universe', 'universe-tag')]:
                conn.execute('INSERT INTO stock_tags VALUES (?,?)', pair)

    def listing(self, **params):
        response = self.client.get('/api/stocks', params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def row(self, stock_id):
        return next(row for row in self.listing(page_size=100)['items'] if row['id'] == stock_id)

    def export_rows(self, **params):
        response = self.client.get('/api/export', params=params)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('text/csv', response.headers['content-type'])
        return list(csv.DictReader(io.StringIO(response.text.lstrip('\ufeff'))))

    def snapshot(self):
        with sqlite3.connect(self.database) as conn:
            return {table: conn.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
                    for table in ('stocks', 'labels', 'tags', 'stock_tags')}

    def test_annotations_renders_all_scope_count_including_test_set(self):
        with patch('web.app.gt_holdout.store.membership', return_value=['test-1', 'test-2']):
            response = self.client.get('/annotations')
        self.assertEqual(response.status_code, 200)
        self.assertIn('全部<span class="text-xs opacity-60"> (8)</span>', response.text)
        self.assertIn('let allScopeCount = 8;', response.text)
        self.assertIn(
            "renderLibraryTagFilter(document.getElementById('tag-chips'), "
            "[...splitTags, testTag, ...additionalTags, ...qualityTags], "
            "currentTag, filterByTag, allScopeCount);",
            response.text,
        )

    def test_shared_tag_filter_accepts_optional_count(self):
        response = self.client.get('/universe')
        self.assertEqual(response.status_code, 200)
        self.assertIn('function renderLibraryTagFilter(container, tags, selected, onSelect, allCount)', response.text)
        self.assertIn('if (allCount !== undefined && allCount !== null) allTag.stock_count = allCount;', response.text)
        self.assertIn(
            "renderLibraryTagFilter(document.getElementById('tag-chips'),tagOptions,filters.tag,"
            "name=>{filters.tag=name;renderTagChips();applyFilters();});",
            response.text,
        )

    def test_new_rating_keeps_main_chain_grades_when_independent_observations_differ(self):
        from web.services.gt_rating import RELEASE_SHA, record
        from web.services.gt_rating_display import market_digest

        cutoff = '2026-10-01 10:30:00'
        dataset = {'cutoff': cutoff, 'bars': [{'time': '2026-10-01 09:30:00'}, {'time': cutoff}]}
        digest = market_digest(dataset)
        grades = dict(dl='S', pt='A', lk='B', sf='2nd', ty='A', dn='A')
        entry = dict(bar=1, direction='long', entry_sha=digest)
        result = record(self.database, 'system', {'sha256': digest, 'dataset': dataset}, {
            'release': RELEASE_SHA,
            'input_sha': digest,
            'prediction': {**entry, 'grades': grades, 'group': '近2周有机会'},
            'sf_observation': {**entry, 'sf': '1st'},
            'ty_observation': {**entry, 'ty': 'C', 'span': [0, 0], 'launch': 1},
        })
        self.assertEqual(result['grades'], {dim + '_grade': grade for dim, grade in grades.items()})
        self.assertEqual(result['score_card']['ty_result']['score'], 'A')
        self.assertEqual(result['ty_observation']['ty'], 'C')
        self.assertEqual(result['sf_observation']['sf'], '1st')

    def test_default_query_uses_gt_identity_even_without_confirmed_cutoff(self):
        default = self.listing(page_size=100)
        self.assertEqual(default['total'], 6)
        self.assertEqual({row['id'] for row in default['items']},
                         {'human', 'system', 'empty', 'notes', 'unknown', 'holding'})
        self.assertTrue(all(row['is_gt_sample'] for row in default['items']))
        self.assertIsNone(self.row('unknown')['end_date'])
        for old_flag in ('true', 'false'):
            self.assertEqual(self.listing(page_size=100, include_candidates=old_flag), default)
        # Host name must not change the backend sample universe.
        for host in ('localhost:8000', '127.0.0.1:8000'):
            response = self.client.get('/api/stocks?search=EFOR', headers={'Host': host})
            self.assertEqual(response.status_code, 200)
            self.assertEqual([r['id'] for r in response.json()['items']], ['system'])

    def test_partial_human_is_one_group_for_list_detail_and_filters(self):
        human = self.row('human')
        self.assertEqual(human['grade_source'], 'human')
        self.assertEqual(human['label_status'], 'labeled')
        self.assertEqual(human['dl_grade'], 'B')
        for column in ('pt_grade', 'lk_grade', 'sf_grade', 'ty_grade', 'dn_grade'):
            self.assertIsNone(human[column], column)
        self.assertIsNone(human['position_size'])
        self.assertEqual(human['conclusion'], '')
        detail = self.client.get('/api/stocks/human').json()
        for key in ('dl_grade', 'pt_grade', 'lk_grade', 'sf_grade', 'ty_grade',
                    'dn_grade', 'position_size', 'conclusion', 'grade_source', 'label_status'):
            self.assertEqual(detail[key], human[key], key)
        self.assertNotIn('human', {r['id'] for r in self.listing(pt='A')['items']})
        self.assertIn('human', {r['id'] for r in self.listing(dl='B')['items']})
        self.assertNotIn('human', {r['id'] for r in self.listing(dl='A')['items']})
        self.assertEqual(self.row('system')['grade_source'], 'system')
        self.assertEqual(self.row('system')['pt_grade'], 'S')

    def test_replaced_market_evidence_hides_the_previous_system_result(self):
        with sqlite3.connect(self.database) as conn:
            conn.execute("""UPDATE gt_analysis_inputs SET evidence_json='{"sha256":"replacement"}'
                            WHERE stock_id='human'""")
        row = self.row('human')
        self.assertIsNone(row['system_judgment']['dl_grade'])
        self.assertEqual(row['human_gt']['dl_grade'], 'B')
        self.assertIsNone(self.client.get('/api/stocks/human').json()['score_card'])

    def test_both_evaluations_remain_independent_for_partial_human(self):
        human = self.row('human')
        self.assertEqual(human['system_judgment']['dl_grade'], 'S')
        self.assertEqual(human['system_judgment']['pt_grade'], 'S')
        self.assertIsNone(human['system_judgment']['position_size'])
        self.assertEqual(human['system_judgment']['conclusion'], '系统结论')
        self.assertEqual(human['human_gt']['dl_grade'], 'B')
        self.assertIsNone(human['human_gt']['pt_grade'])
        self.assertIsNone(human['human_gt']['position_size'])
        self.assertEqual(human['human_gt']['conclusion'], '')
        for stock_id in ('system', 'empty', 'notes'):
            self.assertIsNone(self.row(stock_id)['human_gt'])
        self.client.put('/api/stocks/system/label', json={'verdict':'等待','reason':'人工判断理由'})
        current = self.row('system')
        self.assertEqual(current['human_gt']['position_size'], '等待')
        self.assertEqual(current['human_gt']['conclusion'], '人工判断理由')
        self.assertEqual(current['system_judgment']['conclusion'], '系统结论')

    def test_explicit_rating_filter_sources_match_export_and_never_fill_human_gaps(self):
        for source, criterion, includes_human in [
            ('system', {'dl':'A'}, True), ('human', {'dl':'A'}, False),
            ('human', {'dl':'B'}, True), ('human', {'pt':'A'}, False),
            ('system', {'pt':'A'}, True),
        ]:
            params={'rating_source':source, **criterion}
            expected={r['id'] for r in self.listing(page_size=100, **params)['items']}
            self.assertEqual('human' in expected, includes_human)
            self.assertEqual('holding' in expected,source=='system')
            listed={r['symbol'] for r in self.listing(page_size=100, **params)['items']}
            self.assertEqual({r['symbol'] for r in self.export_rows(**params)},listed)
        for endpoint in ('/api/stocks','/api/export'):
            self.assertEqual(self.client.get(endpoint,params={'rating_source':'invalid'}).status_code,422)

    def test_final_annotation_values_can_be_saved_filtered_and_exported(self):
        valid_setup = {'dl_grade': 'S', 'pt_grade': 'B', 'lk_grade': 'A'}
        cases = (
            ({'dl_grade': 'C'}, {'dl': 'C', 'pt': '不适用'}),
            ({**valid_setup, 'sf_grade': '3rd'}, {'sf': '3rd', 'ty': '不适用'}),
            ({**valid_setup, 'sf_grade': '2nd', 'ty_grade': '未形成'}, {'ty': '未形成', 'dn': '不适用'}),
        )
        for submitted, expected in cases:
            saved = self.client.put('/api/stocks/human/label', json=submitted)
            self.assertEqual(saved.status_code, 200, saved.text)
            for dimension, grade in expected.items():
                with self.subTest(dimension=dimension, grade=grade):
                    params = {'rating_source': 'human', dimension: grade}
                    listed = self.listing(**params)['items']
                    self.assertEqual([row['id'] for row in listed], ['human'])
                    exported = self.export_rows(**params)
                    self.assertEqual([row['label_' + dimension.upper()] for row in exported], [grade])
        self.assertEqual(self.listing(dl='C', rating_source='system')['total'], 0)

    def test_label_status_excludes_empty_and_note_only_rows_and_ignores_job_state(self):
        self.assertEqual({r['id'] for r in self.listing(label_status='labeled')['items']}, {'human'})
        self.assertEqual({r['id'] for r in self.listing(label_status='unlabeled')['items']},
                         {'system', 'empty', 'notes', 'unknown', 'holding'})
        for stock_id, status in [('empty', 'error'), ('notes', 'pending'), ('system', 'completed')]:
            row = self.row(stock_id)
            self.assertEqual(row['status'], status)
            self.assertEqual(row['label_status'], 'unlabeled')
            self.assertEqual(row['grade_source'], 'system')
        self.assertEqual(self.client.get('/api/stocks?label_status=pending').status_code, 422)

    def test_save_then_clear_human_changes_one_status_and_effective_group(self):
        saved = self.client.put('/api/stocks/system/label', json={'dl_grade': 'S'})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(self.row('system')['label_status'], 'labeled')
        self.assertEqual(self.row('system')['grade_source'], 'human')
        self.assertIsNone(self.row('system')['pt_grade'])
        cleared = self.client.put('/api/stocks/system/label', json={})
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertEqual(self.row('system')['label_status'], 'unlabeled')
        self.assertEqual(self.row('system')['grade_source'], 'system')
        self.assertEqual(self.row('system')['pt_grade'], 'S')
        self.assertIsNone(self.client.get('/api/stocks/system/label').json())
        # A textual human conclusion is also an intentional human evaluation.
        self.assertEqual(self.client.put('/api/stocks/system/label', json={'reason': '人工判断等待'}).status_code, 200)
        self.assertEqual(self.row('system')['label_status'], 'labeled')
        self.assertIsNone(self.row('system')['dl_grade'])

    def test_holding_uses_same_grades_filters_and_manual_labels(self):
        holding = self.row('holding')
        self.assertEqual(holding['sample_purpose'], 'holding')
        self.assertEqual(holding['system_judgment']['dl_grade'], 'S')
        self.assertEqual(holding['dl_grade'], 'S')
        for criterion in ({'dl': 'B'}, {'pt': 'A'}, {'sf': '2nd'}, {'dn': 'A'}):
            self.assertIn('holding', {r['id'] for r in self.listing(**criterion)['items']})
        self.assertEqual(self.client.put('/api/stocks/holding/label', json={'dl_grade':'A','reason':'人工复核'}).status_code, 200)
        self.assertEqual(self.row('holding')['label_status'], 'labeled')
        self.assertEqual(self.row('holding')['dl_grade'], 'A')
        detail=self.client.get('/api/stocks/holding').json()
        self.assertEqual(detail['dl_grade'],'A')

    def test_real_tags_work_for_single_edit_batch_edit_and_rename(self):
        weekly = self.listing(tag='周会 2026-10-03')
        self.assertEqual({r['id'] for r in weekly['items']}, {'system', 'unknown', 'holding'})
        tags = self.client.get('/api/tags').json()
        self.assertEqual(next(t['stock_count'] for t in tags if t['name'] == '周会 2026-10-03'), 3)
        updated = self.client.put('/api/stocks/unknown', json={'tags': ['手动复核']})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(self.client.get('/api/stocks/unknown').json()['tags'], ['手动复核'])
        self.assertEqual(self.listing(tag='手动复核')['total'], 1)
        batch = self.client.post('/api/stocks/batch-update', json={
            'stock_ids': ['human', 'system'], 'tags': ['跨来源批量标签'], 'tag_mode': 'add'})
        self.assertEqual(batch.status_code, 200, batch.text)
        self.assertEqual({r['id'] for r in self.listing(tag='跨来源批量标签')['items']}, {'human', 'system'})
        new_tag = next(t for t in self.client.get('/api/tags').json() if t['name'] == '跨来源批量标签')
        self.assertEqual(new_tag['stock_count'], 2)
        rename = self.client.put('/api/tags/' + new_tag['id'], json={'name': '统一复核'})
        self.assertEqual(rename.status_code, 200)
        self.assertEqual(self.listing(tag='跨来源批量标签')['total'], 0)
        self.assertEqual(self.listing(tag='统一复核')['total'], 2)
        self.assertIn('统一复核', self.client.get('/api/stocks/system').json()['tags'])

    def test_export_matches_every_filter_and_includes_all_matching_pages(self):
        criteria = [{}, {'market': 'us'}, {'label_status': 'unlabeled'},
                    {'search': '周会'}, {'tag': '周会 2026-10-03'},
                    {'dl': 'A'}, {'pt': 'A'}, {'sf': '2nd'},
                    {'tag': '周会 2026-10-03', 'market': 'us', 'label_status': 'unlabeled', 'pt': 'A'}]
        for params in criteria:
            with self.subTest(params=params):
                listed = self.listing(page=1, page_size=1, **params)
                exported = self.export_rows(page=1, page_size=1, **params)
                self.assertEqual(len(exported), listed['total'])
                expected = {r['symbol'] for r in self.listing(page_size=100, **params)['items']}
                self.assertEqual({r['symbol'] for r in exported}, expected)
                self.assertNotIn('600000', {r['symbol'] for r in exported})
        by_id = self.export_rows(tag_id='weekly-tag')
        self.assertEqual({r['symbol'] for r in by_id}, {'EFOR', 'TDAY', '688023'})
        self.assertEqual(self.client.get('/api/export?label_status=pending').status_code, 422)

    def test_pagination_sort_and_read_only_routes_keep_one_persisted_universe(self):
        before = self.snapshot()
        whole = self.listing(page_size=100, sort_field='created_at', sort_order='desc')
        pages = [self.listing(page=i, page_size=2, sort_field='created_at', sort_order='desc')
                 for i in (1, 2, 3)]
        self.assertTrue(all(page['total'] == 6 and page['total_pages'] == 3 for page in pages))
        ids = [r['id'] for page in pages for r in page['items']]
        self.assertEqual(ids, [r['id'] for r in whole['items']])
        self.assertEqual(len(set(ids)), 6)
        self.assertEqual(self.client.get('/annotations').status_code, 200)
        self.assertEqual(self.client.get('/stocks/system?from_page=annotations').status_code, 200)
        self.export_rows()
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
