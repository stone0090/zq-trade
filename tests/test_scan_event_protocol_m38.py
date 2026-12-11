"""Strict frozen contracts + explicit-role projection tests; zero actual generation."""
import copy,json,unittest
from web.services.scan_event_protocol_m38 import Proposal,parse,evaluate,all_source_facts,PublicInput
from test_scan_event_facts import source
from web.services.intent_research import digest

def fixture():
    public=source();public['public_bundle_sha256']='c'*64
    for i,b in enumerate(public['bars']):b['bar_id']='b'+str(i)
    e={'role':'background','kind':'return','start_bar_id':'b1','end_bar_id':'b1','status':'candidate','visual_reason':'unverified local hypothesis','rule_ref':None,'claimed_facts':{'range_low':11.7,'range_high':13.,'touches_selected_key_level':False,'any_body_crosses_selected_key_level_in_direction':False,'first_bar_opening_gap_amount':3.,'any_opening_gap_exits_selected_key_level_in_direction':True}}
    p={'version':'chart-event-proposal-m38-v1','source_input_sha256':'a'*64,'image_sha256':'b'*64,'public_bundle_sha256':'c'*64,'chart_observation':'engineering observation','candidates':[{'mode':'intent','direction':'long','branch':'key_level_breakout','key_level':[10.,11.],'visual_reason':'not qualified','events':[e],'unknowns':['missing chain']}],'missing_evidence':['teacher quality unknown']}
    return public,p
class Tests(unittest.TestCase):
    def test_explicit_background_still_diagnosed_and_not_passed_as_chain(self):
        public,p=fixture();before=copy.deepcopy(p);result=evaluate(public,p)
        self.assertIsNotNone(result['facts_all_events']['candidates'][0]['events'][0]['facts'])
        self.assertEqual(result['explicit_branch_projections'][0]['background_event_indices'],[0]);self.assertEqual(result['explicit_branch_projections'][0]['geometry']['code_validation'],'unknown')
        self.assertEqual(p,before);self.assertEqual(result['semantic_decision'],'UNKNOWN');self.assertFalse(result['notification_eligible'])
    def test_illegal_event_labeled_branch_is_not_silently_reassigned(self):
        public,p=fixture();p['candidates'][0]['events'][0]['role']='branch';result=evaluate(public,p)
        self.assertEqual(result['explicit_branch_projections'][0]['original_branch_event_indices'],[0]);self.assertEqual(result['explicit_branch_projections'][0]['geometry']['code_validation'],'not_met')
        self.assertEqual(p['candidates'][0]['events'][0]['role'],'branch')
    def test_numeric_and_bool_contradictions_reported_without_fixing_original(self):
        public,p=fixture();p['candidates'][0]['events'][0]['claimed_facts'].update(range_low=9.,touches_selected_key_level=True,any_body_crosses_selected_key_level_in_direction=True)
        result=evaluate(public,p);checks=result['structured_claim_checks'][0]['checks'];self.assertEqual(sum(x['state']=='inconsistent' for x in checks),3)
        self.assertEqual(p['candidates'][0]['events'][0]['claimed_facts']['range_low'],9.)
    def test_unknown_claim_or_unknown_actual_not_counted_as_pass(self):
        public,p=fixture();p['candidates'][0]['key_level']=None;p['candidates'][0]['events'][0]['claimed_facts']['range_low']=None
        states=[x['state'] for x in evaluate(public,p)['structured_claim_checks'][0]['checks']]
        self.assertIn('not_claimed',states);self.assertIn('unknown_actual',states)
    def test_strict_schema_unknown_rule_wrong_sha_and_missing_role_rejected(self):
        public,p=fixture()
        for mutate in (lambda p:p.update(public_bundle_sha256='d'*64),lambda p:p['candidates'][0]['events'][0].pop('role'),lambda p:p['candidates'][0]['events'][0].update(rule_ref='invented'),lambda p:p['candidates'][0]['events'][0]['claimed_facts'].update(range_low='11.7')):
            value=copy.deepcopy(p);mutate(value)
            with self.assertRaises(ValueError):parse(json.dumps(value),public,output_schema=Proposal.model_json_schema(),rule_refs={})
        self.assertEqual(parse(json.dumps(p),public,output_schema=Proposal.model_json_schema(),rule_refs={}),p)
    def test_length_like_truncation_fences_and_duplicate_fields_not_repaired(self):
        public,p=fixture();raw=json.dumps(p)
        for text in (raw[:-5],'```json\n'+raw+'\n```','{"version":"a","version":"b"}'):
            with self.assertRaises(ValueError):parse(text,public,output_schema=Proposal.model_json_schema(),rule_refs={})
    def test_uniform_facts_cover_every_bar_with_no_selected_events_or_key_level(self):
        public,_=fixture();result=all_source_facts(public);self.assertEqual(len(result['rows']),len(public['bars']));self.assertIsNone(result['selected_level'])
        self.assertEqual([r[0] for r in result['rows']],[b['bar_id'] for b in public['bars']]);self.assertEqual(result['rows'][1][2],3.)
    def test_unavailable_ref_is_not_clamped_even_for_background(self):
        public,p=fixture();p['candidates'][0]['events'][0]['start_bar_id']='bad';result=evaluate(public,p)
        self.assertFalse(result['facts_all_events']['candidates'][0]['events'][0]['index_valid']);self.assertEqual(result['structured_claim_checks'][0]['checks'][0]['state'],'unknown_actual')

    def test_declared_cutoff_and_instrument_are_preserved_without_trim_or_guess(self):
        public,p=fixture();public['instrument_type']='future';p['candidates'][0]['events'][0]['role']='branch';public['bar_cutoff']=public['bars'][0]['source_time']
        result=evaluate(public,p);item=result['explicit_branch_projections'][0]
        self.assertEqual(item['geometry_input']['instrument_type'],'future');self.assertEqual(item['geometry_input']['cutoff'],public['bar_cutoff'])
        self.assertFalse(item['selected_events_as_of_usable']);self.assertFalse(item['geometry_usable_for_supplied_cutoff'])
        self.assertEqual(item['geometry_input']['bars'],public['bars']);self.assertFalse(item['source_cutoff_authority']['source_rows_trimmed'])
    def test_evaluation_bound_cannot_be_ignored_when_earlier_than_bar_cutoff(self):
        public,p=fixture();public['evaluation_cutoff']=public['bars'][0]['source_time'];p['candidates'][0]['events'][0]['role']='branch'
        item=evaluate(public,p)['explicit_branch_projections'][0];self.assertEqual(item['geometry_input']['cutoff'],public['evaluation_cutoff']);self.assertFalse(item['geometry_usable_for_supplied_cutoff'])
