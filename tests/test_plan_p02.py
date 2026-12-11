"""P02 recovery HTTP and explicit provider-time boundaries, no production/network."""
import sys,os,json,copy,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_plan_research import PlanTests,PNG
from fastapi.testclient import TestClient
from web.app import app
from web.services.plan_research import digest,Store
from web.services.research_quotes import completed_bars

class P02Tests(PlanTests):
    def recover(self,snapshot=None,holding=None,status=200):
        c=TestClient(app)
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_DB':str(self.s.path),'ZQ_HOLDING_RESEARCH_ENABLED':'1','ZQ_HOLDING_RESEARCH_DB':str(self.h.path)}):
            r=c.post('/api/research/plans/restore-copy',json={'plan_backup':snapshot or self.s.export(),'holding_backup':holding});self.assertEqual(r.status_code,status,r.text)
            if status!=200:return r
            info=r.json();self.assertTrue(info['read_only']);self.assertFalse(info['active_DB_overwritten']);self.assertFalse(info['automatic_evaluation'])
            page=c.get(info['view_url']);self.assertEqual(page.status_code,200);self.assertIn('此副本只供核对历史',page.text)
            pid=self.pid;self.assertEqual(c.get('/api/research/plans/restored/'+info['copy_id']+'/'+pid+'/chart').content,PNG)
            return info,page.text
    def test_recovery_fresh_copy_and_active_store_unchanged(self):
        self.create();before=self.s.export();a,_=self.recover();b,_=self.recover();self.assertNotEqual(a['copy_id'],b['copy_id']);self.assertEqual(self.s.export(),before)
        p=Store(self.s.path.parent/'plan-restores'/a['copy_id']/'plans.db');self.assertEqual(p.export(),before)
    def test_recovery_bad_hash_and_duplicate_rows_cleanup(self):
        self.create();bad=copy.deepcopy(self.s.export());bad['sha256']='bad';self.recover(bad,status=422)
        bad=copy.deepcopy(self.s.export());bad['data']['plans'].append(bad['data']['plans'][0]);bad['sha256']=digest(bad['data']);self.recover(bad,status=422)
        base=self.s.path.parent/'plan-restores';self.assertEqual(list(base.iterdir()),[])
    def test_recovery_linked_lot_requires_separate_backup(self):
        self.test_P09_one_R_alert_does_not_change_actual_research_protection_or_window()
        before=self.h.export();info,text=self.recover();self.assertEqual(len(info['missing_lots']),1);self.assertIn('缺少 1 份关联头寸',text)
        info,text=self.recover(holding=before);self.assertFalse(info['missing_lots']);self.assertIn('原始R 10',text);self.assertIn('保护 90',text);self.assertEqual(self.h.export(),before)
    def test_recovery_path_rejects_unknown_and_traversal(self):
        self.create();c=TestClient(app)
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_ENABLED':'1','ZQ_PLAN_RESEARCH_DB':str(self.s.path)}):
            for id in ['x','a'*32,'..%2F..']:
                self.assertEqual(c.get('/research/plans/restored/'+id).status_code,404)
    def test_quotes_real_loop_failure_recovery_and_dedup(self):
        from web.services.research_live import refresh_quotes
        self.create(conditions=[self.condition(clock='live',valid_from='2026-01-01T00:00:00Z',valid_until='2026-12-31T23:59:59Z')]);self.activate()
        meta={'price':115,'closed_bar_end':'2026-10-02T14:30:00Z','source':'合成HTTP','fetched_at':'2026-10-02T14:31:00Z','mode':'live','cache_used':False}
        with patch.dict(os.environ,{'ZQ_PLAN_RESEARCH_LIVE_QUOTES':'1','ZQ_PLAN_RESEARCH_ENABLED':'1'}):
            with patch('web.services.research_live.fetch_research_bars',return_value=(None,meta)):
                self.assertEqual(refresh_quotes(self.s)['updated_plans'],1);self.assertEqual(refresh_quotes(self.s)['unchanged_plans'],1)
            quote=next(e for e in reversed(self.s.get(self.pid)['events']) if e['kind']=='quote');self.assertFalse(quote['data']['research_manual_quote']);self.assertEqual(quote['data']['feed_evidence'],meta)
            with patch('web.services.research_live.fetch_research_bars',side_effect=ValueError('注入连接失败')):refresh_quotes(self.s)
            quote=next(e for e in reversed(self.s.get(self.pid)['events']) if e['kind']=='quote');self.assertEqual(quote['data']['status'],'unknown')
            with patch('web.services.research_live.fetch_research_bars',return_value=(None,meta)):refresh_quotes(self.s)
            self.assertEqual(next(e for e in reversed(self.s.get(self.pid)['events']) if e['kind']=='quote')['data']['status'],'verified')
    def test_quotes_manual_API_cannot_claim_internal_feed(self):
        self.create();self.quote(feed_evidence={'source':'伪造自动来源'})
        quote=next(e for e in reversed(self.s.get(self.pid)['events']) if e['kind']=='quote');self.assertTrue(quote['data']['research_manual_quote']);self.assertIsNone(quote['data']['feed_evidence'])
    def test_quotes_pending_reminder_survives_temporary_failure(self):
        self.create(conditions=[self.condition()]);self.activate();self.quote();self.s.tick(fail_sink=True)
        oid=self.s.get(self.pid)['deliveries'][0]['id'];self.quote(status='unknown');self.s.tick()
        self.assertEqual(self.s.get(self.pid)['deliveries'][0]['state'],'blocked');self.quote();self.s.tick()
        self.assertEqual(self.s.get(self.pid)['deliveries'][0]['state'],'sent_sink');self.assertEqual(len(self.s.export()['data']['sink']),1)
        self.assertEqual(self.s.get(self.pid)['deliveries'][0]['id'],oid)
    def frame(self,strings):
        return pd.DataFrame({'Open':100,'High':101,'Low':99,'Close':100,'Volume':10},index=pd.to_datetime(strings,format="mixed"))
    def test_quotes_US_forming_and_nonanchor_excluded(self):
        f=self.frame(['2026-10-05 09:30','2026-10-05 10:30','2026-10-05 10:36:39']);o=completed_bars(f,'us','start',datetime(2026,10,5,14,36,40,tzinfo=timezone.utc));self.assertEqual(list(o.index),[f.index[0]]);self.assertEqual(o.attrs['quote_bar_end'],'2026-10-05T10:30:00-04:00')
    def test_quotes_HK_lunch_and_close(self):
        f=self.frame(['2026-10-05 11:30','2026-10-05 12:30','2026-10-05 13:00','2026-10-05 15:00']);o=completed_bars(f,'hk','start',datetime(2026,10,5,8,0,tzinfo=timezone.utc));self.assertEqual(list(o.index),[f.index[0],f.index[2],f.index[3]])
    def test_quotes_end_semantics_timezone_and_unknown(self):
        f=self.frame(['2026-09-30 10:30','2026-09-30 11:30']);o=completed_bars(f,'cn','end',datetime(2026,9,30,3,0,tzinfo=timezone.utc));self.assertEqual(len(o),1)
        with self.assertRaises(ValueError):completed_bars(f,'cn','unknown')
        with self.assertRaises(ValueError):completed_bars(self.frame(['2026-10-05 10:30']),'us','start',datetime(2026,10,5,14,36,tzinfo=timezone.utc))

if __name__=='__main__':
    suite=unittest.TestSuite(P02Tests(n) for n in dir(P02Tests) if n.startswith(('test_recovery_','test_quotes_','test_multi_')))
    result=unittest.TextTestRunner(verbosity=2).run(suite);raise SystemExit(not result.wasSuccessful())
