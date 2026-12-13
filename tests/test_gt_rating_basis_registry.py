"""Offline contracts for special GT basis selection and persisted JSON."""
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web.services import gt_rating, gt_rating_basis, gt_rating_display


# Independent contract: do not derive expectations from the production registry.
SPECIALS = (
    ('adjudication', 'approved_dl_basis'),
    ('dl_boundary', 'dl_release_basis'),
    ('joint_platform', 'joint_platform_basis'),
    ('reentered_parent', 'reentered_parent_basis'),
    ('reselected_platform', 'reselected_platform_basis'),
    ('platform_recovery', 'platform_recovery_basis'),
    ('platform_prelaunch', 'platform_prelaunch_basis'),
    ('platform_short_window', 'platform_short_window_basis'),
    ('sf_prelaunch_rebounds', 'sf_prelaunch_rebounds_basis'),
)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.execute('CREATE TABLE stocks (id TEXT PRIMARY KEY)')
        self.conn.execute("INSERT INTO stocks VALUES ('sample')")
        gt_rating.install(self.conn)
        ds = dict(period='1h', cutoff='2026-12-11 15:00:00',
                  bars=[{'time': '2026-12-11 15:00:00', 'Close': 10}])
        digest = sha256(json.dumps(ds, ensure_ascii=False, sort_keys=True,
                                   separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        self.snapshot = dict(sha256='frozen-sha', dataset=ds)
        self.pred = dict(bar=0, direction='long', entry_sha=digest, group='test',
                         grades={dim: 'A' for dim in gt_rating.DIMS})
        self.observation = dict(direction='long', sf='1st')
        self.reply = dict(release=gt_rating.RELEASE_SHA, input_sha='frozen-sha',
                          prediction=self.pred, sf_observation=self.observation,
                          ty_observation=dict(direction='long'))
        self.stack.enter_context(patch.object(gt_rating_display, 'entry'))
        self.stack.enter_context(patch.object(gt_rating_display, 'ty_tail'))
        self.calls = Mock()
        self.validators = {}
        for key, name in SPECIALS:
            mock = self.stack.enter_context(patch.object(gt_rating_display, name,
                                                        return_value={'basis': key}))
            self.validators[key] = mock
            self.calls.attach_mock(mock, key)
        self.values = {key: {'special': key} for key, _ in SPECIALS}
        self.values['dl_boundary']['previous_balance'] = {'span': [0, 1]}
        self.values['sf_prelaunch_rebounds']['prelaunch_range_rebounds'] = [1, 2]

    def arguments(self, key, value):
        source = self.snapshot if key == 'adjudication' else self.snapshot['dataset']
        extras = (self.observation,) if key == 'sf_prelaunch_rebounds' else ()
        return (source, self.pred, *extras, value)

    def record(self, fields):
        reply = {**self.reply, **fields}
        before = deepcopy((self.snapshot, reply))
        result = gt_rating.record(None, 'sample', self.snapshot, reply, connection=self.conn)
        self.assertEqual((self.snapshot, reply), before)
        row = self.conn.execute('SELECT * FROM gt_current_ratings').fetchone()
        self.assertEqual(row[:5], ('sample', gt_rating.RELEASE_SHA, 'frozen-sha',
                                  'frozen-sha', self.snapshot['dataset']['cutoff']))
        self.assertEqual(json.loads(row[5]), result)
        return result

    def assert_specials(self, result, expected):
        self.assertEqual({key: result[key] for key, _ in SPECIALS if key in result}, expected)
        expected_calls = [getattr(call, key)(*self.arguments(key, expected[key]))
                          for key, _ in SPECIALS if key in expected]
        self.assertEqual(self.calls.mock_calls, expected_calls)

    def test_saved_all_nine_in_priority_order_and_exact_arguments(self):
        for index, (key, _) in enumerate(SPECIALS):
            with self.subTest(key=key):
                self.calls.reset_mock()
                # Include every later candidate to prove the earlier one wins.
                fields = {later: self.values[later] for later, _ in SPECIALS[index:]}
                result = gt_rating_basis.saved(self.temp, self.snapshot, {**self.reply, **fields})
                self.assertEqual(result, {'basis': key})
                self.assertEqual(self.calls.mock_calls,
                                 [getattr(call, key)(*self.arguments(key, self.values[key]))])
                self.assertIs(self.validators[key].call_args.args[0],
                              self.snapshot if key == 'adjudication' else self.snapshot['dataset'])

    def test_saved_falsey_specials_fall_back_to_json_or_none(self):
        for empty in (None, {}, False, [], '', 0):
            with self.subTest(empty=empty):
                rating = {**self.reply, **{key: empty for key, _ in SPECIALS}}
                path = gt_rating_basis._path(self.temp, self.snapshot, rating)
                path.unlink(missing_ok=True)
                self.assertIsNone(gt_rating_basis.saved(self.temp, self.snapshot, rating))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({'lines': ['冻结'], 'marks': {}}))
                self.assertEqual(gt_rating_basis.saved(self.temp, self.snapshot, rating),
                                 {'lines': ['冻结'], 'marks': {}})
        self.calls.assert_not_called()
        self.assertEqual(self.calls.mock_calls, [])

    def test_saved_validator_errors_and_missing_observation_propagate(self):
        for key, _ in SPECIALS:
            with self.subTest(key=key):
                error = ValueError(key)
                self.validators[key].side_effect = error
                with self.assertRaises(ValueError) as raised:
                    gt_rating_basis.saved(self.temp, self.snapshot,
                                          {**self.reply, key: self.values[key]})
                self.assertIs(raised.exception, error)
        rating = {**self.reply, 'sf_prelaunch_rebounds': self.values['sf_prelaunch_rebounds']}
        del rating['sf_observation']
        with self.assertRaisesRegex(KeyError, 'sf_observation'):
            gt_rating_basis.saved(self.temp, self.snapshot, rating)

    def test_record_each_direct_field_and_persisted_json(self):
        for key, _ in SPECIALS:
            with self.subTest(key=key):
                self.calls.reset_mock()
                self.assert_specials(self.record({key: self.values[key]}), {key: self.values[key]})

    def test_record_all_fields_validated_in_order_and_preserves_base_json(self):
        result = self.record(self.values)
        self.assert_specials(result, self.values)
        stamp = self.snapshot['dataset']['cutoff']
        card = {dim + '_result': {'score': 'A'} for dim in gt_rating.DIMS}
        card.update(analysis_direction='long', conclusion_lines=[f'K1 · {stamp} · 做多 · test'])
        self.assertEqual(result, dict(record=self.pred['entry_sha'], release=gt_rating.RELEASE_SHA,
                                     prediction=self.pred, score_card=card,
                                     grades={dim + '_grade': 'A' for dim in gt_rating.DIMS},
                                     sf_observation=self.observation,
                                     ty_observation=self.reply['ty_observation'],
                                     ty_reason=None, dn_reason=None, **self.values))

    def test_record_fallbacks_and_direct_precedence(self):
        fallbacks = (
            ('platform_recovery', 'pt_recovery'),
            ('platform_prelaunch', 'pt_prelaunch'),
            ('platform_short_window', 'pt_short_window'),
            ('sf_prelaunch_rebounds', 'sf_basis'),
        )
        for key, fallback in fallbacks:
            for direct in (None, {}, {'direct': True, 'prelaunch_range_rebounds': [3]}):
                with self.subTest(key=key, direct=direct):
                    self.calls.reset_mock()
                    value = self.values[key]
                    fields = {key: direct}
                    if fallback == 'sf_basis':
                        fields[fallback] = value
                    else:
                        fields['basis'] = {fallback: {**value, 'span': 'old'}}
                        fields['pt_window'] = [4, 9]
                    expected = direct
                    if key == 'platform_recovery':
                        if direct is None:
                            expected = {**value, 'span': [4, 9]}
                    elif not direct:
                        expected = value if fallback == 'sf_basis' else {**value, 'span': 'old'}
                    self.assert_specials(self.record(fields), {key: expected})

    def test_record_skips_falsey_values_and_missing_required_evidence(self):
        cases = [{}, {'basis': None}, {'basis': {'pt_recovery': {}}},
                 {'dl_boundary': {'span': [1, 2]}},
                 {'dl_boundary': {'previous_balance': {}}},
                 {'sf_basis': {'other': True}},
                 {'sf_prelaunch_rebounds': {'other': True},
                  'sf_basis': self.values['sf_prelaunch_rebounds']}]
        cases.extend({key: empty} for key, _ in SPECIALS
                     for empty in (None, {}, False, [], '', 0) if key != 'platform_recovery')
        for fields in cases:
            with self.subTest(fields=fields):
                self.calls.reset_mock()
                self.assert_specials(self.record(fields), {})

    def test_record_recovery_accepts_every_non_none_value_without_fallback(self):
        for value in ({}, False, [], '', 0):
            with self.subTest(value=value):
                self.calls.reset_mock()
                fields = dict(platform_recovery=value, basis={'pt_recovery': {'fallback': True}})
                self.assert_specials(self.record(fields), {'platform_recovery': value})

    def test_record_validator_failure_prevents_writes_and_stops_at_that_item(self):
        for index, (key, _) in enumerate(SPECIALS):
            with self.subTest(key=key):
                self.calls.reset_mock()
                error = ValueError(key)
                self.validators[key].side_effect = error
                with self.assertRaises(ValueError) as raised:
                    self.record(self.values)
                self.assertIs(raised.exception, error)
                self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM gt_current_ratings').fetchone()[0], 0)
                self.assertEqual(self.calls.mock_calls,
                                 [getattr(call, prior)(*self.arguments(prior, self.values[prior]))
                                  for prior, _ in SPECIALS[:index+1]])
                self.validators[key].side_effect = None

    def test_record_extraction_exceptions_keep_their_types(self):
        cases = [({'basis': {'pt_recovery': {'value': True}}}, KeyError),
                 ({'dl_boundary': True}, AttributeError),
                 ({'sf_basis': True}, AttributeError),
                 ({'basis': True}, AttributeError)]
        for fields, error_type in cases:
            with self.subTest(fields=fields), self.assertRaises(error_type):
                self.record(fields)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM gt_current_ratings').fetchone()[0], 0)


class WorkerProjectionTests(unittest.TestCase):
    def test_pt_mark_without_line_replaces_only_the_mark(self):
        from web.services.gt_rating_basis_worker import display

        mark = [106, 237, 14.43, 14.495]
        receipt = {
            'prediction': {'grades': {'dl': 'S', 'pt': 'A', 'dn': '不适用'}},
            'basis': {'changed_dimensions': ['pt'], 'pt_mark': mark},
        }
        result = display(receipt, {'lines': {'pt': '原价带说明'}, 'marks': {'pt': [1, 20]}})
        self.assertEqual(result, {'receipt': receipt, 'lines': {}, 'marks': {'pt': mark}})


if __name__ == '__main__':
    unittest.main()
