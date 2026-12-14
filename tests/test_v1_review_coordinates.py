"""Synthetic frozen inputs and real temporary files. Never launch a worker."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.rating_engine.config import RELEASE_SHA
from web.services import chart_coordinates as charts, gt_rating_basis as basis
from web.services.gt_rating_display import market_digest


class ReviewCoordinatesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ds = dict(period='1h', cutoff='t2', bars=[dict(time=f't{i}') for i in range(3)])
        self.snapshot = dict(dataset=ds, sha256=market_digest(ds))
        grades = dict(dl='S', pt='A', lk='B', sf='2nd', ty='S', dn='A')
        prefix = market_digest(dict(ds, bars=ds['bars'][:2], cutoff='t1'))
        self.pred = dict(bar=1, direction='long', grades=grades, entry_sha=prefix)
        self.rating = dict(record=prefix, prediction=self.pred, release=RELEASE_SHA,
                           grades={k + '_grade': v for k, v in grades.items()})
        self.receipt = dict(input_sha=self.snapshot['sha256'], release=RELEASE_SHA, prediction=self.pred)
        self.pt = [0, 1, 10, 12]
        self.other = [0, 1, 11, 13]
        self.args = self.root, self.snapshot, self.pred, RELEASE_SHA
        self.path = charts.path_for(*self.args, gt=True)
        self.worker = self.enterContext(patch.object(charts, '_retained'))
        self.worker.return_value = dict(receipt=self.receipt, marks=dict(pt=self.pt))

    def prepare(self):
        return charts.prepare_gt(self.root, self.snapshot, self.rating)

    def save_basis(self, marks, **extra):
        path = basis._path(self.root, self.snapshot, self.rating)
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(dict(lines={}, marks=marks, **extra)))
        return path

    def test_cold_cache_and_disk_restart(self):
        self.save_basis(dict(pt=self.pt, dl=[0, 1]))
        charts.write(*self.args, dict(ty=[0, 1]), gt=True)
        self.assertEqual(self.prepare(), dict(pt=self.pt))
        self.worker.assert_called_once_with(self.snapshot['dataset'], self.pred)
        with tempfile.TemporaryDirectory() as restarted:
            path = charts.path_for(restarted, *self.args[1:], gt=True)
            path.parent.mkdir(parents=True)
            path.write_bytes(self.path.read_bytes())
            self.assertEqual(charts.prepare_gt(restarted, self.snapshot, self.rating), dict(pt=self.pt))
        self.assertEqual(self.worker.call_count, 1)

    def test_renamed_basis_cannot_certify_itself_or_override_prior(self):
        path = self.save_basis(dict(pt=self.other), receipt=self.receipt)
        self.assertIsNone(self.prepare())
        self.worker.assert_called_once()
        self.assertFalse(self.path.exists())
        path.unlink()
        self.assertEqual(self.prepare(), dict(pt=self.pt))
        before = self.path.read_bytes()
        self.save_basis(dict(pt=self.other))
        self.assertIsNone(self.prepare())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.worker.call_count, 2)

    def test_corrupt_and_wrong_key(self):
        self.prepare()
        payload = json.loads(self.path.read_bytes())
        payload['marks']['pt'] = self.other
        for content in ('{', json.dumps(payload),
                        json.dumps(charts._bound(self.snapshot, self.pred, 'old', dict(pt=self.pt))),
                        json.dumps(charts._bound(self.snapshot, dict(self.pred, direction='short'),
                                                 RELEASE_SHA, dict(pt=self.pt)))):
            self.path.write_text(content)
            self.assertIsNone(charts.read(*self.args, gt=True))
        self.save_basis({}).write_text('{')
        self.assertIsNone(self.prepare())
        self.worker.assert_called_once()

    def test_invalid_rating_and_non_retained_grades(self):
        for update in (dict(release='old'), dict(record='wrong'), dict(input_sha='wrong'),
                       dict(prediction=dict(self.pred, bar=2))):
            self.assertIsNone(charts.prepare_gt(self.root, self.snapshot, dict(self.rating, **update)))
        for dl, pt in [('C', 'A'), ('S', 'C'), ('S', 'S')]:
            self.pred['grades'].update(dl=dl, pt=pt)
            self.rating['grades'].update(dl_grade=dl, pt_grade=pt)
            self.save_basis(dict(pt=self.pt))
            self.assertIsNone(self.prepare())
        self.worker.assert_not_called()

    def test_b_requires_valid_evidence_even_with_saved_receipt(self):
        self.pred['grades']['pt'] = self.rating['grades']['pt_grade'] = 'B'
        self.save_basis(dict(pt=self.pt), receipt=dict(self.receipt, release='old'))
        self.assertIsNone(self.prepare())
        self.worker.assert_not_called()
        self.save_basis(dict(pt=self.pt))
        self.assertEqual(self.prepare(), dict(pt=self.pt))
        self.worker.assert_called_once()

    def test_bad_receipts_and_worker_failures(self):
        for receipt in (None, {}, dict(self.receipt, release='old'), dict(self.receipt, input_sha='wrong'),
                        dict(self.receipt, prediction=dict(self.pred, direction='short'))):
            self.worker.return_value = dict(receipt=receipt, marks=dict(pt=self.pt))
            self.assertIsNone(self.prepare())
        for error in (subprocess.TimeoutExpired('worker', 1), ValueError(), RuntimeError()):
            self.worker.side_effect = error
            self.assertIsNone(self.prepare())
        self.assertFalse(self.path.exists())

    def test_special_dispatch_and_validator_failure(self):
        self.pred['grades']['pt'] = self.rating['grades']['pt_grade'] = 'S'
        self.rating['reentered_parent'] = {'proof': True}
        marks = dict(pt=self.pt, dl=[0, 1])
        with patch('web.services.gt_rating_display.reentered_parent_basis',
                   return_value=dict(marks=marks)) as validate:
            self.assertEqual(self.prepare(), marks)
            validate.assert_called_once_with(self.snapshot['dataset'], self.pred, self.rating['reentered_parent'])
            validate.side_effect = ValueError()
            self.assertIsNone(self.prepare())
        self.worker.assert_not_called()

    def test_candidate_and_invalid_prices(self):
        for marks in (dict(pt_candidate=self.pt), dict(pt=self.pt, pt_candidate=self.other),
                      dict(pt=[0, 1, float('nan'), 12]), dict(pt=[0, 1, 10, float('inf')]),
                      dict(pt=[0, 1, 0, 12]), dict(pt=[0, 2, 10, 12]), dict(pt=[0, 1, 12, 10])):
            self.worker.return_value = dict(receipt=self.receipt, marks=marks)
            self.assertIsNone(self.prepare())
            self.save_basis(marks)
            self.worker.reset_mock()
            self.assertIsNone(self.prepare())
            self.worker.assert_not_called()
            basis._path(self.root, self.snapshot, self.rating).unlink()
        self.assertFalse(self.path.exists())

    def test_merge_keeps_original_overlays_and_suppresses_conflict(self):
        self.prepare()
        original = dict(lk=[0, 1], sf=[1, 1], ty=[0, 1])
        for pt in (self.pt, self.other):
            marks = dict(original, pt=pt)
            merged = charts.merge(*self.args, marks, gt=True)
            self.assertEqual(merged, marks if pt == self.pt else original)
            self.assertEqual(marks['pt'], pt)
