"""Explicit weekly import preserves human GT and binds frozen sample evidence.

The source package and tiny OHLC fixtures here are synthetic engineering data,
not teacher-quality or trading-performance evidence. No live providers are used.
"""
import copy
import json
import socket
import sqlite3
import unittest
from unittest.mock import patch

from tests import test_gt_candidates as candidate_fixture
from web import config
from web.database import init_db
from web.services import gt_candidates, gt_samples


class GTSampleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = candidate_fixture.CandidateTests(methodName='runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.base, self.root = self.fixture.base, self.fixture.root
        self.database = self.base / 'samples.db'
        self.csv = self.base / 'labels.csv'
        self.charts = self.base / 'charts'
        self.evidence = self.base / 'frozen'
        config_patch = patch.multiple(config, DB_PATH=self.database,
                                      LABELED_CASES_CSV=self.csv,
                                      CHARTS_DIR=self.charts,
                                      IMPORT_LABELED_CASES=False,
                                      SCHEDULER_ENABLED=False)
        config_patch.start()
        self.addCleanup(config_patch.stop)
        for function in ('connect', 'connect_ex'):
            blocker = patch.object(socket.socket, function,
                                   side_effect=AssertionError('GT tests must stay offline'))
            blocker.start()
            self.addCleanup(blocker.stop)
        init_db()
        self.client = self.fixture.client
        with sqlite3.connect(self.database) as conn:
            conn.execute('''INSERT INTO stocks(id,symbol,market,end_date,status,created_at)
                            VALUES ('old-human','300162','cn','2026-10-02','completed','2026-10-01')''')
            conn.execute('''INSERT INTO stocks(id,symbol,market,end_date,status,created_at,monitoring_state)
                            VALUES ('universe','300162','cn',NULL,'completed','2026-10-01','enabled')''')
            conn.execute('''INSERT INTO labels(id,stock_id,dl_grade,dl_note,verdict,reason,created_at,updated_at)
                            VALUES ('old-label','old-human','S','原备注','等待','原人工判断','2026-10-01','2026-10-01')''')
        self.csv.write_bytes(b'original human projection\n')
        self.original_labels = self.labels()
        self.original_csv = self.csv.read_bytes()
        prototype = copy.deepcopy(self.fixture.package['cases'][0])
        self.fixture.package['cases'] = []
        for index in range(1, 16):
            case = copy.deepcopy(prototype)
            market = 'A股' if index <= 3 else '美股' if index <= 13 else '港股'
            symbol = '雷曼光电 / 300162' if index <= 2 else '688023' if index == 3 else f'CASE{index}'
            case.update(id=f'W20261003-C{index:03d}', market=market, symbol=symbol,
                        case_category='持仓动作反例' if index == 3 else '条件性')
            self.fixture.package['cases'].append(case)
        self.fixture.package['case_count'] = 15
        self.fixture.write()
        imported = gt_candidates.import_package(self.fixture.source, root=self.root)
        self.ident = imported['id']
        self.directory = self.root / self.ident
        self.packet_bytes = (self.directory / 'package.json').read_bytes()
        self.source_bytes = self.fixture.source.read_bytes()
        self.package_sha = imported['manifest']['package_sha256']

    def labels(self):
        with sqlite3.connect(self.database) as conn:
            return conn.execute('SELECT * FROM labels ORDER BY id').fetchall()

    def test_offline_import_reuses_name_from_existing_stock(self):
        with sqlite3.connect(self.database) as conn:
            conn.execute("INSERT INTO stocks(id,symbol,symbol_name,market,status,created_at) VALUES ('known-us','CASE4','本地已知名称','us','pending','2026-10-01')")
        with patch('web.services.instrument_lookup.query_name',side_effect=AssertionError('import must stay offline')):
            self.import_samples()
        row=next(r for r in self.source_rows() if r['symbol']=='CASE4')
        self.assertEqual(row['symbol_name'],'本地已知名称')
        self.assertEqual(self.labels(),self.original_labels)

    def import_samples(self):
        return gt_samples.import_weekly_samples(
            self.ident, db_path=self.database, root=self.root,
            charts_dir=self.charts, evidence_dir=self.evidence)

    def source_rows(self):
        with sqlite3.connect(self.database) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute("SELECT * FROM stocks WHERE source_type='weekly-teaching' ORDER BY gt_source_key")]

    def write_run(self, case_index=1, *, holding=False):
        case_id = f'W20261003-C{case_index:03d}'
        case = self.fixture.package['cases'][case_index - 1]
        symbol = case['symbol'].split('/')[-1].strip()
        image = gt_candidates.asset(self.ident, case_id, 'frame', root=self.root).read_bytes()
        directory = self.directory / 'calibration-runs' / 'synthetic-replay'
        directory.mkdir(parents=True)
        stamps = ['2026-09-28 10:30:00', '2026-09-28 10:45:00', '2026-09-28 11:00:00'] if holding else [
            '2026-09-28 10:30:00', '2026-09-28 11:30:00', '2026-09-28 14:00:00']
        input_path = directory / (case_id + '_input.csv')
        input_path.write_text('time,Open,High,Low,Close,Volume\n' + ''.join(
            stamp + ',10,11,9,10.5,100\n' for stamp in stamps))
        result = {'symbol': symbol, 'market': 'cn', 'data_start': stamps[0],
                  'data_end': stamps[-1], 'total_klines': 3,
                  'position_size': None if holding else '等待',
                  'position_reason': '持仓时序事实' if holding else '规则条件尚未满足'}
        grades = {key: None for key in ('DL', 'PT', 'LK', 'SF', 'TY', 'DN')}
        if not holding:
            grades.update(DL='C', PT='A', LK='B', SF='2nd', TY='C', DN='A')
            for key, grade in grades.items():
                result[key.lower() + '_result'] = {'score': grade}
        (directory / (case_id + '_result.json')).write_text(json.dumps(result))
        charts = {}
        for kind in ('system', 'plain'):
            chart = directory / (case_id + '_' + kind + '.png')
            chart.write_bytes(image)
            charts['chart' if kind == 'system' else 'plain_chart'] = {'name': chart.name, 'sha256': gt_candidates.sha(chart)}
        system = {'engine': 'holding-chronology' if holding else 'rules',
                  'input_first': stamps[0], 'input_last': stamps[-1], 'bars': 3,
                  'input_sha256': gt_candidates.sha(input_path),
                  'source_csv': {'period': '15m' if holding else '1h',
                                 'timezone': 'Asia/Shanghai', 'time_label': 'end'},
                  'grades': grades, 'position_size': result['position_size'],
                  'decision_reason': result['position_reason'], **charts}
        run = {'schema': 'gt-calibration-run-v1', 'id': directory.name,
               'source_package_sha256': self.package_sha, 'scope': 'cn-us',
               'created_at': '2026-10-17T12:00:00+08:00',
               'summary': {'qualification': '工程合成夹具'},
               'cases': [{'case_id': case_id, 'symbol': symbol, 'market': 'cn',
                          'comparison_status': '待复核', 'cutoff': None,
                          'time_basis': '老师决策时点未确认，保留真实输入边界',
                          'teacher_advice': {'verdict': '等待条件', 'reason': '机器转写待核听'},
                          'system': system, 'comparison': {'status': '待复核', 'notes': []},
                          'blockers': ['精确决策时点未确认']} ]}
        manifest = directory / 'manifest.json'
        manifest.write_text(json.dumps(run, ensure_ascii=False))
        return directory, manifest, run

    def test_explicit_import_creates_13_real_samples_and_preserves_existing_gt(self):
        report = self.import_samples()
        self.assertEqual(report['imported'], 13)
        self.assertEqual(report['human_labels_written'], 0)
        self.assertFalse(report['csv_written'])
        rows = self.source_rows()
        self.assertEqual(len(rows), 13)
        self.assertEqual(sum(row['market'] == 'cn' for row in rows), 3)
        self.assertEqual(sum(row['market'] == 'us' for row in rows), 10)
        self.assertTrue(all(row['is_gt_sample'] for row in rows))
        self.assertTrue(all(row['end_date'] is None for row in rows))
        # Distinct source cases survive even for the same symbol and null time.
        self.assertEqual(sum(row['symbol'] == '300162' for row in rows), 2)
        self.assertEqual(len({row['id'] for row in rows}), 13)
        self.assertEqual(len({row['gt_source_key'] for row in rows}), 13)
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual(self.csv.read_bytes(), self.original_csv)
        self.assertEqual((self.directory / 'package.json').read_bytes(), self.packet_bytes)
        self.assertEqual(self.fixture.source.read_bytes(), self.source_bytes)
        self.assertEqual(self.client.get('/api/stocks?tag=周会%202026-10-03').json()['total'], 13)
        self.assertEqual(self.client.get('/api/stocks?label_status=labeled').json()['total'], 1)
        for row in self.client.get('/api/stocks?page_size=100').json()['items']:
            if row['id'] in report['stock_ids']:
                self.assertTrue(row['has_teacher_comparison'])
                self.assertEqual(row['label_status'], 'unlabeled')
        universe = self.client.get('/api/universe/stocks?watch_status=all&page_size=100').json()
        self.assertEqual({row['id'] for row in universe['items']}, {'universe'})

    def test_repeated_import_and_restart_do_not_duplicate_or_reapprove(self):
        first = self.import_samples()
        second = self.import_samples()
        self.assertEqual(second['imported'], 0)
        self.assertEqual(second['skipped'], 13)
        self.assertEqual(first['stock_ids'], second['stock_ids'])
        before = self.source_rows()
        init_db()
        self.assertEqual(self.source_rows(), before)
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual((self.directory / 'package.json').read_bytes(), self.packet_bytes)

    def test_teacher_material_uses_same_detail_and_does_not_create_human_labels(self):
        report = self.import_samples()
        stock_id = report['stock_ids'][0]
        teacher = gt_samples.teacher_comparison(stock_id, db_path=self.database)
        self.assertEqual(teacher['case_id'], 'W20261003-C001')
        self.assertEqual(teacher['verdict'], '等待条件')
        self.assertEqual(teacher['qualification'], '机器转写待核听')
        self.assertFalse(teacher['frozen_replay_available'])
        detail_response = self.client.get('/api/stocks/' + stock_id)
        self.assertEqual(detail_response.status_code, 200, detail_response.text)
        detail = detail_response.json()
        self.assertEqual(detail['teacher_comparison']['case_id'], teacher['case_id'])
        self.assertEqual(detail['label_status'], 'unlabeled')
        self.assertIsNone(detail['label'])
        self.assertFalse(detail['frozen_replay_available'])
        self.assertEqual(self.client.get('/stocks/' + stock_id + '?from_page=annotations').status_code, 200)
        self.assertEqual(self.client.put('/api/stocks/' + stock_id, json={'tags': ['普通标签']} ).status_code, 200)
        self.assertEqual(self.client.get('/api/stocks?tag=普通标签').json()['total'], 1)
        self.assertEqual(self.labels(), self.original_labels)

    def test_deleted_sample_is_not_resurrected_by_restart_or_reimport(self):
        report = self.import_samples()
        deleted = report['stock_ids'][0]
        response = self.client.delete('/api/stocks/' + deleted)
        self.assertEqual(response.status_code, 200, response.text)
        init_db()
        replay = self.import_samples()
        self.assertEqual(replay['imported'], 0)
        self.assertEqual(replay['skipped'], 12)
        self.assertEqual(replay['deleted_sources'], 1)
        self.assertNotIn(deleted, {row['id'] for row in self.source_rows()})
        self.assertEqual(len(self.source_rows()), 12)
        self.assertEqual(self.labels(), self.original_labels)

    def test_frozen_input_chart_and_teacher_time_remain_distinct_and_verifiable(self):
        _, _, run = self.write_run()
        report = self.import_samples()
        stock_id = report['stock_ids'][0]
        row = self.source_rows()[0]
        self.assertEqual(row['end_date'], '2026-09-28 14:00:00')
        self.assertEqual(row['kline_end_time'], '2026-09-28 14:00:00')
        frozen = gt_samples.load_frozen_input(stock_id, db_path=self.database)
        self.assertEqual(frozen['period'], '1h')
        self.assertEqual(frozen['timezone'], 'Asia/Shanghai')
        self.assertEqual(len(frozen['frame']), 3)
        self.assertEqual(frozen['cutoff'], row['kline_end_time'])
        teacher = gt_samples.teacher_comparison(stock_id, db_path=self.database)
        self.assertIsNone(teacher['time']['teacher_decision_time'])
        self.assertEqual(teacher['time']['input_last'], run['cases'][0]['system']['input_last'])
        self.assertTrue(teacher['frozen_replay_available'])
        self.assertTrue(self.client.get('/api/stocks/' + stock_id + '/chart').content.startswith(b'\x89PNG'))
        detail = self.client.get('/api/stocks/' + stock_id).json()
        self.assertEqual(detail['dl_grade'], 'C')
        self.assertEqual(detail['label_status'], 'unlabeled')
        self.assertTrue(detail['frozen_replay_available'])
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual(self.csv.read_bytes(), self.original_csv)

    def test_invalid_frozen_result_aborts_whole_import_without_partial_rows(self):
        directory, _, _ = self.write_run()
        input_csv = directory / 'W20261003-C001_input.csv'
        input_csv.write_bytes(input_csv.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            self.import_samples()
        self.assertEqual(self.source_rows(), [])
        with sqlite3.connect(self.database) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM gt_teacher_materials').fetchone()[0], 0)
        self.assertFalse(self.evidence.exists())
        self.assertFalse(self.charts.exists())
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual(self.csv.read_bytes(), self.original_csv)

    def test_copied_frozen_csv_tamper_is_rejected_on_read(self):
        self.write_run()
        report = self.import_samples()
        stock_id = report['stock_ids'][0]
        copied = self.evidence / stock_id / 'input.csv'
        copied.write_bytes(copied.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            gt_samples.load_frozen_input(stock_id, db_path=self.database)
        response = self.client.get('/api/stocks/' + stock_id)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual((self.directory / 'package.json').read_bytes(), self.packet_bytes)

    def test_holding_frozen_15m_evidence_keeps_entry_dimensions_empty(self):
        self.write_run(case_index=3, holding=True)
        report = self.import_samples()
        holding = next(row for row in self.source_rows() if row['sample_purpose'] == 'holding')
        frozen = gt_samples.load_frozen_input(holding['id'], db_path=self.database)
        self.assertEqual(frozen['period'], '15m')
        self.assertEqual(frozen['sample_purpose'], 'holding')
        for key in ('dl_grade', 'pt_grade', 'lk_grade', 'sf_grade', 'ty_grade', 'dn_grade'):
            self.assertIsNone(holding[key])
        detail = self.client.get('/api/stocks/' + holding['id']).json()
        self.assertEqual(detail['sample_purpose'], 'holding')
        self.assertFalse(detail['frozen_replay_available'])
        self.assertIn('小时', detail['replay_unavailable_reason'])
        self.assertEqual(self.labels(), self.original_labels)

    def test_reanalysis_passes_frozen_ohlc_to_rules_without_market_fetch(self):
        self.write_run()
        self.import_samples()
        stock = self.source_rows()[0]
        from web.services.gt_replay import analyze_frozen_sample
        from web.services.gt_samples import load_frozen_input
        frozen = load_frozen_input(stock['id'], db_path=self.database)
        with patch('web.services.analysis._rule_analyze_stock',
                   return_value={'score_card': {'test_result': True}}) as analyze:
            result = analyze_frozen_sample(stock, str(self.charts))
        analyze.assert_called_once()
        positional, keywords = analyze.call_args
        self.assertEqual(positional[:2], ('300162', '2026-09-28 14:00:00'))
        self.assertTrue(keywords['frame'].equals(frozen['frame']))
        self.assertEqual(result['engine'], 'rules')
        self.assertEqual(result['score_card']['input_evidence']['sha256'], frozen['sha256'])
        self.assertEqual(result['score_card']['replayed_frozen_input_sha256'], frozen['sha256'])
        self.assertEqual(self.labels(), self.original_labels)

    def test_teacher_draft_keeps_source_scope_and_ignores_system_grades(self):
        material={'verdict':'仅熟悉此品种时考虑半R','reason':['筹码积累不足'],
                  'conditions':['需先企稳'],'qualification':'机器转写尚未核听',
                  'source_title':'2026-10-03周会','case_id':'CASE-1','source_url':'/annotations/candidates/source#CASE-1',
                  'system':{'grades':{'DL':'S','PT':'A'}}}
        draft=gt_samples.teacher_label_draft(material)
        self.assertEqual(set(draft),{'verdict','reason'})
        self.assertEqual(draft['verdict'],material['verdict'])
        for value in ('筹码积累不足','需先企稳','尚未核听','CASE-1','/annotations/candidates/source#CASE-1'):
            self.assertIn(value,draft['reason'])
        self.assertIsNone(gt_samples.teacher_label_draft({'system':material['system']}))

    def test_teacher_material_remains_available_outside_label_page(self):
        self.write_run()
        self.import_samples()
        stock=self.source_rows()[0]
        before=self.labels()
        detail=self.client.get('/api/stocks/'+stock['id']).json()
        draft=detail['teacher_comparison']['label_draft']
        self.assertEqual(detail['label_status'],'unlabeled')
        self.assertEqual(draft['verdict'],'等待条件')
        self.assertNotIn('dl_grade',draft)
        self.assertEqual(self.labels(),before)
        html=self.client.get('/stocks/'+stock['id']).text
        self.assertNotIn('teacher-prefill-hint',html)
        self.assertNotIn('id="teacher-comparison"',html)
        page_detail=self.client.get('/api/stocks/'+stock['id']+'?include_teacher=false')
        self.assertEqual(page_detail.status_code,200,page_detail.text)
        self.assertIsNone(page_detail.json()['teacher_comparison'])
        self.assertEqual(page_detail.json()['label_status'],'unlabeled')
        saved=self.client.put('/api/stocks/'+stock['id']+'/label',json=draft)
        self.assertEqual(saved.status_code,200,saved.text)
        detail=self.client.get('/api/stocks/'+stock['id']).json()
        self.assertEqual(detail['label_status'],'labeled')
        self.assertEqual(detail['label']['verdict'],'等待条件')
        self.assertIn('来源：',detail['label']['reason'])
        self.assertIsNone(detail['label']['dl_grade'])
        # A subsequent load/reanalysis still returns the saved human decision.
        changed={**draft,'verdict':'人工另行判断','dl_grade':'B'}
        self.assertEqual(self.client.put('/api/stocks/'+stock['id']+'/label',json=changed).status_code,200)
        detail=self.client.get('/api/stocks/'+stock['id']).json()
        self.assertEqual(detail['label']['verdict'],'人工另行判断')
        self.assertEqual(detail['label']['dl_grade'],'B')
        self.assertEqual(detail['teacher_comparison']['label_draft']['verdict'],'等待条件')

    def test_recorded_hourly_revision_keeps_teacher_original_verifiable(self):
        self.write_run()
        self.import_samples()
        stock=self.source_rows()[0]
        original=gt_samples.load_frozen_input(stock['id'],db_path=self.database)
        card=json.loads(stock['score_card_json'])
        dataset=card['input_evidence']['dataset']
        dataset['bars'][0]['Close']=10.6
        digest=__import__('hashlib').sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        card['input_evidence']['sha256']=digest
        with sqlite3.connect(self.database) as conn:
            conn.execute('INSERT INTO gt_analysis_inputs(stock_id,cutoff,original_sha256,evidence_json,original_record_json,created_at) VALUES (?,?,?,?,?,?)',
                         (stock['id'],stock['kline_end_time'],original['sha256'],json.dumps(card['input_evidence']),json.dumps(stock),'2026-10-17'))
            conn.execute('UPDATE stocks SET score_card_json=? WHERE id=?',(json.dumps(card),stock['id']))
        revised=gt_samples.load_frozen_input(stock['id'],db_path=self.database)
        self.assertEqual(revised['sha256'],digest)
        teacher=gt_samples.teacher_comparison(stock['id'],db_path=self.database)
        self.assertEqual(teacher['time']['period'],'1h')
        self.assertEqual(self.labels(),self.original_labels)
        # A valid current payload without a matching recorded revision must still fail.
        with sqlite3.connect(self.database) as conn:
            conn.execute('UPDATE gt_analysis_inputs SET original_sha256=? WHERE stock_id=?',('wrong',stock['id']))
        with self.assertRaisesRegex(ValueError,'绑定失败'):
            gt_samples.load_frozen_input(stock['id'],db_path=self.database)

    def test_unfrozen_and_holding_samples_cannot_queue_current_market_analysis(self):
        self.import_samples()
        from web.services.analysis_tasks import AnalysisTaskManager, TaskConflict
        manager = AnalysisTaskManager(self.database, self.charts, self.csv)
        sample_ids = [row['id'] for row in self.source_rows()]
        for stock_id in sample_ids:
            with self.subTest(stock_id=stock_id):
                with self.assertRaises(TaskConflict):
                    manager.submit([stock_id], start_worker=False)
        with sqlite3.connect(self.database) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM analysis_tasks').fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM stocks WHERE source_type='weekly-teaching' AND status='pending'").fetchone()[0], 13)
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual(self.csv.read_bytes(), self.original_csv)

    def test_frozen_date_edit_rejection_is_atomic_for_single_and_batch_updates(self):
        self.write_run()
        self.import_samples()
        stock = self.source_rows()[0]
        with sqlite3.connect(self.database) as conn:
            before = {table: conn.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
                      for table in ('stocks', 'labels', 'tags', 'stock_tags',
                                    'gt_teacher_materials', 'analysis_tasks')}
        old_csv = self.csv.read_bytes()
        operations = [
            ('put', '/api/stocks/' + stock['id'],
             {'end_date': '2026-10-05', 'tags': ['不得写入']}),
            ('post', '/api/stocks/batch-update',
             {'stock_ids': ['old-human', stock['id']], 'end_date': '2026-10-05',
              'tags': ['不得批量写入'], 'tag_mode': 'replace'}),
        ]
        for method, path, payload in operations:
            with self.subTest(method=method):
                response = getattr(self.client, method)(path, json=payload)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertIn('冻结', response.json()['detail'])
                with sqlite3.connect(self.database) as conn:
                    after = {table: conn.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall()
                             for table in before}
                self.assertEqual(after, before)
                self.assertEqual(self.csv.read_bytes(), old_csv)
                self.assertEqual(self.client.get('/api/stocks/' + stock['id']).status_code, 200)

    def test_same_frozen_date_is_noop_for_single_and_batch_updates(self):
        self.write_run()
        self.import_samples()
        stock = self.source_rows()[0]
        before = self.source_rows()
        old_csv = self.csv.read_bytes()
        for method, path, payload in [
            ('put', '/api/stocks/' + stock['id'], {'end_date': stock['end_date']}),
            ('post', '/api/stocks/batch-update',
             {'stock_ids': [stock['id']], 'end_date': stock['end_date']}),
        ]:
            with self.subTest(method=method):
                response = getattr(self.client, method)(path, json=payload)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(self.source_rows(), before)
                self.assertEqual(self.labels(), self.original_labels)
                self.assertEqual(self.csv.read_bytes(), old_csv)
                self.assertEqual(self.client.get('/api/stocks/' + stock['id']).status_code, 200)

    def test_real_manager_skips_fundamentals_and_uses_frozen_branch(self):
        self.write_run()
        self.import_samples()
        stock = self.source_rows()[0]
        from web.services.analysis_tasks import AnalysisTaskManager
        from web.services.analysis_contract import AnalysisResult, DIMENSIONS
        original_card = json.loads(stock['score_card_json'])
        result = AnalysisResult.model_validate({
            'engine': 'rules', 'score_card': original_card,
            'grades': {key: stock[key] for key in DIMENSIONS},
            'conclusion': '冻结规则回放结果', 'position_size': '等待',
            'symbol_name': stock['symbol_name'], 'market': stock['market'],
            'chart_path': stock['chart_path'], 'last_data_time': stock['kline_end_time'],
            'last_price': 10.5,
        }).model_dump()
        with patch('web.services.fundamentals.refresh_fundamentals') as refresh, \
             patch('web.services.analysis.analyze_stock',
                   side_effect=AssertionError('GT cannot use the live analyzer')) as live, \
             patch('web.services.gt_replay.analyze_frozen_sample', return_value=result) as frozen:
            manager = AnalysisTaskManager(self.database, self.charts, self.csv,
                                          fundamentals=refresh)
            batch = manager.submit([stock['id']], with_fundamentals=True, start_worker=False)
            manager.run_task(batch['task_ids'][0])
        refresh.assert_not_called()
        live.assert_not_called()
        frozen.assert_called_once()
        self.assertEqual(frozen.call_args.args[0]['id'], stock['id'])
        with sqlite3.connect(self.database) as conn:
            task_state = conn.execute('SELECT state,error_message FROM analysis_tasks WHERE id=?',
                                      (batch['task_ids'][0],)).fetchone()
            current = conn.execute('SELECT status,kline_end_time,score_card_json FROM stocks WHERE id=?',
                                   (stock['id'],)).fetchone()
        self.assertEqual(task_state, ('completed', None))
        self.assertEqual(current[:2], ('completed', stock['kline_end_time']))
        self.assertEqual(json.loads(current[2])['input_evidence'], original_card['input_evidence'])
        self.assertEqual(self.labels(), self.original_labels)
        self.assertEqual(self.client.get('/api/stocks/' + stock['id']).status_code, 200)

    def test_schema_migration_marks_only_history_and_is_idempotent(self):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.execute('CREATE TABLE stocks(id TEXT PRIMARY KEY,symbol TEXT,end_date TEXT,created_at TEXT)')
        conn.executemany('INSERT INTO stocks VALUES (?,?,?,?)', [
            ('history', 'EFOR', '2026-10-01', '2026-10-01'),
            ('instrument', 'IRDM', None, '2026-10-01')])
        gt_samples.migrate(conn)
        first = [tuple(row) for row in conn.execute('SELECT id,is_gt_sample,sample_purpose FROM stocks ORDER BY id')]
        gt_samples.migrate(conn)
        self.assertEqual([tuple(row) for row in conn.execute('SELECT id,is_gt_sample,sample_purpose FROM stocks ORDER BY id')], first)
        self.assertEqual(first, [('history', 1, 'entry'), ('instrument', 0, 'entry')])
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM gt_teacher_materials').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
