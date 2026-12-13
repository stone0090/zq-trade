"""Offline synthetic contracts for the morning brief and architecture checker."""
import hashlib
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_architecture as architecture
import export_gt_doubtful_brief as brief

RELEASE = 'e8376b032a7d0ab0f42b98c2c9938b1eab529abcf2e482d7002196b68d82feab'


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='zq-brief-')
        self.addCleanup(self.temporary.cleanup)
        self.db = Path(self.temporary.name) / 'fixture.db'
        with sqlite3.connect(self.db) as conn:
            conn.executescript('''
                CREATE TABLE stocks(id TEXT PRIMARY KEY, symbol TEXT, symbol_name TEXT, market TEXT,
                    end_date TEXT, status TEXT, created_at TEXT, updated_at TEXT, analyzed_at TEXT,
                    kline_end_time TEXT, is_gt_sample INTEGER, sample_purpose TEXT, score_card_json TEXT);
                CREATE TABLE gt_analysis_inputs(stock_id TEXT, cutoff TEXT, original_sha256 TEXT, evidence_json TEXT);
                CREATE TABLE gt_current_ratings(stock_id TEXT, release TEXT, input_sha TEXT, source_sha TEXT,
                    cutoff TEXT, result_json TEXT, PRIMARY KEY(stock_id,release,input_sha));
                CREATE TABLE gt_annotation_reviews(id INTEGER PRIMARY KEY, stock_id TEXT, status TEXT,
                    human_json TEXT, cutoff TEXT, label_updated_at TEXT, note TEXT, created_at TEXT);
                CREATE VIEW gt_annotation_review_tags AS
                    SELECT r.stock_id,r.status FROM gt_annotation_reviews r
                    JOIN stocks s ON s.id=r.stock_id AND s.is_gt_sample=1
                    WHERE r.id=(SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id=r.stock_id)
                    AND r.status IN ('doubtful','accurate');
            ''')
            fields = ','.join(f'{d}_grade TEXT' for d in brief.DIMS)
            conn.execute(f'CREATE TABLE labels(id TEXT PRIMARY KEY,stock_id TEXT,{fields},verdict TEXT,reason TEXT)')
            fields = ','.join(f"json_extract(r.result_json,'$.grades.{d}_grade') AS {d}_grade" for d in brief.DIMS)
            conn.execute(f'''CREATE VIEW gt_rating_library AS
                SELECT s.id,s.symbol,s.symbol_name,s.market,s.end_date,s.status,s.created_at,s.updated_at,
                    s.analyzed_at,s.kline_end_time,s.is_gt_sample,s.sample_purpose,{fields},
                    json_extract(r.result_json,'$.score_card') AS score_card_json,
                    json_extract(r.result_json,'$.score_card.conclusion_lines[0]') AS conclusion,NULL AS position_size
                FROM stocks s LEFT JOIN gt_analysis_inputs p ON p.stock_id=s.id AND p.cutoff=s.kline_end_time
                    AND p.original_sha256 IS json_extract(s.score_card_json,'$.input_evidence.sha256')
                LEFT JOIN gt_current_ratings r ON r.stock_id=s.id AND r.release='{RELEASE}'
                    AND r.cutoff=s.kline_end_time AND r.source_sha=CASE
                    WHEN json_extract(s.score_card_json,'$.input_evidence.dataset.period')='1h'
                    THEN json_extract(s.score_card_json,'$.input_evidence.sha256')
                    ELSE json_extract(p.evidence_json,'$.sha256') END''')

    def add(self, ident, human, system=None, note='', conclusion='做多', status='doubtful', market='cn'):
        system = system or dict(zip(brief.DIMS, ('S', 'C', 'B', '2nd', 'A', 'S')))
        result = {'grades': {f'{d}_grade': system[d] for d in brief.DIMS},
                  'score_card': {'conclusion_lines': [conclusion]}}
        evidence = json.dumps({'input_evidence': {'sha256': ident, 'dataset': {'period': '1h'}}})
        with sqlite3.connect(self.db) as conn:
            conn.execute('INSERT INTO stocks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (ident, ident, '名称|换\r\n行', market, '2026-12-11', 'done', '', '', '',
                          '2026-12-11 16:00', 1, 'gt', evidence))
            conn.execute('INSERT INTO gt_current_ratings VALUES(?,?,?,?,?,?)',
                         (ident, RELEASE, ident, ident, '2026-12-11 16:00', json.dumps(result)))
            conn.execute('INSERT INTO gt_annotation_reviews(stock_id,status,human_json,cutoff,note,created_at) VALUES(?,?,?,?,?,?)',
                         (ident, status, json.dumps(human) if not isinstance(human, str) else human,
                          'review-cutoff', note, '2026-12-12'))
            conn.execute('INSERT INTO labels VALUES(?,?,?,?,?,?,?,?,?,?)',
                         ('label-' + ident, ident, 'A', 'A', 'C', '1st', 'B', 'C', '参考|结论', '参考\n理由'))

    def test_buckets_and_independent_sources(self):
        self.add('01', {'lk_grade': '不适用'})
        self.add('02', {f'{d}_grade': v for d, v in zip(brief.DIMS, ('S','C','B','2nd','A','S'))})
        self.add('03', {'reason': '文字|说明\r\n续行'}, note='备注\r单行')
        self.add('04', {})
        self.add('05', {'sf_grade': 'B'}, conclusion='做空', market='us')
        self.add('06', {'dl_grade': '待定'}, conclusion='', market='hk')
        self.add('07', {}, note='仅备注')
        self.add('08', {}, status='accurate')
        summary = brief.collect_summary(self.db)
        self.assertEqual(summary['total'], 7)
        rows = {r['stock_id']: r for r in summary['rows']}
        expected = {'01': 'PT=C, LK: sys=B vs human=不适用', '02': 'human_matches_sys_all_filled',
                    '03': 'human_note_only', '04': 'human_empty', '05': 'SF: sys=2nd vs human=B',
                    '06': 'DL: sys=S vs human=待定', '07': 'human_note_only'}
        self.assertEqual({k: v['bucket'] for k,v in rows.items()}, expected)
        self.assertEqual(rows['06']['filled_count'], 1)
        self.assertEqual(rows['05']['direction'], 'short')
        self.assertEqual(rows['06']['direction'], 'unknown')
        self.assertEqual(rows['01']['label_grades']['lk'], 'C')
        self.assertEqual(rows['01']['system_grades']['lk'], 'B')
        self.assertEqual(rows['01']['human_grades']['lk'], '不适用')
        markdown = brief.render_markdown(summary)
        self.assertIn('- / - / 不适用 / - / - / -', markdown)
        self.assertIn('参考\\|结论；参考<br>理由', markdown)
        self.assertIn('文字\\|说明<br>续行<br>备注<br>单行', markdown)
        links = 0
        for line in markdown.splitlines():
            if '[详情]' in line:
                links += 1
                self.assertEqual(len(re.split(r'(?<!\\)\|', line)), 13)
        self.assertEqual(links, 7)

    def test_partial_grades_latest_history_and_sort(self):
        for count in range(1, 6):
            self.add(str(count), {f'{d}_grade': ' S ' if d == 'dl' else 'X' for d in brief.DIMS[:count]})
        with sqlite3.connect(self.db) as conn:
            conn.execute("INSERT INTO gt_annotation_reviews(stock_id,status,human_json,note) VALUES('1','doubtful','{bad','')")
            conn.execute("INSERT INTO labels VALUES('zz','1','C','C','C','3rd','C','C','latest','reason')")
        rows = {r['stock_id']: r for r in brief.collect_summary(self.db)['rows']}
        self.assertEqual(rows['1']['bucket'], 'human_empty')
        self.assertEqual(rows['1']['label_verdict'], 'latest')
        for count in range(2, 6):
            self.assertEqual(rows[str(count)]['filled_count'], count)
            self.assertEqual(rows[str(count)]['diffs'][0], ('pt','C','X'))
        self.add('a', {'sf_grade':'B'}, market='us')
        self.add('b', {'sf_grade':'B'}, market='cn')
        grouped = [r['stock_id'] for r in brief.collect_summary(self.db)['rows'] if r['bucket'] == 'SF: sys=2nd vs human=B']
        self.assertEqual(grouped, ['b', 'a'])
        for value in ('null', '[]', '42'):
            with sqlite3.connect(self.db) as conn:
                conn.execute('UPDATE gt_annotation_reviews SET human_json=? WHERE stock_id=?', (value, '1'))
            self.assertEqual(next(r for r in brief.collect_summary(self.db)['rows'] if r['stock_id']=='1')['bucket'], 'human_empty')

    def test_readonly_and_cli(self):
        self.add('1', {'lk_grade': 'B'})
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        conn = brief.open_readonly(self.db)
        try:
            self.assertEqual(conn.execute('PRAGMA query_only').fetchone()[0], 1)
            conn.execute('PRAGMA query_only = OFF')
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("UPDATE stocks SET symbol='changed'")
        finally:
            conn.close()
        output = Path(self.temporary.name) / 'brief.md'
        command = [sys.executable, '-B', str(ROOT/'scripts/export_gt_doubtful_brief.py'),
                   '--db', str(self.db), '--output', str(output), '--json', '--base-url', 'http://example.test/']
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        summary = json.loads(result.stdout)
        self.assertEqual(summary['total'], 1)
        self.assertEqual(summary['rows'][0]['bucket'], 'human_matches_sys_all_filled')
        self.assertEqual(summary['rows'][0]['filled_count'], 1)
        self.assertIn('[详情](http://example.test/stocks/1)', output.read_text())
        self.assertEqual(before, hashlib.sha256(self.db.read_bytes()).hexdigest())
        for target in (self.db, Path(self.temporary.name) / 'alias.db'):
            if target != self.db:
                target.hardlink_to(self.db)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                brief.main(['--db', str(self.db), '--output', str(target)])
        missing = Path(self.temporary.name) / 'missing.db'
        with self.assertRaises(sqlite3.OperationalError):
            brief.open_readonly(missing)
        self.assertFalse(missing.exists())


class ArchitectureTests(unittest.TestCase):
    def test_repository(self):
        result = architecture.run_checks(ROOT)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['checks']['core_no_web_imports']['allowed_legacy'], [])
        self.assertEqual(result['violations'], [])

    def test_fake_repositories(self):
        with tempfile.TemporaryDirectory(prefix='zq-architecture-') as temporary:
            root = Path(temporary)
            (root/'core/rating_engine').mkdir(parents=True)
            (root/'.gitignore').write_text('\n'.join(architecture.REQUIRED_IGNORE))
            self.assertTrue(architecture.run_checks(root)['ok'])
            bad = root/'core/bad.py'
            for code in ('import web.app', 'from web.services import x', '__import__("web.app")',
                         'import importlib as lib\nlib.import_module("web.app")',
                         'from importlib import import_module as load\nload("web.app")', 'def broken(:'):
                bad.write_text(code)
                self.assertFalse(architecture.run_checks(root)['ok'])
            result = subprocess.run([sys.executable, '-B', str(ROOT/'scripts/check_architecture.py'),
                                     '--root', str(root), '--json'], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(json.loads(result.stdout)['checks']['py_compile_all']['ok'])
            bad.write_text('x = 1')
            (root/'core/data').mkdir()
            fetcher = root/'core/data/fetcher.py'
            fetcher.write_text('import web.app')
            imports = architecture.run_checks(root)['checks']['core_no_web_imports']
            self.assertFalse(imports['ok'])
            self.assertEqual(imports['allowed_legacy'], [])
            self.assertEqual(imports['errors'], ['core/data/fetcher.py:1: web import'])
            fetcher.unlink()
            (root/'core/rating_engine/bad.py').write_text('x = "/Users/foo"')
            self.assertFalse(architecture.run_checks(root)['checks']['no_hardcoded_user_paths']['ok'])
            (root/'core/rating_engine/bad.py').write_text('x = "/Us" "ers/foo"')
            self.assertFalse(architecture.run_checks(root)['checks']['no_hardcoded_user_paths']['ok'])
            (root/'core/rating_engine/bad.py').write_text('x = 1')
            targets = (
                'core/rating_engine/vendor/work/nested.py',
                'core/rating_engine/vendor/work/manifest.json',
                'core/data/nested/clock.py',
                'core/opportunity_horizon.py',
                'scripts/gt_rating_dn.py',
                'web/services/gt_rating_basis_worker.py',
            )
            for relative in targets:
                path = root/relative
                path.parent.mkdir(parents=True, exist_ok=True)
                value = ('/Users/example/Documents/Work' if path.suffix == '.json'
                         else '/Users/example/.local/share/zq-trade/gt173')
                path.write_text(json.dumps(value))
            violations = architecture.run_checks(root)['violations']
            self.assertCountEqual(violations, [f'{path}:1: hardcoded user path' for path in targets])
            for rule in architecture.REQUIRED_IGNORE:
                (root/'.gitignore').write_text('\n'.join(r for r in architecture.REQUIRED_IGNORE if r != rule))
                self.assertFalse(architecture.run_checks(root)['checks']['gitignore_hygiene']['ok'])
            self.assertFalse(list(root.rglob('*.pyc')))


if __name__ == '__main__':
    unittest.main()
