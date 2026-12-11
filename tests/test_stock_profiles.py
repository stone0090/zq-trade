"""Engineering-only stock import/evidence workflows. Not market or teacher GT."""
import json,copy,unittest
from tests import test_intent_research as helpers


class StockProfileTests(unittest.TestCase):
    for _name in ('setUp','tearDown','create','bound','command','event','setup_key','criteria','review'):
        locals()[_name]=getattr(helpers.IntentTests,_name)

    def setUp(self):
        helpers.IntentTests.setUp(self)
        self.data['adjustment']='unadjusted';self.inputsha=helpers.digest(self.data)
        with helpers.get_connection() as c:
            c.execute('UPDATE stocks SET score_card_json=? WHERE id=?',(json.dumps({'input_evidence':{'dataset':self.data,'sha256':self.inputsha}}),'s'));c.commit()
            self.before=[dict(r) for r in c.execute('SELECT * FROM stocks')]

    def imported(self,status=200,**kwargs):
        body=dict(raw_csv='id,time,price,quantity\n1,2026-10-01T09:10:00+08:00,100,10\n2,2026-10-01T10:10:00+08:00,101,20\n',
            imported_by='隔离工程导入者',range=dict(start='2026-10-01T01:00:00Z',end_exclusive='2026-10-01T05:00:00Z',cutoff=self.c['cutoff'],bin_anchor='0',bin_width='1'),
            metadata=dict(symbol='INTENT',market='cn',provider='synthetic_engineering_fixture',venue='not_a_real_market_feed',
                feed_coverage='two synthetic records, not qualified stock ticks',price_currency='CNY',quantity_unit='shares',adjustment='unadjusted',
                entitlement_scope='synthetic engineering only',corrections='none',source_timezone='Asia/Shanghai',sequence_semantics='synthetic IDs',declared_gaps='unknown'))
        body.update(kwargs);self.command('trade-imports',body,status);return body

    def pid(self):return self.c['profiles'][-1]['id']
    def evidence(self,aspect='adjustment',reference='工程复权口径证据'):
        self.command('profile-evidence',dict(profile_id=self.pid(),aspect=aspect,reference=reference,content='合成工程证据，不是供应商认证',submitted_by='工程提交者'))
        return self.c['profile_state']['evidence'][-1]['id']
    def anchor(self,**kw):
        status=kw.pop('status',200)
        self.command('price-anchors',dict(profile_id=self.pid(),start_bar=0,end_bar=24,high_bar=0,low_bar=2,
            chart_adjustment='unadjusted',adjustment_evidence_refs=[self.c['profile_state']['evidence'][0]['id']],note='手工价格锚点；非GT')|kw,status)
    def audit(self,aspect,state='unknown',refs=None,status=200):
        self.command('profile-audits',dict(profile_id=self.pid(),reviewer='工程人工审核',checks=[dict(aspect=aspect,state=state,
            evidence_refs=refs or [self.c['profile_state']['evidence'][-1]['id']],reason='人工工程意见；非供应商认证')]),status)

    def test_raw_import_freeze_exports_and_GT_preserved(self):
        self.create();body=self.imported();p=self.c['profiles'][-1]['profile']
        self.assertEqual(p['total'],'30');self.assertEqual(p['manifest']['provenance']['declarations'],body['metadata'])
        r=self.client.get(self.base+'/'+self.c['id']+'/trade-inputs/'+self.pid());self.assertEqual(r.status_code,200);self.assertEqual(r.content,body['raw_csv'].encode())
        self.assertEqual(self.c['profile_state']['effective_source_qualification'],'unknown');self.assertFalse(self.c['decision']['trade_alert_eligible'])
        with helpers.get_connection() as c:
            self.assertEqual(self.before,[dict(r) for r in c.execute('SELECT * FROM stocks')]);self.assertEqual(self.gt,[dict(r) for r in c.execute('SELECT * FROM labels')])
            self.assertEqual(c.execute('SELECT count(*) FROM notification_outbox').fetchone()[0],0)
        self.assertEqual((helpers.config.CHARTS_DIR/'s.png').read_bytes(),helpers.PNG)

    def test_declared_all_good_cannot_authorize_quality(self):
        self.create('concentration','breakout');self.imported();adjustment=self.evidence()
        reviews=[dict(aspect='adjustment',state='pass',evidence_refs=[adjustment],reason='隔离工程图表口径匹配')]
        for aspect in ('source','coverage','units','timezone','granularity','sequence'):
            ref=self.evidence(aspect,aspect+'工程证据');reviews.append(dict(aspect=aspect,state='pass',evidence_refs=[ref],reason='人工意见不授予资格'))
        ref=self.evidence('quality','质量工程证据');self.anchor()
        self.command('profile-audits',dict(profile_id=self.pid(),reviewer='工程审核',checks=reviews))
        self.assertEqual(len(self.c['profile_state']['effective_checks']),7)
        self.assertTrue(all(c['state']=='pass' for c in self.c['profile_state']['effective_checks'].values()))
        self.assertEqual(self.c['profile_state']['effective_source_qualification'],'unknown')
        self.audit('quality','pass',[ref],422)
        self.audit('quality','unknown',[ref]);self.assertEqual(self.c['profile_state']['quality_state'],'unknown')
        self.audit('quality','fail',[ref]);self.assertEqual(self.c['profile_state']['quality_state'],'fail')

    def test_malformed_wrong_symbol_unit_and_date_rejected_without_mutation(self):
        self.create();rev=self.c['revision'];valid=self.imported();rev=self.c['revision']
        variants=[dict(raw_csv='time,Open,High,Low,Close,Volume\n'),dict(raw_csv='id,time,price,quantity\n1,09:10:00,100,10\n'),
                  dict(raw_csv=valid['raw_csv']+valid['raw_csv'].splitlines()[1]+'\n'),
                  dict(raw_csv='id,time,price,quantity\n1,2026-10-02T00:00:00Z,100,10\n'),
                  dict(raw_csv='\ufeff'+valid['raw_csv']+'9,2026-10-02T00:00:00Z,100,10\n'),
                  dict(metadata=valid['metadata']|{'symbol':'OTHER'}),dict(metadata=valid['metadata']|{'quantity_unit':'lots'}),
                  dict(metadata=valid['metadata']|{'verified':True}),dict(metadata=valid['metadata']|{'price_currency':'USD'})]
        for body in variants:self.imported(status=422,**body)
        self.assertEqual(self.c['revision'],rev);self.assertEqual(len(self.c['profiles']),1)

    def test_import_changed_invalidates_reviews_and_old_watch(self):
        self.create();self.setup_key();self.review();self.command('evaluate',{'save_watch':True});old=self.c['reviews']
        self.imported();self.assertEqual(self.c['decision']['recognition'],'unknown');self.assertEqual(self.c['reviews'],old)
        self.assertFalse(self.c['history'][-1]['effective']);first=copy.deepcopy(self.c['profiles'][0])
        self.review();self.command('evaluate',{'save_watch':True});self.imported(raw_csv='id,time,price,quantity\n3,2026-10-01T09:20:00+08:00,102,40\n')
        self.assertEqual(self.c['profiles'][0],first);self.assertFalse(self.c['history'][-1]['effective'])

    def test_anchors_use_frozen_prices_long_only_and_actual_compatibility(self):
        self.create();self.imported();ref=self.evidence();self.anchor()
        a=self.c['profile_state']['anchors'];self.assertEqual(a['region']['anchor_high'],'107');self.assertEqual(a['region']['anchor_low'],'99')
        self.assertEqual(a['region']['boundary'],'101.40');self.assertEqual(a['compatibility'],'pass')
        self.anchor(high_bar=100,status=422);self.anchor(chart_adjustment='qfq',status=422)
        self.create(direction='short');self.imported();self.evidence();self.anchor(status=422)

    def test_unknown_chart_basis_cannot_be_promoted_by_declaration(self):
        self.data.pop('adjustment');self.inputsha=helpers.digest(self.data)
        with helpers.get_connection() as c:
            c.execute('UPDATE stocks SET score_card_json=? WHERE id=?',(json.dumps({'input_evidence':{'dataset':self.data,'sha256':self.inputsha}}),'s'));c.commit()
        self.create();self.imported();ref=self.evidence();self.anchor();self.assertEqual(self.c['profile_state']['anchors']['compatibility'],'unknown')
        self.audit('adjustment','pass',[ref],422);self.audit('adjustment','unknown',[ref])

    def test_evidence_anchor_changes_invalidate_audit_and_old_ids_rejected(self):
        self.create();self.imported();ref=self.evidence();self.anchor();self.audit('adjustment','pass',[ref])
        self.assertIsNotNone(self.c['profile_state']['effective_audit'])
        self.anchor(high_bar=1);self.assertIsNone(self.c['profile_state']['effective_audit'])
        self.audit('adjustment','pass',[ref]);self.evidence('source','新增来源证据');self.assertIsNone(self.c['profile_state']['effective_audit'])
        oldpid=self.pid();self.imported();self.command('profile-evidence',dict(profile_id=oldpid,aspect='source',reference='old',content='old',submitted_by='old'),409)
        self.command('profile-audits',dict(profile_id=self.pid(),reviewer='工程',checks=[dict(aspect='source',state='unknown',evidence_refs=[ref],reason='错版本')]),422)

    def test_raw_integrity_tamper_and_cross_case_raw_blocked(self):
        self.create();self.imported();oldcid=self.c['id'];oldpid=self.pid()
        self.create();self.assertEqual(self.client.get(self.base+'/'+self.c['id']+'/trade-inputs/'+oldpid).status_code,404)
        with helpers.get_connection() as c:c.execute('UPDATE intent_trade_inputs SET raw_csv=? WHERE profile_event_id=?',(b'tampered',oldpid));c.commit()
        x=self.client.get(self.base+'/'+oldcid).json();self.assertTrue(x['decision']['stale_issues']);self.assertFalse(x['decision']['trade_alert_eligible'])
        self.assertEqual(self.client.get(self.base+'/'+oldcid+'/trade-inputs/'+oldpid).status_code,409)


if __name__=='__main__':unittest.main()
