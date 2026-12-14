"""Synthetic, offline GT workbench fixtures."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web.services import gt_rating, gt_workbench as wb
from web.services.gt_rating_display import entry_context, market_digest

FIRST, SECOND = (str(UUID(int=i)) for i in (1, 2))
ACTIVE = gt_rating.RELEASE_SHA
OLD = '0' * 64
NEW = '1' * 64


def seed(conn):
    """Install two synthetic GT samples into an empty isolated database."""
    conn.execute('''CREATE TABLE IF NOT EXISTS stocks (
        id TEXT PRIMARY KEY, symbol TEXT, symbol_name TEXT, market TEXT, end_date TEXT,
        status TEXT, created_at TEXT, updated_at TEXT, analyzed_at TEXT, kline_end_time TEXT,
        is_gt_sample INTEGER, sample_purpose TEXT, score_card_json TEXT)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS gt_analysis_inputs (
        stock_id TEXT PRIMARY KEY, cutoff TEXT, original_sha256 TEXT, evidence_json TEXT)''')
    gt_rating.install(conn)
    for ident, symbol, market, name in ((FIRST, '000001', 'cn', '合成甲'),
                                        (SECOND, 'TEST', 'us', '合成乙')):
        times = ('10:30', '11:30', '14:00', '15:00') if market == 'cn' else (
            '10:30', '11:30', '12:30', '13:30', '14:30', '15:30', '16:00')
        bars = [dict(time=f'2026-06-{day:02d} {hour}:00', Open=10, High=12, Low=9,
                     Close=10 + (day + i) % 3 * .5, Volume=1000 + day)
                for day in (1, 2, 3, 4, 5) for i, hour in enumerate(times)]
        data = dict(symbol=symbol, market=market, period='1h', bars=bars,
                    timezone='Asia/Shanghai' if market == 'cn' else 'America/New_York',
                    bar_time_convention='exchange_local_bar_end', cutoff=bars[-1]['time'])
        sha = market_digest(data)
        evidence = dict(dataset=data, sha256=sha)
        conn.execute('''INSERT INTO stocks
            (id,symbol,symbol_name,market,end_date,status,created_at,kline_end_time,
             is_gt_sample,sample_purpose,score_card_json)
            VALUES (?,?,?,?,?,'completed',?,?,1,'test',?)''',
            (ident, symbol, name, market, data['cutoff'][:10], data['cutoff'], data['cutoff'],
             json.dumps(dict(input_evidence=evidence))))
        grades = dict(pt='B', dl='S', lk='A', sf='1st', ty='B', dn='A')
        pred = dict(bar=len(bars)-1, direction='long', entry_sha=sha, grades=grades, group='合成')
        for release in ([ACTIVE, OLD] if ident == FIRST else [OLD]):
            result = dict(record=sha, release=release, prediction=pred,
                          grades={k+'_grade': v for k, v in grades.items()},
                          score_card=dict(analysis_direction='long'),
                          marks=dict(pt=[1, len(bars)-2, 10, 11]),
                          criteria={k: '合成依据' for k in grades if k != 'pt'})
            conn.execute('INSERT INTO gt_current_ratings VALUES (?,?,?,?,?,?)',
                         (ident, release, sha, sha, data['cutoff'], json.dumps(result)))
    conn.commit()


def receipt(conn, stock, snapshot):
    ds = snapshot['dataset']
    pred = dict(bar=len(ds['bars'])-1, direction='long', entry_sha=snapshot['sha256'])
    return dict(stock_id=stock['id'], input_sha=snapshot['sha256'], source_sha=snapshot['sha256'],
                cutoff=ds['cutoff'], version='V2', release=NEW, entry=entry_context(snapshot, pred),
                grades={'pt': 'B'}, pt_band=[10, 11])


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'mock.sqlite'
        charts = patch.object(wb.config, 'CHARTS_DIR', self.path.parent)
        charts.start()
        self.addCleanup(charts.stop)
        with closing(sqlite3.connect(self.path)) as conn:
            seed(conn)

    def build(self, **kw):
        return wb.build_workbench(self.path, **kw)

    def change(self, sql, *args):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(sql, args)

    def test_read_only_modes(self):
        before = self.path.read_bytes()
        with patch.object(gt_rating, 'evaluate', side_effect=AssertionError), patch.object(
                gt_rating, 'record', side_effect=AssertionError):
            page = self.build()
            self.assertEqual(page['left']['status'], 'ok')
            self.assertEqual(page['right']['status'], 'uncomputed')
            self.assertEqual(page['comparison'], 'missing')
            self.assertEqual(page['releases'], [ACTIVE, OLD])
            with patch.object(wb, 'read_v2') as adapter:
                check = self.build(mode='self')
                adapter.assert_not_called()
                self.assertEqual(check['left'], check['right'])
                self.assertEqual(check['right']['version'], 'V1')
                self.assertEqual(check['comparison'], 'same')
            with patch.object(wb, '_saved') as saved, patch(
                    'web.services.gt_structure_preview.preview') as diagnostic:
                preview = self.build(mode='v2', release=OLD)
                diagnostic.assert_called_once()
                self.assertEqual(diagnostic.call_args.args[1:],
                                 (preview['selected'], preview['snapshot'], OLD))
                self.assertIs(preview['structure_preview'], diagnostic.return_value)
                self.assertEqual(preview['right']['version'], 'V2')
                saved.assert_not_called()
                self.assertIsNone(preview['left'])
                self.assertEqual(preview['right']['grades'], {})
        self.assertEqual(before, self.path.read_bytes())

    def test_selection(self):
        self.assertEqual(self.build(q='甲')['sample'], FIRST)
        self.assertEqual(self.build(market='us', q='test')['left']['status'], 'uncomputed')
        self.assertEqual(self.build(sample=SECOND, release=OLD)['left']['status'], 'ok')
        self.assertEqual(self.build(release=NEW)['left']['status'], 'missing')
        self.change('UPDATE stocks SET is_gt_sample=0 WHERE id=?', FIRST)
        self.assertIsNone(self.build(sample=FIRST)['selected'])
        self.assertEqual(self.build()['sample'], SECOND)

    def test_bad_bindings(self):
        for expr in ("source_sha='bad'", "cutoff='bad'", "result_json='{'",
                     "result_json=json_set(result_json,'$.release','bad')",
                     "result_json=json_set(result_json,'$.prediction.entry_sha','bad')",
                     "result_json=json_set(result_json,'$.grades.pt_grade','S')"):
            with self.subTest(expr=expr):
                with closing(sqlite3.connect(self.path)) as conn:
                    original = conn.execute('SELECT * FROM gt_current_ratings WHERE release=?',
                                            (ACTIVE,)).fetchone()
                self.change('UPDATE gt_current_ratings SET '+expr+' WHERE release=?', ACTIVE)
                self.assertEqual(self.build()['left']['status'], 'missing')
                self.change('INSERT OR REPLACE INTO gt_current_ratings VALUES (?,?,?,?,?,?)', *original)

    def test_invalid_input(self):
        ds = self.build()['snapshot']['dataset']
        for changes in (dict(period='1d'), dict(symbol='OTHER'), dict(cutoff=None), {}):
            data = dict(ds, **changes)
            evidence = dict(dataset=data, sha256=market_digest(data) if changes else 'bad')
            self.change('UPDATE stocks SET score_card_json=? WHERE id=?',
                        json.dumps(dict(input_evidence=evidence)), FIRST)
            page = self.build(mode='self')
            self.assertEqual(page['status'], 'missing')
            self.assertEqual(page['comparison'], 'missing')

    def test_differences(self):
        snap = self.build()['snapshot']
        raw = receipt(None, dict(id=FIRST), snap)
        with patch.object(wb, 'read_v2', return_value=raw):
            self.assertEqual(self.build()['comparison'], 'missing')
            raw['pt_band'] = [10, 12]
            self.assertEqual(self.build()['first_diff']['field'], 'pt_band')
            raw.update(pt_band=[10, 11], grades={'pt': 'C', 'lk': 'C', 'dl': 'C'})
            self.assertEqual([d['dim'] for d in self.build()['differences']], ['pt', 'dl', 'lk'])
            self.assertEqual(self.build()['first_diff']['field'], 'grade')
            raw['entry']['direction'] = 'short'
            self.assertEqual(self.build()['first_diff']['dim'], 'entry')
            raw['entry']['time'] = 'bad'
            self.assertIsNone(self.build()['first_diff'])

    def test_adapter_isolation(self):
        base = receipt(None, dict(id=FIRST), self.build()['snapshot'])
        for key, value in [('stock_id', SECOND), ('input_sha', NEW), ('source_sha', NEW),
                           ('release', ACTIVE), ('release', OLD), ('version', 'V1'),
                           ('entry_sha', NEW), ('direction', 'other'), ('time', 'other')]:
            raw = deepcopy(base)
            (raw if key in raw else raw['entry'])[key] = value
            with self.subTest(key=key), patch.object(wb, 'read_v2', return_value=raw):
                self.assertEqual(self.build()['right']['status'], 'missing')
        with patch.object(wb, 'read_v2', side_effect=RuntimeError):
            self.assertEqual(self.build()['right']['status'], 'failed')

    def test_derived_source(self):
        original = self.build()['snapshot']
        old_sha = original['sha256']
        ds = original['dataset']
        ds['bar_time_convention'] = 'provider_hourly_timestamp'
        original.update(sha256=market_digest(ds), historical_source={'kind': 'legacy_local_hourly_cache'})
        self.change('UPDATE stocks SET score_card_json=? WHERE id=?',
                    json.dumps(dict(input_evidence=original)), FIRST)
        derived = wb.gt_rule_versions.derived_bar_ends(original, 'synthetic')
        self.assertEqual(derived['sha256'], old_sha)
        with patch.object(wb.gt_rule_versions, 'verified_cn_bar_ends', return_value=derived):
            self.assertEqual(self.build()['left']['status'], 'missing')
            self.change('UPDATE gt_current_ratings SET source_sha=? WHERE stock_id=?',
                        original['sha256'], FIRST)
            self.assertEqual(self.build()['left']['status'], 'ok')
            self.change("UPDATE stocks SET score_card_json='{}' WHERE id=?", FIRST)
            self.change('INSERT INTO gt_analysis_inputs VALUES (?,?,NULL,?)',
                        FIRST, ds['cutoff'], json.dumps(original))
            self.assertEqual(self.build()['left']['status'], 'ok')
            derived['historical_source']['original_frozen_sha256'] = NEW
            self.assertEqual(self.build()['status'], 'missing')


    def test_native_grades(self):
        for grade in ('待定', '未形成', '证据不足'):
            self.change("UPDATE gt_current_ratings SET result_json=json_set(result_json,"
                        "'$.prediction.grades.ty',?,'$.grades.ty_grade',?) WHERE release=?",
                        grade, grade, ACTIVE)
            page = self.build(mode='self')
            self.assertEqual(page['left']['grades']['ty'], grade)
            self.assertEqual(page['comparison'], 'missing' if grade == '证据不足' else 'same')
        raw = receipt(None, dict(id=FIRST), page['snapshot'])
        raw['grades']['ty'] = 'A'
        with patch.object(wb, 'read_v2', return_value=raw):
            self.assertIsNone(self.build()['first_diff'])
        self.change("UPDATE gt_current_ratings SET result_json=json_remove(result_json,"
                    "'$.prediction.grades.ty','$.grades.ty_grade') WHERE release=?", ACTIVE)
        self.assertEqual(self.build()['left']['status'], 'missing')

    def test_formal_coordinates_read_only(self):
        coords = wb.chart_coordinates
        root = self.path.parent
        snap = self.build()['snapshot']
        self.change("UPDATE gt_current_ratings SET result_json=json_remove(result_json,"
                    "'$.marks') WHERE release=?", ACTIVE)
        with closing(sqlite3.connect(self.path)) as conn:
            result = json.loads(conn.execute('SELECT result_json FROM gt_current_ratings '
                                             'WHERE release=?', (ACTIVE,)).fetchone()[0])
        pred = result['prediction']
        path = coords.path_for(root, snap, pred, ACTIVE, gt=True)
        path.parent.mkdir(parents=True)
        marks = dict(pt=[1, 10, 10, 11])
        prepare = self.enterContext(patch.object(coords, 'prepare_gt'))
        replay = self.enterContext(patch.object(wb.gt_rating_basis, 'replay'))
        write = self.enterContext(patch.object(coords, '_atomic'))
        for payload in (None, '{', json.dumps(marks),
                        json.dumps(coords._bound(snap, pred, OLD, marks)),
                        json.dumps(coords._bound(snap, pred, ACTIVE, dict(pt_candidate=marks['pt'])))):
            if payload is not None:
                path.write_text(payload)
            panel = self.build()['left']
            self.assertEqual(panel['grades'], pred['grades'])
            self.assertIsNone(panel['pt_band'])
            self.assertEqual(panel['message'], '缺少正式 PT 价带证据')
            self.assertEqual(path.read_text() if path.exists() else None, payload)

        valid = json.dumps(coords._bound(snap, pred, ACTIVE, marks))
        path.write_text(valid)
        self.assertEqual(self.build()['left']['pt_band'], [10, 11])
        basis = wb.gt_rating_basis._path(root, snap, result)
        basis.parent.mkdir(exist_ok=True)
        basis.write_text(json.dumps(dict(marks=dict(pt=[2, 10, 10, 11]))))
        panel = self.build()['left']
        self.assertIsNone(panel['pt_band'])
        self.assertIn('证据冲突', panel['message'])
        basis.write_text(json.dumps(dict(marks=marks)))
        self.assertEqual(self.build()['left']['pt_band'], [10, 11])
        self.change("UPDATE gt_current_ratings SET result_json=json_set(result_json,"
                    "'$.marks',json(?)) WHERE release=?", json.dumps(dict(pt=[1, 10, 10, 12])), ACTIVE)
        panel = self.build()['left']
        self.assertEqual(panel['grades'], pred['grades'])
        self.assertIsNone(panel['pt_band'])
        self.assertIn('证据冲突', panel['message'])
        self.assertEqual(path.read_text(), valid)
        prepare.assert_not_called()
        replay.assert_not_called()
        write.assert_not_called()

    def test_saved_basis_only(self):
        snap = self.build()['snapshot']
        self.change("UPDATE gt_current_ratings SET result_json=json_remove(result_json,"
                    "'$.marks','$.criteria') WHERE release=?", ACTIVE)
        with closing(sqlite3.connect(self.path)) as conn:
            result = json.loads(conn.execute('SELECT result_json FROM gt_current_ratings '
                                             'WHERE release=?', (ACTIVE,)).fetchone()[0])
        path = wb.gt_rating_basis._path(self.path.parent, snap, result)
        raw = receipt(None, dict(id=FIRST), snap)
        raw['criteria'] = {'pt': '不同讲解', 'dl': '其他'}
        with patch.object(wb.gt_rating_basis, 'replay') as replay, patch.object(
                wb, 'read_v2', return_value=raw):
            left = self.build()['left']
            self.assertEqual(left['status'], 'ok')
            self.assertIsNone(left['pt_band'])
            self.assertFalse(path.exists())
            path.parent.mkdir()
            for invalid in ('{', '{"marks":{"pt":[0,2,-1,3]},"lines":1}'):
                path.write_text(invalid)
                panel = self.build()['left']
                self.assertEqual(panel['grades'], left['grades'])
                self.assertIsNone(panel['pt_band'])
                self.assertEqual(path.read_text(), invalid)
            basis = dict(marks=dict(pt=[1, 10, 10, 11]),
                         lines=dict(pt='说明', dl='整理', lk=' ', sf=3, other='忽略'))
            path.write_text(json.dumps(basis))
            page = self.build()
            self.assertEqual(page['left']['criteria'], {'pt': '说明', 'dl': '整理'})
            self.assertEqual(page['left']['pt_band'], [10, 11])
            self.assertIsNone(page['first_diff'])
            raw['pt_band'] = [10, 12]
            self.assertEqual(self.build()['first_diff']['field'], 'pt_band')
            replay.assert_not_called()


if __name__ == '__main__':
    unittest.main()
