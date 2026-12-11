"""Manifest prose cannot qualify teacher direction, cutoff, mode or input."""
import copy
import importlib.util
import json
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from core.types import ScoreCard
from scripts import replay_gt_calibration as replay
from tests import test_gt_context_guards as guards
from web.services.gt_context import digest
from web.services.gt_replay import frozen_frame


class CalibrationScopeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = guards.ContextGuardsTests('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        with sqlite3.connect(self.fixture.db) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("UPDATE labels SET verdict='不做' WHERE stock_id='teacher'")
            label=dict(conn.execute("SELECT * FROM labels WHERE stock_id='teacher'").fetchone())
        self.frame, self.input = frozen_frame(self.fixture.stock, self.fixture.db)
        self.csv = self.root/'bars.csv'
        self.frame.to_csv(self.csv)
        self.row = dict(case_id='C001', symbol='TEST', market='us', kind='entry',
            cutoff='2026-10-01T10:30:00-04:00', direction='long', entry_mode='standard',
            comparison_status='synthetic', comparison_eligibility='closed_bar_target',
            expected_action='no_entry', data=dict(path=str(self.csv), sha256=replay.sha(self.csv),
                period='1h', timezone='America/New_York', time_label='end'),
            gt_context_binding=dict(stock_id='teacher',case_id='C001',
                review_sha256=digest(self.fixture.review),label_sha256=digest(label),input_sha256=self.input['sha256']))

    def manifest(self, row):
        path = self.root/'input.json'
        path.write_text(json.dumps(dict(schema='cn-us-gt-replay-input-v1',scope='cn-us',id='synthetic',
            source_package_sha256='0'*64,summary='synthetic only',cases=[row])))
        return path

    def test_claiming_closed_bar_without_binding_cannot_compare_teacher(self):
        row = copy.deepcopy(self.row);row.pop('gt_context_binding')
        with patch('web.database.get_connection', side_effect=AssertionError('unbound need not read DB')):
            result = replay.compare(row, ScoreCard(position_size='1R'), self.frame)
        self.assertIn('诊断展示', result['status'])
        self.assertFalse(result['qualification']['source_context_verified'])
        self.assertFalse(result['qualification']['formal_teacher_agreement_allowed'])

    def test_bound_source_is_diagnostic_only_and_uses_same_frame(self):
        result = replay.compare(self.row, ScoreCard(position_size='不做'), self.frame, db_path=self.fixture.db)
        self.assertTrue(result['qualification']['source_context_verified'], result)
        self.assertFalse(result['qualification']['formal_teacher_agreement_allowed'])
        self.assertIn('不入场动作同向', result['status'])
        actual = replay.load_input(self.row)
        self.assertEqual(len(actual),len(self.frame))

    def test_wrong_clock_case_direction_action_or_revision_cannot_compare(self):
        changes = [dict(symbol='OTHER'),dict(market='cn'),dict(direction='short'),
                   dict(entry_mode='experience'),dict(cutoff='2026-10-02T10:30:00-04:00'),
                   dict(expected_action='allow_half_r')]
        for change in changes:
            row = copy.deepcopy(self.row);row.update(change)
            with self.subTest(change=change):
                q = replay.comparison_context(row,self.frame,self.fixture.db)
                self.assertFalse(q['source_context_verified'],q)
        for key in ('case_id','review_sha256','label_sha256','input_sha256'):
            row=copy.deepcopy(self.row);row['gt_context_binding'][key]='wrong'
            with self.subTest(key=key):
                self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])

    def test_free_text_conditional_judgment_is_not_forced_into_binary_action(self):
        for verdict in ('先放：尾部向上冲、筹码优势不足且TY只有三根',
                        '条件没出来所以不做；若当根到预定力度位置才考虑'):
            with sqlite3.connect(self.fixture.db) as conn:
                conn.row_factory=sqlite3.Row
                conn.execute("UPDATE labels SET verdict=? WHERE stock_id='teacher'",(verdict,))
                label=dict(conn.execute("SELECT * FROM labels WHERE stock_id='teacher'").fetchone())
            row=copy.deepcopy(self.row);row['gt_context_binding']['label_sha256']=digest(label)
            q=replay.comparison_context(row,self.frame,self.fixture.db)
            self.assertFalse(q['source_context_verified'])
            self.assertIn('动作支持尚未确定',q['reason'])

    def action_review(self, scenario='actual_not_triggered_long_plan'):
        review=copy.deepcopy(self.fixture.review)
        review.update(scenario=scenario,source_time_facts=dict(
            scenario=scenario,expected_action='no_entry',cutoff=review['teacher_decision_time']))
        with sqlite3.connect(self.fixture.db) as conn:
            conn.row_factory=sqlite3.Row
            conn.execute("UPDATE labels SET verdict='条件没出来所以不做；若当根到预定力度位置才考虑' WHERE stock_id='teacher'")
            label=dict(conn.execute("SELECT * FROM labels WHERE stock_id='teacher'").fetchone())
        action=dict(schema='gt-observed-teacher-action-v1',action='no_entry',
                    scope='observed_at_bound_closed_bar',scenario=scenario,
                    cutoff=review['teacher_decision_time'],case_id='C001',verdict_text=label['verdict'])
        audit=self.root/'action-audit.json';audit.write_text(json.dumps(dict(
            stock_id=review['stock_id'],symbol=review['symbol'],
            teacher_action_review=action,evidence=review['decision_evidence'])))
        review.update(teacher_action_review=action,source_audit=self.fixture.ref(audit,'audit_review'))
        self.fixture.save(review)
        row=copy.deepcopy(self.row)
        row['gt_context_binding'].update(review_sha256=digest(review),label_sha256=digest(label))
        return row,review

    def test_pinned_actual_rejection_separates_future_permission_without_text_rewrite(self):
        for scenario in ('actual_rejected_long_breakout','actual_not_triggered_long_plan'):
            row,review=self.action_review(scenario)
            q=replay.comparison_context(row,self.frame,self.fixture.db)
            self.assertTrue(q['source_context_verified'],q)
            self.assertEqual(q['expected_action'],'no_entry')
            self.assertEqual(q['action_basis']['scope'],'observed_at_bound_closed_bar')
            self.assertFalse(q['action_basis']['text_keyword_inference'])
            self.assertFalse(q['formal_teacher_agreement_allowed'])
            with sqlite3.connect(self.fixture.db) as conn:
                self.assertEqual(conn.execute("SELECT verdict FROM labels WHERE stock_id='teacher'").fetchone()[0],
                                 '条件没出来所以不做；若当根到预定力度位置才考虑')

    def test_future_or_wrong_candle_action_cannot_grant_current_rejection(self):
        bad_facts=[{'scenario':'future_plan'}, {'cutoff':'2026-10-02T10:30:00-04:00'},
                   {'expected_action':'allow_entry'}, {'cutoff':None}]
        for change in bad_facts:
            row,review=self.action_review();review['source_time_facts'].update(change)
            self.fixture.save(review);row['gt_context_binding']['review_sha256']=digest(review)
            q=replay.comparison_context(row,self.frame,self.fixture.db)
            self.assertFalse(q['source_context_verified'],q)
            self.assertIn('结构化动作',q['reason'])

    def test_action_review_cannot_override_conflicting_current_label_or_manifest(self):
        row,review=self.action_review();row['expected_action']='allow_entry'
        self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])
        row.pop('expected_action')
        for verdict in ('可做','这笔可以做，补充条件另核'):
            with sqlite3.connect(self.fixture.db) as conn:
                conn.row_factory=sqlite3.Row
                conn.execute("UPDATE labels SET verdict=? WHERE stock_id='teacher'",(verdict,))
                label=dict(conn.execute("SELECT * FROM labels WHERE stock_id='teacher'").fetchone())
            row['gt_context_binding']['label_sha256']=digest(label)
            q=replay.comparison_context(row,self.frame,self.fixture.db)
            self.assertFalse(q['source_context_verified'])
            self.assertIn('原文',q['reason'])

    def test_action_audit_tampering_or_other_stock_is_not_source_support(self):
        row,review=self.action_review();path=Path(review['source_audit']['path'])
        original=json.loads(path.read_text());path.write_text('{}')
        self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])
        for change in ({'stock_id':'other'}, {'evidence':[]}):
            changed={**original,**change};path.write_text(json.dumps(changed))
            review['source_audit']=self.fixture.ref(path,'audit_review');self.fixture.save(review)
            row['gt_context_binding']['review_sha256']=digest(review)
            self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])

    def test_matching_cutoff_does_not_hide_future_or_changed_ohlcv(self):
        bad=self.frame.copy();bad.iloc[0,bad.columns.get_loc('High')]=99
        extra=self.frame.copy();extra.index=extra.index+pd.Timedelta(hours=1)
        extra=pd.concat([self.frame,extra])
        for frame in (bad,extra,self.frame.iloc[0:0]):
            self.assertFalse(replay.comparison_context(self.row,frame,self.fixture.db)['source_context_verified'])

    def test_source_price_or_intrabar_or_mode_gap_remains_blocked(self):
        for change in ({'source_price_basis_status':'mismatch'}, {'entry_state':'intrabar'},
                       {'teacher_entry_mode':'experience'}, {'time_status':'pending'}):
            review=copy.deepcopy(self.fixture.review);review.update(change);self.fixture.save(review)
            row=copy.deepcopy(self.row);row['gt_context_binding']['review_sha256']=digest(review)
            with self.subTest(change=change):
                self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])

    def test_user_reference_never_enters_teacher_comparison(self):
        review=dict(schema='gt-context-review-v1',stock_id='user',symbol='USER',market='us',origin='user_reference')
        self.fixture.save(review);row=copy.deepcopy(self.row)
        row['gt_context_binding'].update(stock_id='user',review_sha256=digest(review))
        self.assertFalse(replay.comparison_context(row,self.frame,self.fixture.db)['source_context_verified'])

    def test_entry_direction_and_mode_required_before_any_output_or_engine(self):
        changes=[{'direction':None},{'direction':'short'},{'direction':'auto'},
                 {'entry_mode':None},{'entry_mode':'experience'},{'kind':'diagnostic_15m'}]
        for number,change in enumerate(changes):
            row=copy.deepcopy(self.row);row.update(change);out=self.root/f'rejected{number}'
            with self.subTest(change=change), patch.object(replay,'run_full_analysis') as engine, \
                 patch.object(replay,'load_input') as load:
                with self.assertRaises(ValueError):replay.replay(self.manifest(row),out)
                engine.assert_not_called();load.assert_not_called()
                self.assertFalse(out.exists())

    def test_holding_hourly_input_cannot_prove_intrahour_sequence(self):
        row=copy.deepcopy(self.row);row['kind']='holding'
        with self.assertRaisesRegex(ValueError,'15分钟'):replay.load_input(row)

    def test_cleaning_missing_bars_or_infinite_numbers_is_not_frozen_evidence(self):
        for value in (float('nan'),float('inf')):
            frame=pd.concat([self.frame,self.frame])
            frame.index=pd.to_datetime(['2026-10-01 09:30','2026-10-01 10:30'])
            frame.iloc[0,frame.columns.get_loc('Volume')]=value
            frame.to_csv(self.csv);row=copy.deepcopy(self.row);row['data']['sha256']=replay.sha(self.csv)
            with self.subTest(value=value),self.assertRaises(ValueError):replay.load_input(row)

    def test_bar_limit_cannot_silently_drop_early_context(self):
        for bars in (-1,0,True,'300'):
            row=copy.deepcopy(self.row);row['bars']=bars
            with self.subTest(bars=bars),self.assertRaisesRegex(ValueError,'正整数'):replay.load_input(row)

    def test_explicit_exploratory_long_run_is_not_teacher_accuracy(self):
        row=copy.deepcopy(self.row);row.pop('gt_context_binding')
        row['comparison_eligibility']='exploratory'
        def render(frame,card,path,*args,**kwargs):path.write_bytes(b'fixture-chart')
        with patch.object(replay,'run_full_analysis',return_value=ScoreCard(position_size='不做')) as engine, \
             patch.object(replay,'render',side_effect=render):
            result=replay.replay(self.manifest(row),self.root/'diagnostic')
        self.assertEqual(engine.call_args.kwargs['direction'],'long')
        self.assertEqual(set(engine.call_args.args[0].columns),{'Open','High','Low','Close','Volume'})
        self.assertFalse(result['formal_teacher_accuracy_claimed'])
        self.assertFalse(result['cases'][0]['comparison']['qualification']['source_context_verified'])

    def test_invalid_bound_teacher_cases_stop_before_engine_and_renderer(self):
        changes=[{'direction':'short'}, {'direction':'unknown','direction_status':'pending'},
                 {'teacher_entry_mode':'experience'}, {'entry_state':'intrabar'},
                 {'time_status':'pending'}, {'review_status':'source_identity_misattribution'},
                 {'source_price_basis_status':'mismatch'}, {'period':'30m'}]
        for number,change in enumerate(changes):
            review=copy.deepcopy(self.fixture.review);review.update(change);self.fixture.save(review)
            row=copy.deepcopy(self.row);row['gt_context_binding']['review_sha256']=digest(review)
            out=self.root/f'blocked{number}'
            with self.subTest(change=change),patch.object(replay,'run_full_analysis') as engine, \
                 patch.object(replay,'render') as plot:
                result=replay.replay(self.manifest(row),out,db_path=self.fixture.db)
            engine.assert_not_called();plot.assert_not_called()
            self.assertIsNone(result['cases'][0]['system'])
            self.assertEqual(result['execution_summary']['blocked_before_engine'],1)
            self.assertEqual(result['execution_summary']['rule_engine_calls'],0)
            self.assertEqual(sorted(p.name for p in out.iterdir()),['manifest.json','replay-input.json'])

    def test_unbound_closed_bar_claim_never_scores_before_declaring_unqualified(self):
        row=copy.deepcopy(self.row);row.pop('gt_context_binding')
        with patch.object(replay,'run_full_analysis') as engine,patch.object(replay,'render') as plot:
            result=replay.replay(self.manifest(row),self.root/'unbound')
        engine.assert_not_called();plot.assert_not_called()
        self.assertEqual(result['cases'][0]['execution']['state'],'blocked_before_engine')

    def test_wrong_historical_input_cannot_run_as_bound_teacher_diagnostic(self):
        row=copy.deepcopy(self.row);frame=self.frame.copy()
        frame.iloc[0,frame.columns.get_loc('Close')]=10.6
        frame.to_csv(self.csv);row['data']['sha256']=replay.sha(self.csv)
        with patch.object(replay,'run_full_analysis') as engine,patch.object(replay,'render') as plot:
            result=replay.replay(self.manifest(row),self.root/'wrong-data',db_path=self.fixture.db)
        engine.assert_not_called();plot.assert_not_called()
        self.assertIn('相同冻结输入',result['cases'][0]['comparison']['qualification']['reason'])

    def test_valid_bound_case_scores_exact_frozen_frame_then_rechecks_source(self):
        def render(frame,card,path,*args,**kwargs):path.write_bytes(b'fixture-chart')
        with patch.object(replay,'run_full_analysis',return_value=ScoreCard(position_size='不做')) as engine, \
             patch.object(replay,'render',side_effect=render) as plot:
            result=replay.replay(self.manifest(self.row),self.root/'qualified',db_path=self.fixture.db)
        self.assertEqual(engine.call_count,1);self.assertEqual(plot.call_count,2)
        pd.testing.assert_frame_equal(engine.call_args.args[0],self.frame,check_freq=False)
        self.assertEqual(engine.call_args.kwargs['direction'],'long')
        self.assertTrue(result['cases'][0]['comparison']['qualification']['source_context_verified'])
        self.assertFalse(result['formal_teacher_accuracy_claimed'])

    def test_source_change_during_engine_cannot_publish_mixed_comparison(self):
        def engine(*args,**kwargs):
            changed=copy.deepcopy(self.fixture.review);changed['next_required']='new source review'
            self.fixture.save(changed)
            return ScoreCard(position_size='不做')
        out=self.root/'changed-during-analysis'
        with patch.object(replay,'run_full_analysis',side_effect=engine) as called, \
             patch.object(replay,'render') as plot:
            with self.assertRaisesRegex(ValueError,'评分期间'):
                replay.replay(self.manifest(self.row),out,db_path=self.fixture.db)
        self.assertEqual(called.call_count,1);plot.assert_not_called()
        self.assertFalse((out/'manifest.json').exists())

    def test_holding_chronology_never_claims_teacher_agreement_or_entry(self):
        row=copy.deepcopy(self.row);row.update(kind='holding');row['data']['period']='15m'
        frame=pd.DataFrame(dict(Open=[10.],High=[11.],Low=[9.],Close=[10.5],Volume=[100.]),
                           index=pd.to_datetime(['2026-10-01 10:15']))
        def render(frame,card,path,*args,**kwargs):path.write_bytes(b'fixture-chart')
        with patch.object(replay,'load_input',return_value=frame), \
             patch.object(replay,'run_full_analysis') as engine,patch.object(replay,'render',side_effect=render):
            result=replay.replay(self.manifest(row),self.root/'holding')
        engine.assert_not_called();case=result['cases'][0]
        self.assertFalse(case['comparison']['qualification']['formal_teacher_agreement_allowed'])
        self.assertIn('次序未知',case['system']['decision_reason'])
        self.assertEqual(case['system']['grades'],{})

    def test_old_csv_regression_cannot_fetch_or_compare_user_labels(self):
        path=Path(__file__).with_name('test_regression.py')
        spec=importlib.util.spec_from_file_location('old_csv_regression',path)
        old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
        with patch('core.fetch_kline',side_effect=AssertionError('must not fetch')):
            with self.assertRaisesRegex(ValueError,'旧CSV'):old.main()
            with self.assertRaisesRegex(ValueError,'旧CSV'):old.run_analysis('TEST','2026-10-02')


if __name__ == '__main__':unittest.main(verbosity=2)
