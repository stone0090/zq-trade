"""Editable labels must not change membership evidence or lose associations."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_workflow_fixes import WorkflowFixture
from web.database import get_db
from web.services.source_tags import sync
from web.services.proxy_universe import ID
from web.routes.tags import list_tags,rename_tag,delete_tag
from web.models import TagCreate
from web.routes.scanner import assign_tags,instruments

class SourceTagsTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        super().setUp()
        with get_db() as c:
            c.execute("UPDATE stocks SET monitoring_state='enabled',end_date=NULL WHERE id='s'")
            c.execute('INSERT INTO universe_proxy_imports VALUES(?,?,1,?,NULL,?)',(ID,'fixture','2026-10-07','{}'))
            c.execute('INSERT INTO universe_proxy_memberships VALUES(?,?,?,?,?,0,0)',(ID,'s','AAPL','AAPL','{"source_kind":"stock-universe-proxy","index_label":"原始来源"}'))
            sync(c)
            self.tid=c.execute('SELECT tag_id FROM universe_source_tags WHERE source_key=?',(ID,)).fetchone()[0]

    def test_rename_preserves_filter_count_evidence_and_restart(self):
        rename_tag(self.tid,TagCreate(name='标普500'))
        with get_db() as c:
            sync(c)
            self.assertEqual(c.execute('SELECT evidence_json FROM universe_proxy_memberships').fetchone()[0],'{"source_kind":"stock-universe-proxy","index_label":"原始来源"}')
            self.assertEqual(c.execute('SELECT tag_id FROM universe_source_tags WHERE source_key=?',(ID,)).fetchone()[0],self.tid)
        self.assertEqual(instruments(tag='标普500',page=1,page_size=20)['total'],1)
        self.assertEqual(instruments(tag='标普500（IVV持仓待核）',page=1,page_size=20)['total'],0)
        self.assertEqual(next(t for t in list_tags('universe') if t.id==self.tid).stock_count,1)

    def test_one_rename_updates_universe_and_annotation_labels(self):
        with get_db() as c:
            c.execute("INSERT INTO stocks(id,symbol,market,end_date,status,created_at,updated_at) VALUES('historical','AAPL','us','2026-10-06','completed','2026-10-07','2026-10-07')")
            c.execute('INSERT INTO stock_tags VALUES(?,?)',('historical',self.tid))
        rename_tag(self.tid,TagCreate(name='标普500'))
        self.assertEqual(next(t for t in list_tags('universe') if t.id==self.tid).stock_count,1)
        self.assertEqual(next(t for t in list_tags('annotations') if t.id==self.tid).stock_count,1)
        with get_db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM stock_tags WHERE tag_id=?',(self.tid,)).fetchone()[0],2)

    def test_replace_can_remove_any_tag_and_restart_does_not_restore(self):
        with get_db() as c:
            assign_tags(c,'s',['自选'],'2026-10-07')
            sync(c)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM stock_tags WHERE stock_id=? AND tag_id=?',('s',self.tid)).fetchone()[0],0)

    def test_delete_keeps_stock_source_and_does_not_reappear(self):
        delete_tag(self.tid)
        with get_db() as c:
            sync(c)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM stocks WHERE id="s"').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM universe_proxy_memberships').fetchone()[0],1)
            self.assertIsNone(c.execute('SELECT tag_id FROM universe_source_tags WHERE source_key=?',(ID,)).fetchone()[0])
            self.assertIsNone(c.execute('SELECT id FROM tags WHERE id=?',(self.tid,)).fetchone())

if __name__=='__main__':unittest.main()
