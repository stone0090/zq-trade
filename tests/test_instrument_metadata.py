"""Isolated metadata acceptance: no scans, no external quote traffic."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from fastapi import HTTPException
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.routes.scanner import AddInstruments,InstrumentPreview,InstrumentEdit,preview_instruments,add_instruments,edit_instrument
from web.services.instrument_lookup import confirmed
from web.services.stock_names import refresh_missing_names, resolve_name

class MetadataTests(WorkflowFixture,unittest.TestCase):
    def test_preview_normalizes_code_without_writing_stock(self):
        with patch('web.services.instrument_lookup.query_name',return_value=('腾讯控股','测试源')):
            p=preview_instruments(InstrumentPreview(symbols=['700']))
        self.assertEqual(p['items'][0]['symbol'],'00700')
        self.assertEqual(p['items'][0]['market'],'hk')
        with get_db() as c:self.assertIsNone(c.execute("SELECT id FROM stocks WHERE symbol='00700'").fetchone())
        self.assertTrue(p['can_add'])

    def test_confirm_saves_name_and_duplicate_is_idempotent(self):
        with patch('web.services.instrument_lookup.query_name',return_value=('测试公司','测试源')):
            p=preview_instruments(InstrumentPreview(symbols=['ZZQA']))
        req=AddInstruments(symbols=['ZZQA'],preview_token=p['token'],tags=['自选'])
        self.assertEqual(add_instruments(req)['added'],1)
        self.assertEqual(add_instruments(req)['existing'],1)
        with get_db() as c:
            row=c.execute("SELECT * FROM stocks WHERE symbol='ZZQA'").fetchone()
            self.assertEqual(row['symbol_name'],'测试公司')
            self.assertIsNone(row['analysis_task_id'])

    def test_changed_code_and_failed_lookup_cannot_confirm(self):
        with patch('web.services.instrument_lookup.query_name',return_value=('','未查到')):
            p=preview_instruments(InstrumentPreview(symbols=['ZZQA']))
        self.assertFalse(p['can_add'])
        with self.assertRaises(HTTPException):add_instruments(AddInstruments(symbols=['ZZQA'],preview_token=p['token']))
        with self.assertRaises(ValueError):confirmed(p['token'],['OTHER'])

    def test_edit_updates_tags_and_persists_name_override(self):
        with get_db() as c:c.execute("UPDATE stocks SET monitoring_state='enabled' WHERE id='s'")
        edit_instrument('s',InstrumentEdit(name='自定义名称',tags=[' 核心 ','核心']))
        with get_db() as c:
            self.assertEqual(c.execute("SELECT symbol_name FROM stocks WHERE id='s'").fetchone()[0],'自定义名称')
            self.assertEqual(c.execute("SELECT value FROM settings WHERE key='instrument_name_override:s'").fetchone()[0],'自定义名称')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM stock_tags WHERE stock_id='s'").fetchone()[0],1)

    def test_preview_returns_the_same_editable_tags(self):
        from web.routes.scanner import assign_tags
        with get_db() as c:
            c.execute("UPDATE stocks SET monitoring_state='enabled',symbol_name='苹果' WHERE id='s'")
            symbol=c.execute("SELECT symbol FROM stocks WHERE id='s'").fetchone()[0]
            assign_tags(c,'s',['标普500','重点关注'],'2026-10-07')
        p=preview_instruments(InstrumentPreview(symbols=[symbol]))
        self.assertEqual(set(p['items'][0]['tags']),{'标普500','重点关注'})

    def test_unknown_instrument_cannot_edit(self):
        with self.assertRaises(HTTPException):edit_instrument('missing',InstrumentEdit(name='名称'))

    def test_gt_and_universe_share_name_without_reusing_gt_record(self):
        with get_db() as c:
            c.execute("UPDATE stocks SET symbol_name='测试公司',is_gt_sample=1,gt_source_key='test/teacher-case' WHERE id='s'")
        with patch('web.services.instrument_lookup.query_name', side_effect=AssertionError('must reuse local name')):
            p=preview_instruments(InstrumentPreview(symbols=['TEST']))
        self.assertEqual(p['items'][0]['name'],'测试公司')
        self.assertFalse(p['items'][0]['existing'])
        self.assertEqual(add_instruments(AddInstruments(symbols=['TEST'],preview_token=p['token']))['added'],1)
        with get_db() as c:
            rows=c.execute("SELECT id,is_gt_sample FROM stocks WHERE symbol='TEST'").fetchall()
        self.assertEqual(len(rows),2)
        self.assertEqual(sum(r['is_gt_sample'] for r in rows),1)

    def test_refresh_changes_only_name_and_reuses_provider_cache(self):
        before=self.stock()
        with patch('web.services.instrument_lookup.query_name',return_value=('测试公司','测试源')) as lookup:
            result=refresh_missing_names(['s'])
            self.assertEqual(resolve_name('TEST','us'),('测试公司','本地名称缓存 / 测试源'))
        self.assertEqual(lookup.call_count,1)
        self.assertEqual(result['updated'],1)
        after=self.stock()
        self.assertEqual(after.pop('symbol_name'),'测试公司')
        before.pop('symbol_name')
        self.assertEqual(after,before)
        with patch('web.services.instrument_lookup.query_name',side_effect=AssertionError('already named')):
            self.assertEqual(refresh_missing_names(['s'])['already_named'],1)

    def test_ticker_placeholder_is_not_a_verified_name(self):
        with get_db() as c:c.execute("UPDATE stocks SET symbol_name='TEST' WHERE id='s'")
        with patch('web.services.instrument_lookup.query_name',return_value=('TEST','测试源')):
            p=preview_instruments(InstrumentPreview(symbols=['TEST']))
        self.assertFalse(p['can_add'])
        self.assertEqual(self.stock()['symbol_name'],'TEST')

    def test_refresh_preserves_name_edited_during_lookup(self):
        def provider(*args):
            with get_db() as c:
                c.execute("UPDATE stocks SET symbol_name='人工编辑名称' WHERE id='s'")
                c.execute("INSERT INTO settings(key,value,updated_at) VALUES ('instrument_name_override:s','人工编辑名称','2026-10-17')")
            return '查询名称','测试源'
        with patch('web.services.instrument_lookup.query_name',side_effect=provider):
            result=refresh_missing_names(['s'])
        self.assertEqual(result['items'][0]['status'],'skipped')
        self.assertEqual(self.stock()['symbol_name'],'人工编辑名称')

    def test_failed_refresh_preserves_record(self):
        before=self.stock()
        with patch('web.services.instrument_lookup.query_name',return_value=('','未查到')):
            result=refresh_missing_names(['s'])
        self.assertEqual(result['updated'],0)
        self.assertEqual(result['items'][0]['status'],'unresolved')
        self.assertEqual(self.stock(),before)

    def test_suggestion_fallback_requires_exact_ticker_and_us_market(self):
        from web.services.instrument_lookup import query_name
        sina=Mock(text='var hq_str_gb_peng="";')
        suggestion=Mock()
        suggestion.json.return_value={'QuotationCodeTable':{'Data':[
            {'Code':'PENU','Name':'二倍做多PENG ETF','MktNum':'107'},
            {'Code':'PENG','Name':'其他市场同名','MktNum':'177'},
            {'Code':'PENG','Name':'Penguin Solutions Inc','MktNum':'105'},
        ]}}
        with patch('web.services.instrument_lookup.requests.get',side_effect=[sina,suggestion]) as get:
            self.assertEqual(query_name('PENG','us'),('Penguin Solutions Inc','东方财富品种资料'))
        self.assertEqual(get.call_count,2)

    def test_existing_chinese_name_beats_english_cache(self):
        import json
        with get_db() as c:
            c.execute("UPDATE stocks SET symbol_name='本地中文名' WHERE id='s'")
            c.execute("INSERT INTO settings(key,value,updated_at) VALUES ('instrument_name_cache:us:TEST',?,'2026-10-17')",
                      (json.dumps({'name':'English Name','source':'测试源'}),))
        with patch('web.services.instrument_lookup.query_name',side_effect=AssertionError('local name exists')):
            self.assertEqual(resolve_name('TEST','us'),('本地中文名','已有品种资料'))

if __name__=='__main__':unittest.main()
