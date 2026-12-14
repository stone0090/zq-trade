"""Synthetic offline V1 evidence. No application initialization or rating worker."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from scripts import v1_recovery as v1
from web.services import gt_holdout


def evidence(symbol, *, sqlite=False):
    stamp = '2026-12-10 10:30:00'
    bar = dict(time=stamp, Open=1, High=2, Low=1, Close=2, Volume=10)
    ds = dict(symbol=symbol, market='cn', cutoff=stamp, bars=[bar], period='1h')
    sha = v1.market_digest(ds)
    grades = {dim: 'C' if dim == 'dl' else '不适用' for dim in v1.DIMS}
    pred = dict(bar=0, direction='long', entry_sha=sha, grades=grades, group='test')
    if sqlite:
        card = {dim + '_result': {'score': grade} for dim, grade in grades.items()}
        card.update(analysis_direction='long', conclusion_lines=[f'K1 · {stamp} · 多 · test'])
        return dict(dataset=ds, sha256=sha), dict(
            record=sha, release=v1.RELEASE_SHA, prediction=pred, score_card=card,
            grades={dim + '_grade': grade for dim, grade in grades.items()},
            sf_observation=None, ty_observation=None, ty_reason=None, dn_reason=None)
    return dict(dataset=ds, sha256=sha), dict(release=v1.RELEASE_SHA, input_sha=sha, prediction=pred)


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source, self.target = self.root / 'source', self.root / 'target'
        self.out = self.source / 'backups' / 'snapshot'
        self.out.parent.mkdir(parents=True)
        provenance = patch.object(v1, 'provenance', return_value={'tag': v1.TAG})
        provenance.start()
        self.addCleanup(provenance.stop)
        self.db = self.source / v1.DB
        counts = dict.fromkeys(v1.BATCH_COUNTS, 1)
        sizes = patch.object(v1, 'BATCH_COUNTS', counts)
        sizes.start()
        self.addCleanup(sizes.stop)
        snap, result = evidence('000001', sqlite=True)
        self.original = result
        self.ident = str(uuid4())
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE stocks(id PRIMARY KEY, symbol, market, kline_end_time, is_gt_sample,
                    score_card_json, symbol_name, end_date, analyzed_at, dl_grade, pt_grade, lk_grade,
                    sf_grade, ty_grade, dn_grade, conclusion, position_size);
                CREATE TABLE labels(id, stock_id, dl_grade, dl_note, pt_grade, pt_note, lk_grade,
                    lk_note, sf_grade, sf_note, ty_grade, ty_note, dn_grade, dn_note, verdict, reason);
                CREATE TABLE stock_tags(stock_id, tag_id);
                CREATE TABLE tags(id, name);
            """)
            for table in v1.TABLES[1:]:
                db.execute(f'CREATE TABLE {table}(note)')
                db.execute(f'INSERT INTO {table} VALUES ("history")')
            db.execute('INSERT INTO stocks(id,symbol,market,kline_end_time,is_gt_sample,score_card_json)'
                       ' VALUES (?,?,"cn",?,1,?)', (self.ident, '000001', snap['dataset']['cutoff'],
                                                  json.dumps(dict(input_evidence=snap))))
            db.execute('INSERT INTO labels(id,stock_id) VALUES (1,?)', (self.ident,))
            v1.gt_rating.install(db)
            sha = snap['sha256']
            db.execute('INSERT INTO gt_current_ratings VALUES (?,?,?,?,?,?)',
                       (self.ident, v1.RELEASE_SHA, sha, sha, snap['dataset']['cutoff'], json.dumps(result)))
            db.commit()
        self.results = self.source / v1.RESULTS
        (self.results / 'presentation-inputs').mkdir(parents=True)
        for batch in counts:
            if batch != 'sqlite':
                self.publish(batch)

    def publish(self, batch, ident=None):
        ident = ident or str(uuid4())
        snap, result = evidence(batch)
        doc = dict(batch_id=batch, sample_usage='test')
        card = dict(id=ident, symbol=batch, market='cn', cutoff=snap['dataset']['cutoff'],
                    opportunity_group='test', grades={'dl': 'C'}, notes={}, chart='chart.png')
        (self.root / 'chart.png').write_bytes(b'\x89PNG\r\n\x1a\n')
        (self.root / 'catalog.json').write_text(json.dumps(dict(doc, cases=[card])))
        member = dict(id=ident, market_sha=snap['sha256'])
        (self.root / 'exclusion.json').write_text(json.dumps(dict(doc, cases=[member])))
        with patch.object(gt_holdout.config, 'DATA_DIR', self.source):
            gt_holdout.publish(self.root)
        (self.results / (batch + '.json')).write_text(json.dumps({ident: result}))
        (self.results / 'presentation-inputs' / (batch + '.json')).write_text(json.dumps({ident: snap}))

    def test_round_trip(self):
        (self.source / v1.CSV).write_text('stale')
        (self.source / 'charts').mkdir()
        before = v1.digest(self.db)
        sha = v1.create(self.source, self.out)
        self.assertEqual(v1.digest(self.db), before)
        self.assertEqual(v1.restore(self.out, self.target, sha), sha)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o700)
        self.assertFalse((self.target / 'charts').exists())
        self.assertIn('000001', (self.target / v1.CSV).read_text())
        manifest = v1.verify_backup(self.target)
        self.assertEqual(manifest['charts_scope'], 'holdout_only')
        self.assertTrue(manifest['created_at'].endswith('+00:00'))
        business = manifest['business']
        main = business['sqlite']['samples'][0]
        self.assertEqual(main['source_sha'], self.original['record'])
        self.assertEqual(main['result_sha256'], v1.market_digest(self.original))
        self.assertEqual(business['holdout']['count'], 4)
        self.assertEqual(business['sqlite']['samples'][0]['id'], self.ident)
        self.assertEqual(set(business['tables']), set(v1.TABLES))

    def test_manifest_and_summary(self):
        sha = v1.create(self.source, self.out)
        path = self.out / v1.MANIFEST
        doc = json.loads(path.read_bytes())
        doc['business']['tables']['labels']['count'] = 2
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'Manifest SHA'):
            v1.restore(self.out, self.target, sha)
        with self.assertRaisesRegex(ValueError, 'Business'):
            v1.restore(self.out, self.target, v1.digest(path))
        doc['files']['../escape'] = '0' * 64
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'Snapshot'):
            v1.restore(self.out, self.target, v1.digest(path))
        self.assertFalse(self.target.exists())

    def test_paths(self):
        sha = v1.create(self.source, self.out)
        with self.assertRaises(ValueError):
            v1.restore(self.out, self.out / 'nested', sha)
        with self.assertRaises(FileExistsError):
            v1.create(self.source, self.out)
        for path in (self.root / 'outside', self.out / 'deep'):
            with self.assertRaises(ValueError):
                v1.create(self.source, path)
        self.target.mkdir()
        with self.assertRaises(FileExistsError):
            v1.restore(self.out, self.target, sha)
        with self.assertRaises(ValueError):
            v1.create(self.source, self.source / 'nested')
        link = self.root / 'alias'
        link.symlink_to(self.out)
        with self.assertRaises(ValueError):
            v1.restore(link, self.root / 'new', sha)
        csv = self.out / v1.CSV
        csv.rename(self.root / 'external')
        csv.symlink_to(self.root / 'external')
        with self.assertRaises(ValueError):
            v1.restore(self.out, self.root / 'new', sha)

    def test_inventory(self):
        folder = self.source / 'gt-holdout'
        (folder / '.publish.lock').touch()
        self.assertNotIn('gt-holdout/.publish.lock', v1.inventory(self.source))
        (folder / 'new-batch').mkdir()
        with self.assertRaisesRegex(ValueError, 'Unexpected holdout batches'):
            v1.create(self.source, self.out)

    def test_missing_dimension(self):
        for batch in v1.BATCH_COUNTS:
            snap, result = evidence('000001', sqlite=batch == 'sqlite')
            del result['prediction']['grades']['dn']
            with self.subTest(batch=batch), self.assertRaisesRegex(ValueError, 'Invalid frozen'):
                v1.sample(self.ident, batch, snap, result)

    def test_projection_mismatch(self):
        for key, field in [('grades', 'dl_grade'), ('score_card', 'dl_result')]:
            snap, result = evidence('000001', sqlite=True)
            result[key][field] = 'S' if key == 'grades' else {'score': 'S'}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'Grade projection'):
                v1.sample(self.ident, 'sqlite', snap, result)

    def test_bad_entry(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("""UPDATE gt_current_ratings SET result_json =
                          json_set(result_json,'$.record','wrong')""")
            db.commit()
        with self.assertRaisesRegex(ValueError, 'Entry record'):
            v1.create(self.source, self.out)

    def test_bad_seal_and_missing_input(self):
        png = next((self.source / 'gt-holdout').glob('*/*.png'))
        original = png.read_bytes()
        png.write_bytes(original + b'x')
        with self.assertRaisesRegex(ValueError, 'seal'):
            v1.create(self.source, self.out)
        png.write_bytes(original)
        next((self.results / 'presentation-inputs').glob('*.json')).unlink()
        with self.assertRaises(FileNotFoundError):
            v1.create(self.source, self.out)


    def test_duplicate_across_batches(self):
        first = next((self.source / 'gt-holdout').glob('*/catalog.json'))
        ident = json.loads(first.read_bytes())['cases'][0]['id']
        with patch.dict(v1.BATCH_COUNTS, {'duplicate': 1}), patch.object(gt_holdout, 'membership', return_value=[]):
            self.publish('duplicate', ident)
            with self.assertRaisesRegex(ValueError, 'membership'):
                v1.create(self.source, self.out)

    def test_stale_view_and_duplicate_labels(self):
        with closing(sqlite3.connect(self.db)) as db:
            v1.gt_rating.switch_view(db, '0' * 64)
            db.commit()
            with self.assertRaisesRegex(ValueError, 'View release'):
                v1.create(self.source, self.out)
            v1.gt_rating.switch_view(db, v1.RELEASE_SHA)
            db.execute('INSERT INTO labels SELECT * FROM labels')
            db.commit()
            with self.assertRaisesRegex(ValueError, 'GT membership'):
                v1.create(self.source, self.out)

    def test_reject_changes_during_copy(self):
        copy = v1.copy_files

        def mutate(source, target, files):
            copy(source, target, files)
            next(self.results.glob('*.json')).write_text('{}')

        with patch.object(v1, 'copy_files', mutate), self.assertRaisesRegex(ValueError, 'Source changed'):
            v1.create(self.source, self.out)
        self.assertFalse(self.out.exists())

    def test_daily_input_and_wrong_release(self):
        snap, result = evidence('000002', sqlite=True)
        for field, bad in [('period', '1d'), ('release', '0' * 64)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                if field == 'period':
                    snap['dataset']['period'] = bad
                    sha = v1.market_digest(snap['dataset'])
                    snap['sha256'] = result['record'] = result['prediction']['entry_sha'] = sha
                else:
                    snap, result = evidence('000002', sqlite=True)
                    result[field] = bad
                v1.sample(self.ident, 'sqlite', snap, result)


if __name__ == '__main__':
    unittest.main()
