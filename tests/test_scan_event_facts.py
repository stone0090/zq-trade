"""Independent arithmetic fixtures; not teacher labels, blinded data or model tests."""
import unittest,copy,json
from web.services.scan_event_facts import diagnose

def source():
    bars=[{'bar_id':'a','source_time':'2026-01-01T10:00:00+00:00','open':9,'high':9.2,'low':8.8,'close':9,'volume':100},
          {'bar_id':'b','source_time':'2026-01-02T10:00:00+00:00','open':12,'high':13,'low':11.7,'close':12.8,'volume':300},
          {'bar_id':'c','source_time':'2026-01-02T11:00:00+00:00','open':12.8,'high':13.2,'low':12.6,'close':13,'volume':200}]
    return {'bars':bars,'timezone':'UTC','bar_cutoff':bars[-1]['source_time'],'evaluation_cutoff':bars[-1]['source_time'],'source_input_sha256':'a'*64,'image_sha256':'b'*64}
def proposal(kind='startup',a='b',b='b',level=None,branch='key_level_breakout'):
    return {'source_input_sha256':'a'*64,'image_sha256':'b'*64,'candidates':[{'mode':'intent','direction':'long','branch':branch,'key_level':[10,11] if level is None else level,'visual_reason':'raw candidate narrative, not accepted fact','unknowns':['quality unknown'],'events':[{'kind':kind,'start_bar_id':a,'end_bar_id':b,'status':'candidate','visual_reason':'unverified raw observation','rule_ref':None}]}]}
def first(out):return out['candidates'][0]['events'][0]
def bar(out):return first(out)['facts']['per_bar'][0]
def reflect(s,p,center=30):
    result=copy.deepcopy(s);other=copy.deepcopy(p)
    for row in result['bars']:
        o,h,l,c=[row[k] for k in ('open','high','low','close')]
        row.update(open=center-o,high=center-l,low=center-h,close=center-c)
    c=other['candidates'][0];lo,hi=c['key_level'];c['key_level']=[center-hi,center-lo];c['direction']='short'
    return result,other
class Tests(unittest.TestCase):
    def test_gap_crosses_level_but_single_body_does_not(self):
        out=diagnose(source(),proposal());f=bar(out)
        self.assertAlmostEqual(f['opening_gap_amount'],3)
        self.assertTrue(f['previous_close_at_or_below_lower_and_open_above_upper'])
        self.assertFalse(f['body_crosses_entire_level_up']);self.assertTrue(f['entire_candle_above_level']);self.assertFalse(f['candle_touches_level'])
        self.assertTrue(f['full_candle_range_gap_up']);self.assertTrue(f['source_local_date_changed'])
    def test_actual_single_body_crossing_without_opening_gap(self):
        s=source();s['bars'][1].update(open=9,low=8.9,close=12)
        f=bar(diagnose(s,proposal()));self.assertEqual(f['opening_gap_amount'],0)
        self.assertTrue(f['body_crosses_entire_level_up']);self.assertFalse(f['opening_gap_exits_level_up'])
        self.assertTrue(f['body_touches_level'])
    def test_mirrored_gap_and_body_crossing_are_directionally_symmetric(self):
        for crossing in (False,True):
            s=source();p=proposal()
            if crossing:s['bars'][1].update(open=9,low=8.9,close=12)
            reflected,other=reflect(s,p);a=bar(diagnose(s,p));b=bar(diagnose(reflected,other))
            self.assertEqual(a['body_crosses_entire_level_up'],b['body_crosses_entire_level_down'])
            self.assertEqual(a['opening_gap_exits_level_up'],b['opening_gap_exits_level_down'])
            self.assertAlmostEqual(a['close_directional_margin'],b['close_directional_margin'])
            self.assertAlmostEqual(a['opening_gap_amount'],-b['opening_gap_amount'])
    def test_wick_touch_and_point_endpoint_are_not_strict_body_crossing(self):
        s=source();s['bars'][1].update(open=9,low=8.8,close=9.5)
        f=bar(diagnose(s,proposal()));self.assertTrue(f['candle_touches_level']);self.assertFalse(f['body_touches_level']);self.assertFalse(f['body_crosses_entire_level_up'])
        s['bars'][1].update(open=10,close=12);p=proposal(level=[10,10]);f=bar(diagnose(s,p))
        self.assertTrue(f['body_touches_level']);self.assertFalse(f['body_crosses_entire_level_up'])
    def test_illegal_event_kind_and_unknown_branch_do_not_block_facts(self):
        for branch in ('key_level_breakout','unsupported_branch'):
            out=diagnose(source(),proposal(kind='return',branch=branch));self.assertIsNotNone(first(out)['facts'])
            self.assertFalse(first(out)['facts']['any_bar_touches_selected_level'])
        self.assertIsNone(first(out)['branch_accepts_kind'])
    def test_invalid_event_does_not_suppress_later_valid_event(self):
        p=proposal(a='not-present');p['candidates'][0]['events'].append(proposal()['candidates'][0]['events'][0])
        result=diagnose(source(),p)['candidates'][0]['events'];self.assertFalse(result[0]['index_valid']);self.assertIsNone(result[0]['facts']);self.assertIsNotNone(result[1]['facts'])
    def test_reverse_null_or_duplicate_indices_are_not_repaired(self):
        for p in (proposal(a='c',b='a'),proposal(a=None),proposal(a='missing')):
            self.assertIsNone(first(diagnose(source(),p))['facts'])
        s=source();s['bars'][2]['bar_id']='b';self.assertFalse(first(diagnose(s,proposal()))['index_valid'])
    def test_observation_cutoff_and_bar_close_are_separate_from_index_validity(self):
        s=source();s['bar_cutoff']=s['bars'][0]['source_time'];e=first(diagnose(s,proposal()))
        self.assertTrue(e['index_valid']);self.assertFalse(e['as_of_usable']);self.assertIsNotNone(e['facts'])
        s=source();s['bars'][1]['bar_close']='2026-01-02T12:00:00+00:00';e=first(diagnose(s,proposal()))
        self.assertFalse(e['as_of_usable']);self.assertTrue(e['facts']['per_bar'][0]['after_bar_cutoff'])
        s=source();s['evaluation_cutoff']='invalid timestamp';self.assertIsNone(first(diagnose(s,proposal()))['as_of_usable'])
        s=source();s['evaluation_cutoff']=s['bars'][0]['source_time'];self.assertFalse(first(diagnose(s,proposal()))['as_of_usable'])
    def test_equivalent_timezone_instants_and_naive_timezone_qualification(self):
        s=source();s['bar_cutoff']='2026-01-02 19:00:00';s['timezone']='Asia/Shanghai'
        self.assertTrue(first(diagnose(s,proposal(a='c',b='c')))['as_of_usable'])
        s.pop('timezone');self.assertIsNone(first(diagnose(s,proposal()))['as_of_usable'])
    def test_relative_volume_uses_previous_window_and_ties_not_teacher_threshold(self):
        s=source();f=bar(diagnose(s,proposal(),volume_window=1));self.assertEqual(f['volume_prior_mean'],100);self.assertEqual(f['volume_ratio_to_prior_mean'],3)
        s['bars'][2]['volume']=300;p=proposal(a='b',b='c');facts=first(diagnose(s,p))['facts'];self.assertEqual(facts['max_volume_bar_ids'],['b','c'])
        s['bars'][0]['volume']=0;self.assertIsNone(bar(diagnose(s,proposal(),volume_window=1))['volume_ratio_to_prior_mean'])
    def test_selected_level_unknown_and_numeric_strings_not_coerced(self):
        p=proposal();p['candidates'][0]['key_level']=None;f=bar(diagnose(source(),p));self.assertIsNone(f['candle_touches_level']);self.assertEqual(f['opening_gap_amount'],3)
        p['candidates'][0]['key_level']=['10','11'];out=diagnose(source(),p);self.assertIn('invalid_selected_key_level_not_repaired',out['candidates'][0]['issues'])
    def test_unknown_declared_status_preserved_even_when_numeric_range_known(self):
        s=source();p=proposal();p['candidates'][0]['events'][0]['status']='unknown';before=copy.deepcopy((s,p));out=diagnose(s,p)
        self.assertEqual((s,p),before);self.assertEqual(first(out)['event_as_proposed']['status'],'unknown');self.assertIsNotNone(first(out)['facts'])
        self.assertEqual(out['semantic_decision'],'UNKNOWN');self.assertFalse(out['quality_verified']);self.assertFalse(out['notification_eligible']);self.assertEqual(out['model_calls'],0)
    def test_invalid_numeric_row_and_missing_source_binding_do_not_look_verified(self):
        s=source();s['bars'][1]['open']='12';out=diagnose(s,proposal());self.assertIsNone(first(out)['facts'])
        s=source();s.pop('source_input_sha256');p=proposal();p.pop('source_input_sha256');self.assertFalse(diagnose(s,p)['source_binding_matches'])
    def test_zero_previous_close_and_extreme_numbers_emit_finite_JSON(self):
        s=source();s['bars'][0].update(open=0,close=0,low=-1,high=1);out=diagnose(s,proposal());self.assertIsNone(bar(out)['opening_gap_percent']);json.dumps(out,allow_nan=False)
        s['bars'][0].update(open=-1e308,close=-1e308,low=-1e308,high=-1e308);s['bars'][1].update(open=1e308,close=1e308,low=1e308,high=1e308);out=diagnose(s,proposal());json.dumps(out,allow_nan=False)

    def test_missing_or_invalid_internal_identity_is_explicit_and_other_events_survive(self):
        for ident in (None,7,''):
            s=source()
            if ident is None:s['bars'][1].pop('bar_id')
            else:s['bars'][1]['bar_id']=ident
            p=proposal(a='a',b='c');p['candidates'][0]['events'].append(proposal(a='c',b='c')['candidates'][0]['events'][0])
            raw=copy.deepcopy((s,p));out=diagnose(s,p);events=out['candidates'][0]['events']
            self.assertFalse(events[0]['index_valid']);self.assertEqual(events[0]['invalid_identity_indices'],[1]);self.assertIsNone(events[0]['facts'])
            self.assertTrue(events[1]['index_valid']);self.assertIsNotNone(events[1]['facts'])
            previous=events[1]['facts']['per_bar'][0];self.assertFalse(previous['previous_bar_identity_valid']);self.assertIsNone(previous['previous_supplied_bar_id'])
            self.assertEqual((s,p),raw);self.assertEqual(out['semantic_decision'],'UNKNOWN')
