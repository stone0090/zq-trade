"""Profile append invalidates manual reviews without replacing frozen GT."""
from tests import test_intent_research as helpers


class ProfileWorkflowTests(helpers.IntentTests):
    def profile(self,**kw):
        return self.command('profiles',dict(kind='estimated_profile',start_bar=0,end_bar=24,bin_anchor='0',bin_width='1')|kw)

    def test_profile_append_invalidates_watch_keeps_history_and_reviews(self):
        self.create();self.setup_key();self.review();self.command('evaluate',{'save_watch':True})
        before=self.c['input_sha256'];old_reviews=self.c['reviews'];old_events=self.c['events']
        self.profile()
        self.assertEqual(self.c['input_sha256'],before);self.assertEqual(self.c['reviews'],old_reviews)
        self.assertEqual(self.c['events'],old_events);self.assertEqual(len(self.c['profiles']),1)
        self.assertEqual(self.c['decision']['recognition'],'unknown')
        self.assertFalse(self.c['history'][0]['effective']);self.assertEqual(self.c['history'][0]['validity'],'historical_invalid')
        self.review();self.assertEqual(self.c['decision']['recognition'],'pass')
        self.assertFalse(self.c['history'][0]['effective']);self.command('evaluate',{'save_watch':True})
        self.assertTrue(self.c['history'][-1]['effective'])
        first=self.c['profiles'][0];self.profile(end_bar=20,bin_width='2',kind='price_occupancy')
        self.assertEqual(self.c['profiles'][0],first);self.assertEqual(len(self.c['profiles']),2)
        self.assertNotEqual(first['profile']['profile_sha256'],self.c['profiles'][1]['profile']['profile_sha256'])
        self.assertFalse(self.c['history'][-1]['effective'])
    def test_bad_profile_does_not_change_revision(self):
        self.create();revision=self.c['revision']
        for data in [dict(kind='time_tpo'),dict(kind='trade_price_volume'),dict(bin_width='0'),dict(end_bar=36),dict(bin_width='NaN'),dict(start_bar=30,end_bar=1)]:
            self.command('profiles',dict(kind='estimated_profile',start_bar=0,end_bar=24,bin_anchor='0',bin_width='1')|data,422)
        self.assertEqual(self.c['revision'],revision);self.assertEqual(self.c['profiles'],[])
    def test_profile_never_satisfies_real_profile_quality(self):
        self.create('concentration','breakout');self.event('structure',0,24);self.event('concentration',2,24,price_low=99,price_high=107)
        self.event('ty',25,29);self.event('startup',30,30);self.profile();self.review(status=422)
        self.assertFalse(self.c['decision']['trade_alert_eligible'])
    def test_profile_bound_revision_and_export_history(self):
        self.create();old=self.bound();self.profile()
        r=self.client.post(self.base+'/'+self.c['id']+'/profiles',json=old|dict(kind='price_occupancy',start_bar=0,end_bar=24,bin_anchor='0',bin_width='1'))
        self.assertEqual(r.status_code,409)
        r=self.client.get(self.base+'/'+self.c['id']+'/export')
        self.assertEqual(r.status_code,200);self.assertEqual(len(r.json()['profiles']),1)
        self.assertFalse(r.json()['blind_test_eligible'])

    def test_real_sample_cannot_fall_back_to_estimates_without_archive(self):
        from unittest.mock import patch
        from web import config
        body=dict(data_kind='trade_price_volume',range=dict(start='2024-01-01T00:00:00Z',end_exclusive='2024-01-02T00:00:00Z',cutoff='2024-01-02T00:00:00Z',bin_anchor='0',bin_width='1'))
        with patch.object(config,'PROFILE_SAMPLE_DIR',None):
            r=self.client.post('/api/research/intent/profile-samples',json=body);self.assertEqual(r.status_code,409)
        self.assertEqual(self.client.get('/api/research/intent/profile-samples').json(),[])

    def test_real_sample_authority_and_bad_time_rejected(self):
        body=dict(data_kind='time_tpo',range=dict(start='2024-01-01T00:00:00Z',end_exclusive='2024-01-02T00:00:00Z',cutoff='2024-01-02T00:00:00Z',bin_anchor='0',bin_width='1'))
        r=self.client.post('/api/research/intent/profile-samples',json=body|{'verified':True});self.assertEqual(r.status_code,422)
        r=self.client.post('/api/research/intent/profile-samples',json=body|{'period_seconds':0});self.assertEqual(r.status_code,422)
        self.assertEqual(self.client.get('/api/research/intent/profile-samples/nonexistent').status_code,404)

    def test_profile_integrity_tamper_invalidates_case(self):
        import json
        self.create();self.profile()
        with helpers.get_connection() as c:
            row=c.execute("SELECT * FROM intent_events WHERE case_id=? AND kind='profile'",(self.c['id'],)).fetchone()
            data=json.loads(row['data_json']);data['profile']['total']='999'
            c.execute('UPDATE intent_events SET data_json=? WHERE id=?',(json.dumps(data),row['id']));c.commit()
        self.c=self.client.get(self.base+'/'+self.c['id']).json()
        self.assertTrue(self.c['decision']['stale_issues']);self.assertFalse(self.c['decision']['trade_alert_eligible'])
        self.command('evaluate',{'save_watch':False},409)
