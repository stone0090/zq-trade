"""Offline checks for the frozen PT replay."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import replay_pt_acceptance as replay


class ReplayTests(unittest.TestCase):
    def test_keep_native_and_validate_projection(self):
        from scripts import verify_rating_parity as parity

        evidence = dict(input_sha='frozen', span=[164, 233])
        row = dict(id='reviewed', symbol='example', adjudication=evidence)
        native = dict(bar=236, direction='short', grades={'dl': 'S'}, group=replay.NO)
        receipt = dict(prediction=native)
        projected = dict(prediction=dict(native, grades={'dl': 'C'}), adjudication=evidence)
        with (patch.object(parity, 'read_json', return_value=([{'id': row['id']}], None)),
              patch.object(parity, 'approved_reply', return_value=projected) as verify):
            replay.record_candidate(row, {}, receipt)
            self.assertIs(verify.call_args.args[1], receipt)
            self.assertEqual(row['native_candidate']['grades']['dl'], 'S')
            self.assertEqual(row['candidate']['grades']['dl'], 'C')
            projected['adjudication'] = dict(evidence, span=[165, 233])
            with self.assertRaisesRegex(ValueError, 'Adjudication differs'):
                replay.record_candidate(row, {}, receipt)

    def test_select(self):
        rows = [dict(symbol=s, id=str(i)) for i, s in enumerate(['ABC', 'XYZ', 'ABC', 'DEF'])]
        self.assertEqual(replay.select(rows, 'abc, 1,2'), rows[:3])
        with self.assertRaises(ValueError):
            replay.select(rows, 'ABC,missing')

    def test_batches(self):
        self.assertEqual(replay.SUITES['fixed33'], ('blind-dl-entry-v1', 'blind-sf-stages-v1',
                                                    'sf-ready-20261128'))
        self.assertEqual(replay.SUITES['independent60'], ('hourly-review-20261209',))
        for suite, count in zip(('fixed33', 'independent60', 'regression276'), (33, 60, 276)):
            self.assertEqual(sum(replay.BATCH_COUNTS[b] for b in replay.SUITES[suite]), count)

    def test_scores(self):
        good = dict(grades=dict(dl='S', pt='A', lk='不适用'), group='近1周有机会')
        bad = dict(grades=dict(dl='S', pt='B', lk='C'), group='近2周有机会')
        rows = [dict(reference=good, baseline=a, candidate=b)
                for a, b in [(bad, good), (good, bad), (good, good)]]
        result = replay.summarize(rows)
        self.assertEqual((result['improved'], result['regressed'], result['diff']), (1, 1, 2))
        scores = result['vs_reference']
        self.assertEqual(scores['flat'], dict(matched=5, total=6, percent=83.33))
        self.assertEqual(scores['whole'], dict(matched=2, total=3, percent=66.67))
        self.assertEqual(scores['group'], scores['whole'])
        self.assertEqual(scores['opportunity']['matched'], 3)
        self.assertEqual(scores['exact_opportunity']['matched'], 2)
        self.assertEqual(result['vs_baseline']['whole']['matched'], 1)
        self.assertEqual(replay.score(good, dict(grades={}, group='机会待复核'))['group'], (0, 0))
        self.assertEqual(replay.score(dict(bad, group=replay.NO), good)['opportunity'], (0, 1))

    def test_reason_only_change(self):
        pred = dict(bar=3, direction='long', grades={'pt': 'A'}, group=replay.NO)
        base = replay.prediction(dict(prediction=pred, dn_reason='first'))
        candidate = replay.prediction(dict(prediction=pred, dn_reason='second'))
        row = dict(reference=pred, baseline=base, candidate=candidate)
        self.assertEqual(replay.summarize([row])['diff'], 1)
        self.assertEqual(row['diff'], ['reason'])
        self.assertEqual(row['change'], 'neutral')

    def test_readonly(self):
        with TemporaryDirectory() as tmp:
            data = Path(tmp)/'data'
            data.mkdir()
            path = data/'zqtrade.db'
            writer = sqlite3.connect(path)
            self.addCleanup(writer.close)
            writer.execute('pragma journal_mode=wal')
            writer.execute('create table sample (id integer)')
            writer.execute('insert into sample values (42)')
            writer.commit()
            pred = dict(grades={'dl': 'S'}, group=replay.NO)

            def fixture(db, root, batches, release, ids):
                self.assertEqual(root, data.resolve())
                self.assertEqual(db.execute('select id from sample').fetchone()[0], 42)
                db.execute('pragma query_only=off')
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute('delete from sample')
                return [dict(reference=pred, baseline=pred, market={})]

            args = ['--data-dir', tmp+'/data', '--ids', '42', '--json']
            with patch.object(replay, 'inventory', fixture), patch.object(replay, 'ProcessPoolExecutor') as pool:
                pool.return_value.__enter__.return_value.map.return_value = [pred]
                with redirect_stdout(StringIO()) as out:
                    replay.main(args)
                self.assertEqual(json.loads(out.getvalue())['diff'], 0)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    replay.main(args + ['--output', str(path)])
            self.assertEqual(writer.execute('select id from sample').fetchone(), (42,))
            writer.close()


if __name__ == '__main__':
    unittest.main()
