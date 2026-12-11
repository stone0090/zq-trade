from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from scripts.audit_gt_library import frozen_check, resolve_review
from scripts.score_gt_regressions import archived_prediction, bound_bars, review, score_target
from web.services.gt_context import digest


class GTRegressionScoringTests(unittest.TestCase):
    def setUp(self):
        self.bars = [{'id': bar, 'time': f'{bar:03}'} for bar in range(500)]

    def test_frozen_cutoff_match_does_not_imply_same_teacher_input(self):
        cutoff = '2026-07-10 14:00:00'
        dataset = {
            'symbol': '600372', 'market': 'cn', 'timezone': 'Asia/Shanghai', 'period': '1h',
            'bar_time_convention': 'exchange_local_bar_end', 'cutoff': cutoff,
            'bars': [{'id': 0, 'time': cutoff, 'Open': 11.34, 'High': 11.87, 'Low': 11.33, 'Close': 11.60}],
        }
        fingerprint = digest(dataset)
        stock = {'symbol': '600372', 'market': 'cn', 'score_card_json': json.dumps({
            'input_evidence': {'dataset': dataset, 'sha256': fingerprint},
        })}
        review = {'teacher_decision_time': '2026-07-10T14:00:00+08:00', 'period': '1h',
                  'input_sha256': fingerprint}
        for confirmed in (False, True):
            with self.subTest(confirmed=confirmed):
                original, _ = frozen_check(stock, review, {}, context_evidence_verified=confirmed)
                self.assertTrue(original['teacher_clock_bound'])
                self.assertEqual(original['same_teacher_input'], confirmed)

    def test_evaluation_cannot_reverse_an_explicit_teacher_grade_or_count(self):
        with TemporaryDirectory() as directory:
            transcript = Path(directory) / 'commentary.txt'
            transcript.write_text('The source explicitly gives a value.', encoding='utf-8')
            reference = {'role': 'teacher_commentary', 'path': str(transcript),
                         'sha256': sha256(transcript.read_bytes()).hexdigest()}
            frozen = [{'sha256': 'frozen', 'same_teacher_input': True, 'valid': True,
                       'cutoff': '2026-01-01 15:00:00', 'rows': 50}]
            label = {'dl_grade': 'B', 'dn_grade': 'B'}
            cases = (('DN', 'grade', 'C', 'B'), ('DL', 'count', 125, 124))
            for dimension, kind, teacher_value, wrong in cases:
                review = {
                    'stock_id': 'sample', 'dimension': dimension, 'claim': 'Source judgment',
                    'label_sha256': digest(label), 'review_sha256': 'review', 'frozen_sha256': 'frozen',
                    'teacher_video_interval_seconds': [1, 5], 'references': [reference],
                    'teacher_answer': {'kind': kind, 'value': teacher_value,
                                       'video_seconds': [2, 3], 'scope': 'The selected segment'},
                    'evaluation_target': {'property': 'scoped_teacher_answer', 'expected': wrong},
                }
                with self.subTest(dimension=dimension):
                    for contradictory in (wrong, True):
                        review['evaluation_target']['expected'] = contradictory
                        with self.assertRaisesRegex(ValueError, '评分目标和老师原判不一致'):
                            resolve_review(review, label, 'review', frozen, True)
                    review['evaluation_target']['expected'] = teacher_value
                    self.assertEqual(resolve_review(review, label, 'review', frozen, True)['status'], '高可信')
                    if kind == 'grade':
                        review.pop('teacher_answer')
                        with self.assertRaisesRegex(ValueError, '缺老师明确评级'):
                            resolve_review(review, label, 'review', frozen, True)

    def test_retrospective_report_cannot_score_a_holdout_target(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / 'db.sqlite'
            label = {'stock_id': 'sample'}
            with sqlite3.connect(database) as db:
                db.execute('CREATE TABLE stocks (id, is_gt_sample, score_card_json)')
                db.execute('CREATE TABLE labels (stock_id)')
                db.execute('CREATE TABLE gt_context_reviews (stock_id, review_json)')
                db.execute('INSERT INTO stocks VALUES (?, 1, ?)', ('sample', '{"input_evidence":{}}'))
                db.execute('INSERT INTO labels VALUES (?)', ('sample',))
                db.execute('INSERT INTO gt_context_reviews VALUES (?, ?)', ('sample', '{}'))
            row = {'stock_id': 'sample', 'label_sha256': digest(label), 'review_sha256': digest({}),
                   'dimensions': {'SF': {'status': '高可信', 'verified_claim': {
                       'evaluation_target': {'property': 'resolved_phase', 'expected': '2nd', 'held_out': True},
                   }}}}
            ledger = root / 'ledger.json'
            ledger.write_text(json.dumps({'rows': [row]}))
            plan = root / 'plan.json'
            plan.write_text(json.dumps({'ledger_sha256': sha256(ledger.read_bytes()).hexdigest(), 'archives': []}))
            with self.assertRaisesRegex(ValueError, 'independent targets cannot be scored'):
                review(database, ledger, plan)

    def test_length_limit_does_not_approve_a_different_short_range(self):
        target = {'property': 'teacher_measured_structure_below_standard_minimum',
                  'required_span': [329, 403], 'expected': True}
        wrong = {'claim': {'main': [362, 401]}}
        correct = {'claim': {'main': [329, 403]}}
        self.assertEqual(score_target('DL', target, wrong, self.bars)['reason'], 'wrong_span')
        self.assertEqual(score_target('DL', target, correct, self.bars)['status'], 'match')

    def test_dl_count_uses_each_teacher_range_instead_of_fixed_coordinates(self):
        for span, count in (([412, 499], 88), ([410, 488], 79), ([355, 444], 90)):
            target = {'property': 'inclusive_bar_count', 'bar_ids': span, 'expected': count}
            prediction = {'claim': {'main': span}, 'facts': {'main': {'count': 125}}}
            with self.subTest(span=span):
                result = score_target('DL', target, prediction, self.bars)
                self.assertEqual((result['status'], result['value']), ('match', count))

    def test_higher_scale_contour_requires_the_teacher_window_and_context(self):
        target = {'property': 'right_upper_location_contour_requirement_met',
                  'required_span': [391, 485], 'expected': False}
        for window, reason in (([485, 486], 'wrong_span'), ([391, 485], 'higher_scale_contour_not_verified')):
            with self.subTest(window=window):
                result = score_target('LK', target, {'claim': {'window': window}}, self.bars[:487])
                self.assertEqual(result['reason'], reason)

    def test_equal_length_and_future_candles_do_not_pass(self):
        target = {'property': 'teacher_selected_entry_consolidation_bars', 'allowed_spans': [[481, 483]], 'expected': 3}
        cases = (([480, 482], 'wrong_span'), ([482, 484], 'invalid_or_post_cutoff_span'))
        for span, reason in cases:
            result = score_target('TY', target, {'claim': {'balance': span}}, self.bars[:484])
            self.assertEqual((result['status'], result['reason']), ('mismatch', reason))

    def test_rejected_platform_answer_is_distinct_from_missing_answer(self):
        target = {'property': 'platform_needs_earlier_reference_in_this_window', 'expected': True}
        prediction = {'claim': None, 'conflict': 'missing earlier platform interval'}
        result = score_target('PT', target, prediction, self.bars)
        self.assertEqual((result['status'], result['reason'], result['value']),
                         ('unresolved', 'prediction_rejected_by_validator', prediction['conflict']))
        self.assertEqual(score_target('PT', target, {}, self.bars)['reason'], 'prediction_missing')

    def test_platform_role_needs_its_own_anchor_and_teacher_scope(self):
        target = {'property': 'lower_platform_with_overshoot_and_later_retests_accepted', 'expected': True}
        consistent = {'reference': [110, 125], 'anchor': 120, 'relation': 'lower_earlier_and_retest'}
        cases = (
            ({**consistent, 'anchor': 401}, 'mismatch', 'anchor_outside_platform_reference'),
            ({**consistent, 'relation': 'current_enough'}, 'mismatch', 'wrong_platform_relation'),
            ({**consistent, 'anchor': None}, 'unresolved', 'platform_reference_or_anchor_missing'),
            (consistent, 'unresolved', 'teacher_platform_precise_scope_not_verified'),
        )
        for claim, status, reason in cases:
            result = score_target('PT', target, {'claim': claim}, self.bars)
            self.assertEqual((result['status'], result['reason']), (status, reason))

    def test_contour_claim_does_not_pass_without_teacher_witness(self):
        target = {'property': 'early_contour_has_steep_moves', 'expected': True, 'required_witnesses': [101]}
        claim = {'window': [90, 350]}
        for span, status, reason in (
            ([203, 240], 'mismatch', 'teacher_contour_witness_outside_prediction'),
            ([90, 120], 'unresolved', 'teacher_span_not_verified'),
        ):
            prediction = {'claim': claim, 'observations': {'early_steep': {'state': 'yes', 'witness': span}}}
            result = score_target('LK', target, prediction, self.bars)
            self.assertEqual((result['status'], result['reason']), (status, reason))
        missing = score_target('LK', target, {'claim': claim}, self.bars)
        self.assertEqual(missing['reason'], 'contour_feature_not_resolved')

    def test_contour_split_is_a_separate_scoped_observation(self):
        target = {'property': 'combined_window_has_material_contour_split', 'expected': True,
                  'required_witnesses': [98, 105, 111]}
        claim = {'window': [70, 200]}
        incorrect = {'claim': claim, 'observations': {'split_contour': {'state': 'no', 'witness': [70, 200]}}}
        self.assertEqual(score_target('LK', target, incorrect, self.bars)['reason'], 'wrong_value')
        wrong_scope = {'claim': claim, 'observations': {'split_contour': {'state': 'yes', 'witness': [106, 200]}}}
        self.assertEqual(score_target('LK', target, wrong_scope, self.bars)['reason'],
                         'teacher_contour_witness_outside_prediction')
        missing = {'claim': claim, 'observations': {'early_steep': {'state': 'yes', 'witness': [70, 200]}}}
        self.assertEqual(score_target('LK', target, missing, self.bars)['reason'], 'contour_feature_not_resolved')

    def test_tail_contour_cannot_pass_with_the_right_words_on_a_later_window(self):
        target = {'property': 'teacher_marks_tail_direct_upswing_as_contour_weakness',
                  'required_witnesses': [291, 295, 299], 'expected': True}
        late = {'claim': {'issues': ['tail_direct_up'], 'window': [295, 299]}}
        score = score_target('LK', target, late, self.bars)
        self.assertEqual(score['status'], 'mismatch')
        self.assertEqual(score['reason'], 'teacher_contour_witness_outside_prediction')
        broad = {'claim': {'issues': ['tail_direct_up'], 'window': [280, 299]}}
        self.assertEqual(score_target('LK', target, broad, self.bars)['status'], 'unresolved')

    def test_grade_needs_explicit_grade_and_allowed_source_scope(self):
        target = {'property': 'teacher_scoped_prelaunch_consolidation_grade', 'expected': 'C',
                  'allowed_spans': [[490, 491], [490, 492]]}
        missing = {'claim': {'balance': [490, 492]}, 'facts': {'balance': {'count': 3}}}
        self.assertEqual(score_target('TY', target, missing, self.bars)['reason'], 'explicit_grade_not_emitted')
        for span in target['allowed_spans']:
            score = score_target('TY', target, {'claim': {'balance': span, 'grade': 'C'}}, self.bars)
            self.assertEqual(score['status'], 'match')
        score = score_target('TY', target, {'claim': {'balance': [489, 491], 'grade': 'C'}}, self.bars)
        self.assertEqual(score['reason'], 'wrong_span')

    def test_correct_grade_on_wrong_candle_role_is_not_a_match(self):
        target = {'property': 'teacher_explicit_momentum_grade_on_second_closed_bar', 'expected': 'C'}
        prediction = {'claim': {'event': 'launch', 'grade': 'C'}, 'facts': {'observed_bar': 487}}
        score = score_target('DN', target, prediction, self.bars[:488])
        self.assertEqual(score['reason'], 'wrong_event_role')

    def test_retest_requires_both_the_teacher_candle_and_the_recovered_reaction(self):
        target = {'property': 'teacher_recognizes_clear_pullback_reaction_on_observed_candle',
                  'bar_ids': [496], 'expected': True}
        bars = self.bars[:497]
        prediction = {'claim': {'retest_role': 'old_structure_reaction'},
                      'facts': {'observed_bar': 496, 'confirmed_retest_reaction_bar': 496}}
        self.assertEqual(score_target('DN', target, prediction, bars)['status'], 'match')
        wrong_teacher = {**target, 'bar_ids': [495]}
        self.assertEqual(score_target('DN', wrong_teacher, prediction, bars)['status'], 'unresolved')
        touch_only = {**prediction, 'facts': {'observed_bar': 496, 'confirmed_retest_reaction_bar': 495}}
        self.assertEqual(score_target('DN', target, touch_only, bars)['status'], 'unresolved')
        claimed_other_motion = {**prediction, 'claim': {'retest_role': 'other_price_motion'}}
        self.assertEqual(score_target('DN', target, claimed_other_motion, bars)['status'], 'mismatch')

    def test_sf_retest_no_touch_requires_teacher_release_band_and_same_cutoff(self):
        bars = [
            {'id': 0, 'High': 3.59, 'Low': 3.50, 'Close': 3.55},
            {'id': 1, 'High': 3.70, 'Low': 3.55, 'Close': 3.65},
            {'id': 2, 'High': 3.72, 'Low': 3.62, 'Close': 3.70},
            {'id': 3, 'High': 3.82, 'Low': 3.66, 'Close': 3.78},
        ]
        target = {'property': 'teacher_required_post_release_retest_and_adjustment_present_at_close',
                  'bar_ids': [3], 'expected': False,
                  'teacher_release_reference': {'bar': 1, 'band': [3.58, 3.59], 'direction': 'long'}}
        claim = {'release_bar': 1, 'reference_bands': [[3.54, 3.56], [3.58, 3.60]],
                 'retest_and_adjustment_present': False}
        facts = {'observed_bar': 3, 'direction': 'long'}
        match = score_target('SF', target, {'claim': claim, 'facts': facts}, bars)
        self.assertEqual((match['status'], match['value']), ('match', False))
        wrong_parent = score_target('SF', target, {'claim': {**claim, 'release_bar': 2}, 'facts': facts}, bars)
        self.assertEqual(wrong_parent['reason'], 'wrong_parent_release_for_retest')
        wrong_band = {**claim, 'reference_bands': [[3.54, 3.56]]}
        self.assertEqual(score_target('SF', target, {'claim': wrong_band, 'facts': facts}, bars)['reason'],
                         'wrong_price_band_for_retest')
        with_touch = [*bars[:3], {**bars[3], 'Low': 3.59}]
        self.assertEqual(score_target('SF', target, {'claim': claim, 'facts': facts}, with_touch)['reason'],
                         'touch_present_adjustment_not_verified')
        self.assertEqual(score_target('SF', target, {'claim': claim, 'facts': facts}, bars[:3])['reason'],
                         'teacher_release_reference_not_bound')

    def test_local_balance_must_match_the_teacher_four_candles_and_exclude_later_move(self):
        target = {'property': 'slightly_ascending_ty_is_full_release', 'bar_ids': [295, 298], 'expected': False}
        bars = self.bars[:300]
        claim = {'terminal_motion': 'local_balance', 'span': [295, 298]}
        facts = {'observed_bar': 299, 'reviewed_last_bar': 298}
        self.assertEqual(score_target('SF', target, {'claim': claim, 'facts': facts}, bars)['status'], 'match')
        leaked_future = {**facts, 'reviewed_last_bar': 299}
        self.assertEqual(score_target('SF', target, {'claim': claim, 'facts': leaked_future}, bars)['reason'],
                         'terminal_motion_uses_wrong_observation_context')
        wrong_span = {**claim, 'span': [296, 299]}
        self.assertEqual(score_target('SF', target, {'claim': wrong_span, 'facts': facts}, bars)['reason'], 'wrong_span')
        wrong_role = {**claim, 'terminal_motion': 'distinct_partial_release'}
        self.assertEqual(score_target('SF', target, {'claim': wrong_role, 'facts': facts}, bars)['reason'],
                         'teacher_terminal_balance_wrongly_split')

    def test_three_candle_gap_requires_teacher_bound_endpoint_and_launch(self):
        target = {'property': 'intervening_bars_between_teacher_consolidation_and_launch', 'expected': 3,
                  'allowed_spans': [[488, 492], [489, 492]], 'observed_launch_bar_id': 496}
        exact = {'claim': {'balance': [489, 492], 'push': 496}}
        wrong = {'claim': {'balance': [488, 491], 'push': 495}}
        self.assertEqual(score_target('TY', target, exact, self.bars)['value'], 3)
        self.assertEqual(score_target('TY', target, wrong, self.bars)['reason'], 'wrong_span')

    def test_locked_input_excludes_future_rows_and_detects_changed_sha(self):
        source = {'bars': self.bars, 'cutoff': '499'}
        prefix = {'bars': self.bars[:484], 'cutoff': '483'}
        claim = {'frozen_sha256': digest(source), 'evaluation_input': {
            'input_sha256': digest(prefix), 'cutoff': '483', 'rows': 484}}
        self.assertEqual(bound_bars({'sha256': digest(source), 'dataset': source}, claim), self.bars[:484])
        claim['evaluation_input']['input_sha256'] = digest(source)
        with self.assertRaisesRegex(ValueError, 'evaluation prefix'):
            bound_bars({'sha256': digest(source), 'dataset': source}, claim)

    def test_archive_checks_cutoff_direction_version_and_terminal_status(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            claim = {'evaluation_input': {'input_sha256': 'locked', 'cutoff': '483'}}
            source = {'version': 'old', 'input_sha256': 'locked', 'packet': {'direction': 'long', 'cutoff': '483'}}
            result = {'origin': 'code', 'ty_review': {'input_sha256': 'locked', 'version': 'old',
                                                'dimensions': {'TY': {'claim': {'balance': [481, 483]}}}}}

            def accept(request, response, direction='long'):
                (root / 'input.json').write_text(json.dumps(request))
                (root / 'result.json').write_text(json.dumps(response))
                return archived_prediction(root, claim, 'TY', direction)

            _, issue, evidence = accept(source, result)
            self.assertIsNone(issue)
            self.assertEqual(evidence['origin'], 'code')
            self.assertEqual(accept(source, result, 'short')[1]['reason'], 'archived_input_does_not_match')
            stale = {**result, 'ty_review': {**result['ty_review'], 'cutoff': '484'}}
            self.assertEqual(accept(source, stale)[1]['reason'], 'archived_input_does_not_match')
            self.assertEqual(accept(source, {**result, 'done': False})[1]['reason'], 'archived_result_failed')
            self.assertEqual(accept({**source, 'version': 'later'}, result)[1]['reason'], 'archived_version_not_bound')

    def test_model_archive_needs_matching_complete_raw_response(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            claim = {'evaluation_input': {'input_sha256': 'locked', 'cutoff': '483'}}
            source = {'version': 'old', 'input_sha256': 'locked', 'packet': {'direction': 'long', 'cutoff': '483'}}
            result = {'done': True, 'finish': 'stop', 'raw_answer': 'answer',
                      'ty_review': {'input_sha256': 'locked', 'version': 'old', 'dimensions': {}}}
            (root / 'input.json').write_text(json.dumps(source))
            (root / 'result.json').write_text(json.dumps(result))

            def read():
                return archived_prediction(root, claim, 'TY', 'long')

            self.assertEqual(read()[1]['reason'], 'archived_raw_response_missing')
            raw = root / 'raw.sse'
            event = b'data: {"choices":[{"index":0,"delta":{"content":"answer"},"finish_reason":"stop"}]}\n\n'
            raw.write_bytes(event)
            self.assertEqual(read()[1]['reason'], 'archived_raw_response_not_verified')
            raw.write_bytes((event + b'data: [DONE]\n\n').replace(b'answer', b'another'))
            self.assertEqual(read()[1]['reason'], 'archived_raw_response_not_verified')
            raw.write_bytes(event + b'data: [DONE]\n\n')
            _, issue, evidence = read()
            self.assertIsNone(issue)
            self.assertEqual(evidence['origin'], 'model')
            self.assertEqual(evidence['raw_response_sha256'], sha256(raw.read_bytes()).hexdigest())

    def test_model_archive_does_not_score_edited_claim_or_observation(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = {'evaluation_input': {'input_sha256': 'locked', 'cutoff': '483'}}
            packet = {'direction': 'long', 'cutoff': '483', 'binding': 'packet', 'observed_bar': 483}
            source = {'version': 'test', 'input_sha256': 'locked', 'packet': packet}
            stated = {'event': 'continuation', 'grade': 'A'}
            answer = json.dumps({'binding': 'packet', 'dimensions': {'DN': stated}})
            event = {'choices': [{'index': 0, 'delta': {'content': answer}, 'finish_reason': 'stop'}]}
            (root / 'input.json').write_text(json.dumps(source))
            (root / 'raw.sse').write_text(f'data: {json.dumps(event)}\n\ndata: [DONE]\n\n')

            def read(prediction):
                assessed = {'input_sha256': 'locked', 'version': 'test', 'dimensions': {'DN': prediction}}
                result = {'done': True, 'finish': 'stop', 'raw_answer': answer, 'ty_review': assessed}
                (root / 'result.json').write_text(json.dumps(result))
                return archived_prediction(root, target, 'DN', 'long')[1]

            self.assertIsNone(read({'claim': stated, 'facts': {'observed_bar': 483}}))
            edited = {'claim': {**stated, 'grade': 'C'}, 'facts': {'observed_bar': 483}}
            self.assertEqual(read(edited)['reason'], 'archived_claim_not_bound_to_raw_response')
            shifted = {'claim': stated, 'facts': {'observed_bar': 482}}
            self.assertEqual(read(shifted)['reason'], 'archived_observation_not_bound_to_request')


if __name__ == '__main__':
    unittest.main()
