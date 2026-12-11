"""Current standard worker must not publish another strategy into its cache."""
import unittest
import test_scanner as scanner


class DispatchBoundaryTests(scanner.WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        scanner.config.CHARTS_DIR.mkdir()
        self.manager = scanner.AnalysisTaskManager(scanner.config.DB_PATH, scanner.config.CHARTS_DIR,
                                                  scanner.config.LABELED_CASES_CSV, analyze=self.result)
        with scanner.get_db() as conn:
            conn.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        self.clock = scanner.patch('web.services.market_clock.validate_data_time')
        self.open_clock = scanner.patch('web.services.market_clock.market_open', return_value=True)
        self.clock.start()
        self.open_clock.start()

    def tearDown(self):
        self.manager.shutdown()
        self.clock.stop()
        self.open_clock.stop()
        super().tearDown()
    result = scanner.ScannerTests.result
    scan = scanner.ScannerTests.scan
    query = scanner.ScannerTests.query
    stock = scanner.WorkflowFixture.stock
    active = scanner.ScannerTests.active
    outbox = scanner.ScannerTests.outbox
    def test_nonstandard_backend_result_preserves_standard_cache(self):
        self.scan()
        before = self.stock()
        for mode in ('intent', 'unknown'):
            with self.subTest(mode=mode):
                self.manager.analyze = lambda *a: dict(self.result(), mode=mode)
                batch = self.manager.submit(['s'], purpose='scan', start_worker=False)
                self.manager._queue.get_nowait()
                self.manager.run_task(batch['task_ids'][0])
                self.manager._queue.task_done()
                after = self.stock()
                for field in ('score_card_json', 'chart_path', 'dl_grade', 'sf_grade', 'kline_end_time'):
                    self.assertEqual(after[field], before[field])
                task = self.query('SELECT * FROM analysis_tasks WHERE id=?', batch['task_ids'][0])[0]
                self.assertEqual(task['state'], 'failed')
                self.assertEqual(len(self.query('SELECT * FROM scan_results')), 1)

    def test_standard_publication_preserves_mode_and_direction_for_plan_capture(self):
        self.manager.analyze = lambda *a: dict(self.result(), direction='short')
        batch = self.manager.submit(['s'], purpose='scan', start_worker=False)
        self.manager._queue.get_nowait()
        self.manager.run_task(batch['task_ids'][0])
        self.manager._queue.task_done()
        import json
        metadata = json.loads(self.stock()['score_card_json'])['analysis_metadata']
        self.assertEqual(metadata.get('mode'), 'standard')
        self.assertEqual(metadata.get('direction'), 'short')
