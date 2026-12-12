"""Hermetic three-way agreement tests: synthetic evidence, no production data."""
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from tests.test_workflow_fixes import WorkflowFixture
from web.app import app
from web.database import get_db
from web.services.gt_evaluation import DIM_KEYS, evaluate_gt
from web.services.gt_rating import RELEASE_SHA


def vector(grade='S', **changes):
    return {**{d + '_grade': grade for d in DIM_KEYS}, **changes}


class GTEvaluationTests(WorkflowFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.holdout = patch('web.routes.gt_holdout.library_rows', return_value=[])
        self.rows = self.holdout.start()
        self.addCleanup(self.holdout.stop)
        membership = patch('web.routes.gt_holdout.store.membership', return_value=[])
        membership.start()
        self.addCleanup(membership.stop)

    def get(self, **params):
        result = self.client.get('/api/gt/evaluation', params=params)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def review(self, ident, human, status='doubtful'):
        with get_db() as c:
            c.execute('''INSERT INTO gt_annotation_reviews(stock_id,status,human_json,cutoff,created_at)
                         VALUES (?,?,?,'2026-12-01 15:00:00','2026-12-02')''',
                      (ident, status, human if isinstance(human, str) else json.dumps(human)))

    def sample(self, ident, system=None, ai=None, human=None, market='cn', tags=(), status='doubtful', cutoff='2026-12-01 15:00:00'):
        with get_db() as c:
            c.execute('''INSERT INTO stocks(id,symbol,symbol_name,market,is_gt_sample,status,kline_end_time,
                         created_at,score_card_json) VALUES (?,?,?,?,1,'completed',?,'2026-12-02',?)''',
                      (ident, ident, '样本' + ident, market, cutoff,
                       json.dumps({'input_evidence': {'sha256': ident, 'dataset': {'period': '1h'}}})))
            if system is not None:
                c.execute('''INSERT INTO gt_current_ratings(stock_id,release,input_sha,source_sha,cutoff,result_json)
                             VALUES (?,?,?,?,?,?)''', (ident, RELEASE_SHA, ident, ident, cutoff,
                             json.dumps({'grades': system, 'score_card': {'conclusion_lines': ['做多']}})))
            if ai is not None:
                columns = ','.join(d + '_grade' for d in DIM_KEYS)
                c.execute(f'''INSERT INTO labels(id,stock_id,{columns},created_at,updated_at)
                              VALUES (?,?,{','.join('?' for _ in DIM_KEYS)},'2026-12-02','2026-12-02')''',
                          (ident, ident, *(ai.get(d + '_grade') for d in DIM_KEYS)))
            for tag in tags:
                c.execute("INSERT OR IGNORE INTO tags(id,name,created_at) VALUES (?,?,'2026-12-02')", (tag, tag))
                c.execute('INSERT INTO stock_tags(stock_id,tag_id) VALUES (?,?)', (ident, tag))
        if human is not None:
            self.review(ident, human, status)

    def test_empty_and_html(self):
        data = self.get()
        self.assertEqual(data['coverage']['total_samples'], 0)
        self.assertEqual(data['samples_total'], 0)
        self.assertEqual(data['three_way']['total'], 0)
        for pair in data['pairs'].values():
            for key in ('exact_full', 'filled_all_match', 'dim_overall'):
                self.assertEqual(pair[key], {'matched': 0, 'total': 0, 'rate': None})
        page = self.client.get('/annotations')
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="gt-evaluation-link"', page.text)
        self.assertIn('/annotations/evaluation', page.text)
        from web.app import templates
        test_page = templates.env.get_template('stock_list.html').render(sample_usage='test')
        self.assertIn('href="/annotations/evaluation?scope=test"', test_page)
        page = self.client.get('/annotations/evaluation?scope=test&pair=ai_vs_human&market=hk')
        self.assertEqual(page.status_code, 200)
        for control in ('scope', 'market', 'pair', 'dim', 'only-diff', 'only-complete-human', 'search'):
            self.assertIn('id="eval-' + control + '"', page.text)

    def test_three_way_exclusive_vectors(self):
        s, a, b = vector(), vector('A'), vector('B')
        for ident, system, ai, human in [('agree',s,s,s), ('sysai',s,s,a), ('aihuman',a,s,s),
                                          ('syshuman',s,a,s), ('differ',s,a,b)]:
            self.sample(ident, system, ai, human)
        data = self.get(only_diff=False)
        self.assertEqual(data['three_way'], dict(all_agree=1,sys_eq_ai_ne_human=1,ai_eq_human_ne_sys=1,
                         sys_eq_human_ne_ai=1,all_differ=1,total=5))
        stats = data['active_pair']
        self.assertEqual(stats['exact_full'], dict(matched=2,total=5,rate=40.0))
        self.assertEqual(stats['dim_overall'], dict(matched=12,total=30,rate=40.0))
        self.assertEqual(stats['first_diff_by_dim'][0]['count'], 3)
        self.assertEqual(sum(row['count'] for row in stats['first_diff_by_dim']), 3)
        self.assertEqual(data['samples'][-1]['diff_count'], 0)

    def test_partial_note_empty_resolved_and_invalid_json(self):
        self.sample('full', vector(), vector(), vector(), status='accurate')
        self.sample('partial', vector(), vector(), {'dl_grade':' S ', 'pt_grade':'A'})
        self.sample('note', vector(), vector(), {'reason':' note only '})
        self.sample('empty', vector(), vector())
        self.sample('invalid', vector(), vector(), '{broken')
        self.sample('list', vector(), vector(), '[]')
        self.sample('resolved', vector(), vector(), vector())
        self.review('resolved', vector('A'), 'resolved')
        data = self.get(only_diff=False)
        c = data['coverage']
        self.assertEqual((c['human_complete'],c['human_partial'],c['human_note_only'],c['human_empty']), (1,1,1,4))
        self.assertEqual((c['review_accurate'],c['review_doubtful']), (1,4))
        stats = data['active_pair']
        self.assertEqual(stats['exact_full'], dict(matched=1,total=1,rate=100.0))
        self.assertEqual(stats['filled_all_match'], dict(matched=1,total=2,rate=50.0))
        self.assertEqual(stats['dim_overall'], dict(matched=7,total=8,rate=87.5))
        complete = self.get(only_diff=False, only_complete_human=True)
        self.assertEqual(complete['active_pair']['dim_overall'], dict(matched=6,total=6,rate=100.0))
        self.assertEqual(complete['samples_total'], 1)
        self.assertEqual(complete['coverage'], c)
        self.assertEqual(complete['pairs']['system_vs_ai'], data['pairs']['system_vs_ai'])

    def test_scope_market_pair_dimension_search(self):
        self.sample('train', vector(), vector(), {**vector(pt_grade='A'), 'reason':'SPECIAL NOTE'}, tags=['训练集','主题'])
        self.sample('val', vector(), vector('A'), vector(), market='hk', tags=['验证集'])
        self.assertEqual(self.get(scope='train')['coverage']['total_samples'], 1)
        self.assertEqual(self.get(scope='val')['coverage']['total_samples'], 1)
        self.assertEqual(self.get(market='us')['coverage']['total_samples'], 0)
        self.assertEqual(self.get(market='hk', pair='system_vs_ai')['samples'][0]['id'], 'val')
        self.assertEqual(self.get(dim='dl')['samples_total'], 0)
        self.assertEqual(self.get(dim='pt')['samples_total'], 1)
        self.assertEqual(self.get(only_diff=False,dim='dl')['samples_total'], 2)
        for search in ('TrAiN','样本train','special note','主题'):
            self.assertEqual(self.get(search=search)['samples'][0]['id'], 'train')
        self.assertEqual(self.get(search='missing')['samples_total'], 0)
        self.assertEqual(self.get(pair='ai_vs_human')['samples_total'], 2)

    def test_holdout_missing_files_all_and_normalization(self):
        self.sample('ordinary', vector(), vector(), vector())
        self.rows.return_value = [dict(id='holdout',symbol='HOLD',symbol_name=None,market='us',
                                     system_judgment=vector(),human_gt=vector('A'),human_review={**vector(), 'reason':' reason '},
                                     review_status='accurate',end_date='2026-12-02',testDetail='/annotations/test-set/b/holdout')]
        data = self.get(scope='test',pair='system_vs_ai')
        item, = data['samples']
        self.assertEqual(item['tags'], ['测试集'])
        self.assertEqual(item['sample_usage'], 'test')
        self.assertEqual(item['human_reason'], 'reason')
        self.assertEqual(item['system']['dl'], 'S')
        self.assertEqual(item['ai']['dl'], 'A')
        self.assertEqual(item['direction'], 'unknown')
        self.assertEqual(self.get(scope='all')['coverage']['total_samples'], 2)
        self.assertEqual(self.get(scope='all', market='cn')['coverage']['total_samples'], 1)
        for error in (FileNotFoundError(), OSError()):
            self.rows.side_effect = error
            self.assertEqual(self.get(scope='test')['coverage']['total_samples'], 0)

    def test_invalid_filters(self):
        for key in ('scope','market','pair','dim'):
            response = self.client.get('/api/gt/evaluation', params={key:'invalid'})
            self.assertEqual(response.status_code, 422, response.text)

    def test_no_common_or_missing_selected_dimension(self):
        self.sample('no-common', {'dl_grade':'S'}, {}, {'pt_grade':'A'})
        self.sample('one-common', vector(), vector(), {'pt_grade':'A'})
        data = self.get(only_diff=False,dim='dl')
        self.assertEqual(data['samples_total'], 0)
        self.assertEqual(data['active_pair']['filled_all_match']['total'], 1)
        self.assertEqual(self.get()['samples'][0]['first_diff_dim'], 'pt')

    def test_order_patterns_and_read_only(self):
        for ident, cutoff, human in [('z','2026-12-02',vector(dl_grade='A')),('a','2026-12-02',vector(dl_grade='A')),
                                      ('old','2026-12-01',vector(dl_grade='B')),('pt','2026-12-03',vector(pt_grade='A')),
                                      ('same','2026-12-04',vector())]:
            self.sample(ident, vector(), vector(), human, cutoff=cutoff)
        with get_db() as c:
            before = c.total_changes
            # Refuse all mutations at SQLite level, including accidental writes.
            blocked = {sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_DELETE,
                       sqlite3.SQLITE_CREATE_TABLE,sqlite3.SQLITE_DROP_TABLE,sqlite3.SQLITE_ALTER_TABLE}
            c.set_authorizer(lambda action,*args: sqlite3.SQLITE_DENY if action in blocked else sqlite3.SQLITE_OK)
            data = evaluate_gt(c, only_diff=False)
            self.assertEqual(c.total_changes, before)
            c.set_authorizer(None)
        self.assertEqual([s['id'] for s in data['samples']], ['a','z','old','pt','same'])
        self.assertEqual(data['active_pair']['by_dimension'][0]['top_patterns'],
                         [dict(left='S',right='A',count=2),dict(left='S',right='B',count=1)])
        self.assertEqual(data['active_pair']['top_diff_buckets'][0]['count'], 2)


if __name__ == '__main__':
    unittest.main()
