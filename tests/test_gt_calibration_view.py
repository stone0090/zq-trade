"""Read-only calibration rendering, binding and path protection in temporary data."""
import copy
import json
import unittest

from fastapi.testclient import TestClient
from tests.test_gt_candidates import CandidateTests
from web.app import app
from web.services import gt_candidates as service


class CalibrationViewTests(unittest.TestCase):
    def setUp(self):
        self.fixture = CandidateTests(methodName='runTest')
        self.fixture.setUp()
        self.base, self.root = self.fixture.base, self.fixture.root
        self.fixture.package['cases'][0].update(market='A股', symbol='雷曼光电 / 300162')
        us = copy.deepcopy(self.fixture.package['cases'][0])
        us.update(id='W20261003-C002', market='美股', symbol='IRDM')
        self.fixture.package['cases'].append(us)
        self.fixture.package['case_count'] = 2
        self.fixture.write()
        self.package = service.import_package(self.fixture.source, root=self.root)
        self.ident = self.package['id']
        self.client = TestClient(app)
        self.directory = self.root / self.ident

    def tearDown(self):
        self.fixture.tearDown()

    def write_run(self, run_id='run-one', created_at='2026-10-17T12:00:00+08:00'):
        case_id = 'W20261003-C001'
        image = service.asset(self.ident, case_id, 'frame', root=self.root).read_bytes()
        directory = self.directory / 'calibration-runs' / run_id
        directory.mkdir(parents=True)
        charts = {}
        for kind in ('system', 'plain'):
            path = directory / (case_id + '_' + kind + '.png')
            path.write_bytes(image)
            charts['chart' if kind == 'system' else 'plain_chart'] = {'name': path.name, 'sha256': service.sha(path)}
        run = {'schema': 'gt-calibration-run-v1', 'id': run_id,
               'source_package_sha256': self.package['manifest']['package_sha256'],
               'scope': 'cn-us', 'created_at': created_at,
               'summary': {'结论': '探索校核，不计算正式GT一致率', '已重绘': 1, '受阻案例': 1},
               'cases': [{'case_id': case_id, 'symbol': '300162', 'market': 'cn',
                          'comparison_status': '探索时点待确认', 'cutoff': '2026-09-28 10:30:00+08:00',
                          'time_basis': '仅候选收线时点，未获老师唯一指认',
                          'teacher_advice': {'verdict': '先放', 'reason': 'TY三根且尾部优势不足', 'qualification': 'ASR及画面，尚未核听'},
                          'system': {'grades': {'DL': 'S', 'TY': 'C'}, 'position_size': '等待',
                                     'decision_reason': 'TY尚未合格', 'input_sha256': 'a' * 64, **charts},
                          'comparison': {'status': '方向接近但理由待校准', 'notes': ['不能按探索截图计正式一致率']},
                          'blockers': ['精确决策截止未确认']},
                         {'case_id': 'W20261003-C002', 'symbol': 'IRDM', 'market': 'us',
                          'comparison_status': '缺盘中数据', 'cutoff': None, 'time_basis': '盘中缺失',
                          'teacher_advice': {'verdict': '不做', 'reason': '老师候选点评', 'qualification': '待核听'},
                          'system': None, 'comparison': {'status': '尚不能比较', 'notes': []}, 'blockers': ['缺当时盘中状态']}]}
        path = directory / 'manifest.json'
        path.write_text(json.dumps(run, ensure_ascii=False))
        return path, run

    def test_no_run_is_distinct_from_failed_run(self):
        self.assertIsNone(service.detail(self.ident, root=self.root)['calibration'])
        bad = self.directory / 'calibration-runs' / 'published-without-manifest'
        bad.mkdir(parents=True)
        response = self.client.get('/api/gt-candidates/' + self.ident)
        self.assertEqual(response.status_code, 409)
        self.assertIn('校核manifest缺失', response.json()['detail'])

    def test_latest_timezone_run_real_charts_and_scope_preserved(self):
        self.write_run('zzz-older', '2026-10-17T12:00:00+08:00')
        self.write_run('aaa-newer', '2026-10-17T05:00:00Z')
        result = service.detail(self.ident, root=self.root)
        self.assertEqual(result['calibration']['id'], 'aaa-newer')
        response = self.client.get('/api/gt-candidates/' + self.ident + '?scope=cn-us')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['view_scope'], 'cn-us')
        self.assertEqual(response.json()['visible_evaluation_summary']['counts']['已完成真实OHLC重绘'], 1)
        page = self.client.get('/annotations/candidates/' + self.ident + '?scope=cn-us')
        self.assertEqual(page.status_code, 200)
        for text in ('最新真实行情校核', '系统六维重绘图', '纯行情对照图', '本轮采用截止', 'TY三根且尾部优势不足', '缺盘中数据', '未用空结果充作系统通过', '不能把图已画出或方向相同当作正式GT一致率'):
            self.assertIn(text, page.text)
        for kind in ('plain', 'system'):
            response = self.client.get(f'/api/gt-candidates/{self.ident}/calibration/aaa-newer/cases/W20261003-C001/charts/{kind}')
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.content.startswith(b'\x89PNG'))
        self.assertEqual(result['formal_GT_approved_count'], 0)

    def test_wrong_package_binding_and_bad_json_are_errors(self):
        path, run = self.write_run()
        run['source_package_sha256'] = '0' * 64
        path.write_text(json.dumps(run))
        response = self.client.get('/api/gt-candidates/' + self.ident)
        self.assertEqual(response.status_code, 409)
        self.assertIn('原包SHA', response.json()['detail'])
        path.write_text('{not-json')
        self.assertEqual(self.client.get('/annotations/candidates/' + self.ident).status_code, 409)

    def test_chart_sha_change_blocks_the_run_and_asset(self):
        path, _ = self.write_run()
        chart = path.parent / 'W20261003-C001_system.png'
        chart.write_bytes(b'changed')
        response = self.client.get('/api/gt-candidates/' + self.ident)
        self.assertEqual(response.status_code, 409)
        self.assertIn('校核图件SHA不一致', response.json()['detail'])
        response = self.client.get(f'/api/gt-candidates/{self.ident}/calibration/run-one/cases/W20261003-C001/charts/system')
        self.assertEqual(response.status_code, 409)

    def test_absolute_traversal_chart_names_and_invalid_kinds_rejected(self):
        path, run = self.write_run()
        for wrong in ('../outside.png', '/tmp/outside.png', 'W20261003-C001_plain.png'):
            run['cases'][0]['system']['chart']['name'] = wrong
            path.write_text(json.dumps(run))
            self.assertEqual(self.client.get('/api/gt-candidates/' + self.ident).status_code, 409)
        run['cases'][0]['system']['chart']['name'] = 'W20261003-C001_system.png'
        path.write_text(json.dumps(run))
        for bad in ('../../escape', 'frame', 'manifest.json'):
            with self.assertRaises(ValueError):
                service.calibration_asset(self.ident, 'run-one', 'W20261003-C001', bad, root=self.root)
        with self.assertRaises(ValueError):
            service.calibration_asset(self.ident, '../run-one', 'W20261003-C001', 'system', root=self.root)
        response = self.client.get(f'/api/gt-candidates/{self.ident}/calibration/run-one/cases/W20261003-C002/charts/system')
        self.assertEqual(response.status_code, 404)

    def test_symlink_chart_even_with_correct_hash_rejected(self):
        path, _ = self.write_run()
        chart = path.parent / 'W20261003-C001_system.png'
        outside = self.base / 'outside.png'
        outside.write_bytes(chart.read_bytes())
        chart.unlink(); chart.symlink_to(outside)
        response = self.client.get('/api/gt-candidates/' + self.ident)
        self.assertEqual(response.status_code, 409)
        self.assertIn('符号链接', response.json()['detail'])

    def test_run_root_and_manifest_symlinks_rejected(self):
        path, _ = self.write_run()
        outside = self.base / 'outside-manifest.json'
        outside.write_bytes(path.read_bytes())
        path.unlink(); path.symlink_to(outside)
        self.assertEqual(self.client.get('/api/gt-candidates/' + self.ident).status_code, 409)
        path.unlink(); outside.rename(path)
        runs = path.parent.parent
        new_runs = self.base / 'other-runs'
        runs.rename(new_runs); runs.symlink_to(new_runs, target_is_directory=True)
        self.assertEqual(self.client.get('/api/gt-candidates/' + self.ident).status_code, 409)

    def test_malformed_unknown_duplicate_and_market_rows_rejected(self):
        path, original = self.write_run()
        mutations = [lambda r: r.update(created_at='2026-10-17T10:00:00'),
                     lambda r: r['cases'][0].update(case_id='OTHER'),
                     lambda r: r['cases'].append(copy.deepcopy(r['cases'][0])),
                     lambda r: r['cases'][0].update(market='us')]
        for mutate in mutations:
            run = copy.deepcopy(original); mutate(run); path.write_text(json.dumps(run))
            self.assertEqual(self.client.get('/api/gt-candidates/' + self.ident).status_code, 409)


if __name__ == '__main__':
    unittest.main()
