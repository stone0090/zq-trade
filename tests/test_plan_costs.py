"""Cost-inclusive sizing and legacy qualification guards; synthetic inputs only."""
import copy,unittest
from test_plan_research import PlanTests
from web.services.plan_research import risk_reference,digest
from web.services.holding_research import Conflict

class CostTests(PlanTests):
 def inputs(self,market='us'):
  d=self.draft(**self.ready_fields());r=d['risk'];r.update(entry=100,initial_stop=99,budget=1000 if market=='cn' else 200,quantity_step=100 if market in ('cn','hk') else 1,price_currency={'cn':'CNY','hk':'HKD','us':'USD'}[market],budget_currency='CNY' if market=='cn' else 'USD')
  r['costs'].update(currency=r['budget_currency'],fixed_amount=10,per_quantity_amount=.1,slippage_price_distance=.1)
  if market=='hk':r.update(fx=.125,fx_source='合成8HKD/USD工程样本，非市场报价',fx_time='2026-10-02T14:00:00Z')
  return d
 def test_cost_unknown_cannot_review_entry_ready(self):
  d=self.draft(**self.ready_fields());del d['risk']['costs'];self.create(**{k:v for k,v in d.items() if k not in ('source_kind','source_record_id')})
  self.assertIsNone(self.s.get(self.pid)['risk_reference']['quantity'])
  with self.assertRaisesRegex(ValueError,'费用与滑点'):self.review('entry_ready')
 def test_explicit_zero_cost_requires_source_and_timestamp(self):
  d=self.draft(**self.ready_fields());self.assertEqual(risk_reference(d)['quantity'],100)
  for key in ('source','as_of','scope','slippage_price_distance'):
   x=copy.deepcopy(d);del x['risk']['costs'][key];self.assertIsNone(risk_reference(x)['quantity'],key)
 def test_three_market_nonzero_cost_budget_and_rounding(self):
  for market,expected in [('cn',800),('hk',800),('us',158)]:
   d=self.inputs(market);r=risk_reference(d);self.assertEqual(r['quantity'],expected)
   self.assertLessEqual(r['estimated_total_risk_in_budget_currency'],d['risk']['budget'])
   self.assertLess(d['risk']['budget']-r['estimated_total_risk_in_budget_currency'],r['unit_risk_in_budget_currency']*d['risk']['quantity_step'])
   self.assertFalse(r['actual_risk_qualified'])
 def test_nonunit_multiplier_slippage_applied_before_FX(self):
  d=self.inputs('hk');d['risk']['multiplier']=10;r=risk_reference(d)
  self.assertAlmostEqual(r['unit_price_risk_in_budget_currency'],1.25);self.assertAlmostEqual(r['unit_cost_in_budget_currency'],.225);self.assertEqual(r['quantity'],100)
 def test_too_small_budget_or_fixed_cost_consumes_budget(self):
  for fixed in (200,201):
   d=self.inputs();d['risk']['costs']['fixed_amount']=fixed;self.assertIsNone(risk_reference(d)['quantity'])
  d=self.inputs('cn');d['risk'].update(entry=100,initial_stop=90);self.assertIsNone(risk_reference(d)['quantity'])
 def test_missing_cost_component_cannot_be_zero_filled(self):
  for key in ('fixed_amount','per_quantity_amount','slippage_price_distance'):
   d=self.inputs();del d['risk']['costs'][key];self.assertIsNone(risk_reference(d)['quantity'])
 def test_invalid_costs_are_not_executable(self):
  for value in (-1,True,float('nan'),float('inf'),'0',None):
   d=self.inputs();d['risk']['costs']['fixed_amount']=value;self.assertIsNone(risk_reference(d)['quantity'])
  for costs in ({},'unknown',None):
   d=self.inputs();d['risk']['costs']=costs;self.assertIsNone(risk_reference(d)['quantity'])
 def test_currency_future_or_one_side_cost_rejected(self):
  for key,value in [('currency','HKD'),('as_of','2099-01-01T00:00:00Z'),('as_of','2026-10-02'),('scope','entry_only'),('state','unknown')]:
   d=self.inputs();d['risk']['costs'][key]=value;self.assertIsNone(risk_reference(d)['quantity'])
 def test_short_and_long_have_same_risk_distance(self):
  d=self.inputs();a=risk_reference(d);d['direction']='short';d['risk']['initial_stop']=101;b=risk_reference(d);self.assertEqual(a['quantity'],b['quantity']);self.assertEqual(a['estimated_total_risk_in_budget_currency'],b['estimated_total_risk_in_budget_currency'])
 def test_cost_revision_cannot_inherit_approval(self):
  self.create(**self.ready_fields());self.review('entry_ready');d=self.draft(**self.ready_fields());d['risk'].pop('costs');self.cmd('revision',**d)
  v=self.s.get(self.pid);self.assertEqual(v['qualification'],'pending');self.assertFalse(v['entry_ready_effective']);self.assertIsNone(v['risk_reference']['quantity'])
 def test_legacy_costless_ready_cannot_resume_or_deliver_entry_check(self):
  # Reproduce a pre-fix saved ledger without rewriting any immutable history:
  # use a temporary legacy function while appending that historical approval.
  from unittest.mock import patch
  d=self.ready_fields();d['risk'].pop('costs');self.create(conditions=[self.condition(purpose='entry_check')],**d)
  with patch('web.services.plan_research.entry_issues',return_value=[]):
   self.review('entry_ready');self.cmd('state',state='watching',reviewer='tester',source='合成旧政策',note='明确旧版成本遗漏历史样本')
  v=self.s.get(self.pid);self.assertEqual(v['qualification'],'entry_ready');self.assertFalse(v['entry_ready_effective'])
  with self.assertRaisesRegex(ValueError,'成本资格'):self.cmd('state',state='watching',reviewer='tester',source='工程',note='不能重开')
  self.quote();self.s.tick();self.assertFalse(self.s.get(self.pid)['deliveries'])
 def test_legacy_review_needs_current_cost_policy_reapproval(self):
  from unittest.mock import patch
  self.create(conditions=[self.condition(purpose='entry_check')],**self.ready_fields())
  with patch('web.services.plan_research.RISK_POLICY','explicit_legacy_policy'):
   self.review('entry_ready');self.cmd('state',state='watching',reviewer='tester',source='工程旧政策',note='旧政策历史资格')
  self.assertFalse(self.s.get(self.pid)['entry_ready_effective']);self.quote();self.s.tick();self.assertFalse(self.s.get(self.pid)['deliveries'])
  self.review('entry_ready');self.assertTrue(self.s.get(self.pid)['entry_ready_effective'])
 def test_costless_watch_is_allowed_without_entry_claim(self):
  d=self.ready_fields();d['risk'].pop('costs');self.create(conditions=[self.condition()],**d);self.activate();self.quote();self.s.tick();v=self.s.get(self.pid);self.assertEqual(v['qualification'],'watch_only');self.assertFalse(v['entry_ready_effective']);self.assertEqual(len(v['deliveries']),1)
 def test_over_budget_actual_position_record_still_allowed(self):
  lid=self.h.command('actual-over-budget','lot',{'symbol':'TEST','market':'us','direction':'long','style':'trend','currency':'USD','entry':100,'initial_stop':90,'quantity':30,'entry_time':'2026-10-02T13:30:00Z','source':'明确工程实际填报模拟，超200USD预算留审计'})['lot_id']
  self.assertEqual(self.h.get(lid)['quantity'],30);self.assertEqual(self.h.get(lid)['R0'],10)

if __name__=='__main__':unittest.main()
