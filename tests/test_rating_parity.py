"""Golden comparison tests: offline SQLite fixtures and mock worker only."""
import copy
import json
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from verify_rating_parity import RELEASE, compare, load_rows, verify


class ParityTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE gt_current_ratings(stock_id,release,input_sha,result_json)')
        self.golden = {'prediction': {'bar': 101, 'direction': 'long', 'entry_sha': 'abc',
                       'group': '近一周有机会', 'grades': {'dl': 'S', 'pt': 'A', 'lk': 'A', 'sf': '1st', 'ty': 'A', 'dn': 'A'}},
                       'sf_observation': {'sf': '1st'}, 'ty_observation': {'ty': 'A', 'span': [90, 101]},
                       'ty_reason': 'tail', 'dn_reason': 'momentum'}
        self.save(self.golden)
        self.addCleanup(self.db.close)

    def save(self, value):
        self.db.execute('DELETE FROM gt_current_ratings')
        self.db.execute('INSERT INTO gt_current_ratings VALUES(?,?,?,?)',
                        ('sample', RELEASE, 'input', json.dumps(value)))
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')

    def check_output(self, output):
        return verify(load_rows(self.db, RELEASE), lambda row: {'dataset': 'fixture'}, lambda value: output)

    def test_equal(self):
        summary, code = self.check_output(copy.deepcopy(self.golden))
        self.assertEqual(code, 0)
        self.assertEqual(summary['equal'], 1)

    def test_each_core_difference(self):
        paths = [('prediction', 'bar'), ('prediction', 'direction'), ('prediction', 'entry_sha'),
                 ('prediction', 'group'), ('prediction', 'grades', 'dl'), ('sf_observation', 'sf'),
                 ('ty_observation', 'ty'), ('ty_reason',), ('dn_reason',)]
        for path in paths:
            with self.subTest(path=path):
                output = copy.deepcopy(self.golden)
                parent = output
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = 'different'
                summary, code = self.check_output(output)
                self.assertEqual(code, 1)
                self.assertEqual(summary['results'][0]['differences'][0]['field'], '.'.join(path))

    def test_missing_core_field(self):
        output = copy.deepcopy(self.golden)
        del output['prediction']['grades']['dl']
        self.assertEqual(self.check_output(output)[1], 1)

    def test_adjudication_is_distinguished(self):
        self.db.execute('PRAGMA query_only=OFF')
        historical = copy.deepcopy(self.golden)
        historical['adjudication'] = {'reason': 'human override', 'span': [20, 99]}
        historical['prediction']['grades']['dl'] = 'C'
        self.save(historical)
        summary, code = self.check_output(self.golden)
        self.assertEqual(code, 0)
        self.assertEqual(summary['adjudicated'], 1)
        self.assertTrue(summary['results'][0]['differences'])
        self.assertEqual(summary['adjudication_count'], 1)

    def test_adjudication_does_not_hide_identity_drift(self):
        historical = copy.deepcopy(self.golden)
        historical['adjudication'] = {'reason': 'human override'}
        output = copy.deepcopy(self.golden)
        output['prediction']['entry_sha'] = 'wrong-input'
        self.assertEqual(compare(historical, output)['status'], 'different')

    def test_missing_nullable_field(self):
        historical = copy.deepcopy(self.golden)
        historical['dn_reason'] = None
        output = copy.deepcopy(historical)
        del output['dn_reason']
        self.assertEqual(compare(historical, output)['status'], 'different')

    def test_special_fields_when_emitted(self):
        output = copy.deepcopy(self.golden)
        output['joint_platform'] = {'span': [1, 50]}
        self.assertEqual(self.check_output(output)[1], 1)

    def test_selection_and_query_only(self):
        self.assertEqual(len(load_rows(self.db, RELEASE, ['sample'], 1)), 1)
        with self.assertRaises(ValueError):
            load_rows(self.db, RELEASE, ['missing'])
        with self.assertRaises(sqlite3.OperationalError):
            self.db.execute('DELETE FROM gt_current_ratings')


if __name__ == '__main__':
    unittest.main()
