"""Synthetic workbench pages, without application lifespan or production data."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests import test_gt_workbench_pages as pages
from tests.test_gt_workbench import FIRST, OLD, receipt
from web.services import gt_workbench as wb


class WorkbenchStructure(unittest.TestCase):
    setUp = pages.WorkbenchPages.setUp
    page = pages.WorkbenchPages.page

    def test_preview_scope(self):
        before = self.db.read_bytes()
        with patch('web.services.gt_structure_preview.preview',
                   return_value=dict(status='missing', reason='合成坐标缺证', missing=[])) as preview:
            for path in ('/compare', '/v2'):
                html = self.page(path, sample=FIRST, release=OLD)
                self.assertIn('V1 固定坐标诊断', html)
                self.assertIn('V2 未评级', html)
                self.assertIn('合成坐标缺证', html)
                preview.assert_called_once()
                _, stock, snapshot, release = preview.call_args.args
                self.assertEqual((stock['id'], snapshot['dataset']['period'], release),
                                 (FIRST, '1h', OLD))
                preview.reset_mock()
            for params in (dict(mode='self'), dict(release='bad'), dict(sample='absent')):
                self.assertNotIn('固定坐标诊断', self.page(**params))
            with patch.object(wb.gt_rule_versions, 'snapshot_from_connection', return_value={}):
                self.assertNotIn('固定坐标诊断', self.page('/v2'))
            preview.assert_not_called()
        self.assertEqual(before, self.db.read_bytes())

    def test_matching_grades_with_missing_criteria(self):
        def partial(conn, stock, snapshot):
            raw = receipt(conn, stock, snapshot)
            raw['grades'].update(dl='S', lk='A', sf='1st', ty='B', dn='A')
            raw['criteria'] = {'pt': '合成单侧判据', 'dl': '合成依据'}
            return raw

        with patch.object(wb, 'read_v2', partial):
            result = wb.build_workbench(self.db, sample=FIRST)
            html = self.page(sample=FIRST)
        self.assertEqual(result['comparison'], 'missing')
        self.assertIn('六维评级已核对相符 6/6', html)
        self.assertIn('PT 判据', html)
        self.assertIn('LK 判据', html)
        self.assertNotIn('已核对项一致', html)


if __name__ == '__main__':
    unittest.main()
