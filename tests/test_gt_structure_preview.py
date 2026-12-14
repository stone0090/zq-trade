"""Offline synthetic cases for the fixed-entry preview."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from tests.test_gt_workbench import ACTIVE, FIRST, NEW, seed
from web.services import gt_structure_preview as adapter
from web.services.gt_rating_display import market_digest


class StructurePreviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'synthetic.sqlite'
        charts = patch.object(adapter.wb.config, 'CHARTS_DIR', self.path.parent)
        charts.start()
        self.addCleanup(charts.stop)
        with closing(sqlite3.connect(self.path)) as conn:
            seed(conn)
            conn.row_factory = sqlite3.Row
            self.stock = dict(conn.execute('SELECT * FROM stocks WHERE id=?', (FIRST,)).fetchone())
            self.snapshot = json.loads(self.stock.pop('score_card_json'))['input_evidence']
            self.result = json.loads(conn.execute(
                'SELECT result_json FROM gt_current_ratings WHERE stock_id=? AND release=?',
                (FIRST, ACTIVE)).fetchone()[0])
        ds = self.snapshot['dataset']
        prefix = dict(ds, bars=ds['bars'][:18], cutoff=ds['bars'][17]['time'])
        entry = dict(bar=17, direction='long', entry_sha=market_digest(prefix))
        self.result['prediction'].update(entry)
        self.result.update(record=entry['entry_sha'],
                           marks=dict(dl=[1, 15], pt=[1, 15, 10, 11], ty=[13, 15]),
                           ty_observation=dict(entry, ty='B', span=[13, 15], launch=16))
        templates = Path(__file__).resolve().parents[1] / 'web' / 'templates'
        self.template = Environment(loader=FileSystemLoader(templates), autoescape=True,
                                    undefined=StrictUndefined).get_template('gt_structure_preview.html')

    def read(self, release=ACTIVE, encoded=None):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('UPDATE gt_current_ratings SET result_json=? WHERE stock_id=? AND release=?',
                         (encoded or json.dumps(self.result), FIRST, ACTIVE))
        before = self.path.read_bytes()
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as conn, \
                patch.object(adapter.gt_rating_basis, 'replay') as replay:
            conn.row_factory = sqlite3.Row
            conn.execute('BEGIN')
            value = adapter.preview(conn, self.stock, self.snapshot, release)
            replay.assert_not_called()
            self.assertTrue(conn.in_transaction)
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(value['rating_status'], 'not_computed')
        self.assertNotIn('grades', value)
        json.dumps(value, allow_nan=False)
        self.html = self.template.render(structure_preview=value)
        self.assertIn('评分未计算', self.html)
        return value

    def missing(self, **kwargs):
        value = self.read(**kwargs)
        self.assertEqual(value['status'], 'insufficient_evidence')
        self.assertTrue(value['missing'])
        self.assertNotIn('evidence', value)

    def test_prefix_and_render(self):
        with patch.object(adapter.rating_v2, 'evaluate_structure',
                          wraps=adapter.rating_v2.evaluate_structure) as evaluate:
            value = self.read()
        self.assertEqual(value['status'], 'computed')
        self.assertEqual(value['v1']['entry']['entry_sha'], self.result['record'])
        bars = evaluate.call_args.kwargs['bars']
        self.assertEqual(len(bars), 18)
        self.assertEqual(bars[-1]['timestamp'], '2026-06-05T11:30:00+08:00')
        self.assertEqual(bars[-1]['volume'], 1005)
        self.assertEqual(value['evidence']['history_end'], 12)
        self.assertEqual(value['evidence']['bands'][0]['center'], 10.5)
        for text in ('K2–K16', '历史截至 K13', '非 V1 原值', '恢复轮次'):
            self.assertIn(text, self.html)

    def test_saved_basis_and_conflict(self):
        basis = dict(marks=self.result.pop('marks'))
        with patch.object(adapter.gt_rating_basis, 'saved', return_value=basis):
            self.assertEqual(self.read()['status'], 'computed')
            self.result['marks'] = dict(dl=[2, 15])
            self.missing()
            self.result['marks'] = dict(ty=[12, 15])
            self.missing()

    def test_missing_coordinates_are_itemized(self):
        marks = self.result['marks']
        ty = self.result['ty_observation']
        dl, pt, history = 'DL 父窗', 'PT 候选价带', 'TY 区间/历史截止'
        for keys, observed, expected in (
                ((), False, [dl, pt, history]), ((), True, [dl, pt]),
                (('pt',), True, [dl]), (('dl',), True, [pt]),
                (('dl', 'pt'), False, [history])):
            with self.subTest(keys=keys, observed=observed), \
                    patch.object(adapter.gt_rating_basis, 'saved', return_value=None) as saved:
                self.result['marks'] = {key: marks[key] for key in keys}
                if observed:
                    self.result['ty_observation'] = ty
                else:
                    self.result.pop('ty_observation', None)
                self.assertEqual(self.read()['missing'], expected)
                # B also reads optional display evidence when the PT mark is absent.
                self.assertEqual(saved.call_count, 1 if 'pt' in keys else 2)
                for label in expected:
                    self.assertIn(label, self.html)

    def test_split_sources_cannot_supply_one_window(self):
        pt = self.result['marks'].pop('pt')
        with patch.object(adapter.gt_rating_basis, 'saved', return_value=dict(marks=dict(pt=pt))):
            self.missing()
            self.assertIn('同窗', self.html)
            self.assertIn('冲突', self.html)

    def test_invalid_coordinates(self):
        original = deepcopy(self.result)
        for change in (dict(dl=[2, 15]), dict(dl=[True, 15]), dict(pt=[1, 15, 11, 11]),
                       dict(pt=[1, 18, 10, 11]), dict(ty=[12, 15])):
            with self.subTest(change=change):
                self.result = deepcopy(original)
                self.result['marks'].update(change)
                self.missing()
        self.result = original
        del self.result['marks']['dl']
        self.result['criteria']['dl'] = 'K2–K16'
        self.missing()

    def test_ty_binding_and_history(self):
        ty = self.result['ty_observation']
        del self.result['marks']['ty']
        for change in (dict(direction='short'), dict(bar=16), dict(entry_sha=NEW),
                       dict(span=[1, 4]), dict(launch=15)):
            with self.subTest(change=change):
                self.result['ty_observation'] = dict(ty, **change)
                self.missing()
        del self.result['ty_observation']
        self.missing()

    def test_release_input_source_and_duplicate_keys(self):
        self.missing(release=NEW)
        self.missing(encoded='{"record":"secret",' + json.dumps(self.result)[1:])
        self.assertNotIn('secret', self.html)
        for key, bad in (('symbol', 'OTHER'), ('market', 'us'), ('kline_end_time', '2026-06-04')):
            with patch.dict(self.stock, {key: bad}):
                self.missing()
        with patch.dict(self.snapshot, historical_source=dict(original_frozen_sha256=NEW)):
            self.missing()
        for key, bad in (('period', '1d'), ('timezone', 'UTC'),
                         ('bar_time_convention', 'provider_hourly_timestamp')):
            with patch.dict(self.snapshot['dataset'], {key: bad}):
                self.missing()
        self.snapshot['dataset']['bars'][0]['Close'] = 9
        self.missing()

    def test_failure_redacted(self):
        with patch.object(adapter.rating_v2, 'evaluate_structure',
                          side_effect=RuntimeError('private detail')):
            value = self.read()
        self.assertEqual(value['status'], 'failed')
        self.assertNotIn('private detail', json.dumps(value) + self.html)
