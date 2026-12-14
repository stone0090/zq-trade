"""Synthetic fixtures only. No app, model, files or holdout lookup."""
from datetime import datetime, timedelta
import json
import sqlite3
import unittest
from uuid import uuid4

from web.services import gt_ai_labels as ai, gt_annotation_review
from web.services.gt_rating_display import DIMS, entry_context, market_digest

HOLDOUT = [dict(id='unrelated', market_sha='f'*64)]
CONFIG = dict(model='synthetic', prompt_version='p1', prompt_sha='a'*64, rules_sha='b'*64)
GRADES = dict(dl='S', pt='B', lk='A', sf='1st', ty='B', dn='C')
PROOF = dict(bar_numbers=[1, 2], reason='K2 收盘高于 K1')


class TestAI(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        self.sid = str(uuid4())
        fields = ','.join(f'{d}_grade TEXT,{d}_note TEXT' for d in DIMS)
        db.executescript(f"""
            CREATE TABLE stocks(id TEXT PRIMARY KEY,is_gt_sample INTEGER,symbol TEXT,
                market TEXT,kline_end_time TEXT,score_card_json TEXT);
            CREATE TABLE tags(id INTEGER PRIMARY KEY,name TEXT);
            CREATE TABLE stock_tags(stock_id TEXT,tag_id INTEGER);
            INSERT INTO tags VALUES(1,'训练集'),(2,'测试集'),(3,'验证集');
            CREATE TABLE labels(id TEXT PRIMARY KEY, stock_id TEXT,{fields},
                verdict TEXT,reason TEXT,created_at TEXT,updated_at TEXT);
        """)
        db.execute('INSERT INTO stock_tags VALUES(?,1)', (self.sid,))
        db.execute("INSERT INTO labels(id,stock_id,dl_grade) VALUES('old',?,'C')", (self.sid,))
        self.ds = dict(market='cn', symbol='SYNTH', period='1h', timezone='Asia/Shanghai',
                       bar_time_convention='exchange_local_bar_end', secret='answer',
                       bars=[dict(time='2025-03-03 '+t+':00', Open=10, High=15, Low=9,
                                  Close=10+i, Volume=20, note='answer')
                             for i, t in enumerate(('10:30','11:30','14:00'))])
        self.freeze()
        gt_annotation_review.migrate(db)
        db.execute("""INSERT INTO gt_annotation_reviews(stock_id,status,human_json,cutoff,created_at)
                      VALUES(?,'doubtful',?,?,'now')""",
                   (self.sid, json.dumps({'dl': 'A'}), self.ds['cutoff']))
        db.commit()

    def freeze(self, kind='synthetic'):
        ds = self.ds
        ds['cutoff'] = ds['bars'][-1]['time']
        self.source = dict(dataset=ds, sha256=market_digest(ds), historical_source=dict(kind=kind))
        self.db.execute('INSERT OR REPLACE INTO stocks VALUES(?,1,?,?,?,?)',
                        (self.sid, ds['symbol'], ds['market'], ds['cutoff'],
                         json.dumps(dict(input_evidence=self.source, grades='answer'))))
        self.entry = self.context(self.source)

    @staticmethod
    def context(source):
        ds = source['dataset']
        prefix = dict(ds, bars=ds['bars'][:2], cutoff=ds['bars'][1]['time'])
        return entry_context(source, dict(bar=1, direction='long', entry_sha=market_digest(prefix)))

    def install(self):
        ai.migrate(self.db)
        ai.register_version(self.db, 'v1', **CONFIG)

    def packet(self):
        return ai.blind_packet(self.db, self.sid, self.entry, holdout=HOLDOUT)

    def read(self, version='v1'):
        return ai.read_reference(self.db, self.sid, version, self.entry, holdout=HOLDOUT)

    def write(self, version='v1', **kwargs):
        ai.record_attempt(self.db, self.sid, version, self.entry, holdout=HOLDOUT, **kwargs)

    def test_migration_and_read_only(self):
        self.assertEqual(self.read()['status'], 'not_computed')
        self.assertFalse(self.db.execute("SELECT 1 FROM sqlite_master WHERE name LIKE 'gt_ai_%'").fetchall())
        self.db.execute('BEGIN')
        self.install()
        ai.migrate(self.db)
        self.db.rollback()
        self.install()
        self.db.commit()
        self.write(reason='timeout')
        self.db.rollback()
        self.assertEqual(self.read()['status'], 'not_computed')

    def test_retry_and_exact_selection(self):
        reviews = 'SELECT * FROM gt_annotation_reviews ORDER BY id'
        before = self.db.execute(reviews).fetchall()
        old = ai.read_legacy(self.db, self.sid)
        self.assertIsNone(old['version'])
        self.assertEqual(old['labels']['dl_grade'], 'C')
        self.install()
        self.write(reason='timeout')
        self.assertEqual(self.read()['status'], 'failed')
        self.write(grades=GRADES, evidence=PROOF)
        result = self.read()
        self.assertEqual(result['status'], 'computed')
        self.assertEqual(result['attempts'][0]['reason'], 'timeout')
        self.assertEqual(result['evidence'], PROOF)
        self.assertEqual(result['grades'], GRADES)
        self.assertEqual(result['config']['rules_sha'], CONFIG['rules_sha'])
        self.assertEqual(datetime.fromisoformat(result['created_at']).utcoffset(), timedelta(0))
        self.assertEqual(self.read('v2')['status'], 'not_computed')
        self.entry['direction'] = 'short'
        self.assertEqual(self.read()['status'], 'not_computed')
        self.entry['time'] = 'wrong'
        self.assertEqual(self.read()['status'], 'missing_evidence')
        self.assertEqual(old, ai.read_legacy(self.db, self.sid))
        self.assertEqual(self.db.execute(reviews).fetchall(), before)

    def test_versions_read_only(self):
        self.db.execute('PRAGMA query_only=ON')
        self.assertEqual(ai.list_versions(self.db), [])
        self.assertEqual(self.read()['source'], 'ai')
        self.db.execute('PRAGMA query_only=OFF')
        self.install()
        config2 = dict(CONFIG, model='second')
        ai.register_version(self.db, 'v2', **config2)
        second = dict(GRADES, ty='未形成', dn='未形成')
        self.write(grades=GRADES, evidence=PROOF)
        self.write('v2', grades=second, evidence=PROOF)
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')
        versions = {v['version']: v for v in ai.list_versions(self.db)}
        self.assertEqual(set(versions), {'v1', 'v2'})
        for version, grades, config in [('v1', GRADES, CONFIG), ('v2', second, config2)]:
            result = self.read(version)
            self.assertEqual(result['source'], 'ai')
            self.assertEqual(result['status'], 'computed')
            self.assertEqual(result['grades'], grades)
            self.assertEqual(len(result['attempts']), 1)
            created = versions[version]['created_at']
            self.assertEqual(datetime.fromisoformat(created).utcoffset(), timedelta(0))
            self.assertEqual(versions[version], dict(config, version=version, created_at=created))

    def test_insufficient_evidence(self):
        self.install()
        with self.assertRaises(ValueError):
            self.write(grades=dict(GRADES, sf='待定'), evidence=PROOF)
        grades = dict(GRADES, sf='证据不足', ty='证据不足', dn='证据不足')
        self.write(grades=grades, evidence=PROOF)
        with self.assertRaises(sqlite3.IntegrityError):
            self.write(grades=GRADES, evidence=PROOF)
        ai.register_version(self.db, 'v2', **CONFIG)
        self.write('v2', grades=GRADES, evidence=PROOF)
        self.assertEqual(self.read('v2')['status'], 'computed')
        result = self.read()
        self.assertEqual(result['status'], 'missing_evidence')
        self.assertEqual(result['grades'], grades)
        self.assertEqual(result['evidence'], PROOF)
        self.assertEqual(len(result['attempts']), 1)

    def test_immutable(self):
        self.install()
        self.write(grades=GRADES, evidence=PROOF)
        for sql in ("UPDATE gt_ai_versions SET model='x'", "DELETE FROM gt_ai_versions",
                    "UPDATE gt_ai_attempts SET grades_json='{}'", "DELETE FROM gt_ai_attempts",
                    "REPLACE INTO gt_ai_versions SELECT version,'x',prompt_version,prompt_sha,rules_sha,created_at FROM gt_ai_versions",
                    "REPLACE INTO gt_ai_attempts SELECT * FROM gt_ai_attempts"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(sql)
        with self.assertRaises(sqlite3.IntegrityError):
            self.write(grades=GRADES, evidence=PROOF)
        self.assertEqual(len(self.read()['attempts']), 1)

    def test_future_and_stale_entry(self):
        self.install()
        queries = []
        self.db.set_trace_callback(queries.append)
        packet = self.packet()
        self.assertEqual(set(packet), {'market','period','direction','timezone','bars'})
        self.assertEqual(len(packet['bars']), 2)
        self.assertEqual(set(packet['bars'][0]), {'time','Open','High','Low','Close','Volume'})
        self.assertNotIn('answer', json.dumps(packet))
        self.assertNotIn('labels', ' '.join(queries))
        old = self.entry
        self.ds['bars'][2]['Close'] = 13
        self.freeze()
        self.assertEqual(self.packet(), packet)
        self.entry = old
        with self.assertRaises(ValueError):
            self.write(grades=GRADES, evidence=PROOF)
        self.assertEqual(self.read()['status'], 'missing_evidence')

    def test_membership(self):
        self.install()
        for excluded in (None, [], [dict(id='prefix', market_sha=self.entry['entry_sha'])],
                         [dict(id=self.sid, market_sha='0'*64)],
                         [dict(id='other', market_sha=self.source['sha256'])]):
            with self.assertRaises(ValueError):
                ai.blind_packet(self.db, self.sid, self.entry, holdout=excluded)
            with self.assertRaises(ValueError):
                ai.record_attempt(self.db, self.sid, 'v1', self.entry, holdout=excluded, reason='err')
        for tag in (2, 3):
            self.db.execute('INSERT INTO stock_tags VALUES(?,?)', (self.sid, tag))
            with self.assertRaises(ValueError):
                self.packet()
            self.db.execute('DELETE FROM stock_tags WHERE tag_id=?', (tag,))
        self.db.execute('UPDATE stocks SET is_gt_sample=0')
        with self.assertRaises(ValueError):
            self.packet()
        self.db.execute('DELETE FROM stock_tags')
        self.db.execute('UPDATE stocks SET is_gt_sample=1')
        with self.assertRaises(ValueError):
            self.packet()

    def test_dl_rules(self):
        self.install()
        observed = dict(GRADES, dl='C', pt='C', sf='不适用', ty='不适用', dn='不适用')
        absent = dict(observed, pt='不适用', lk='不适用')
        invalid = [dict(GRADES, dl=g) for g in ('A', 'B', '未形成', '不适用')]
        invalid.extend(dict(observed, **{k: GRADES[k]}) for k in ('sf', 'ty', 'dn'))
        invalid.extend(dict(observed, **{k: '不适用'}) for k in ('pt', 'lk'))
        for grades in invalid:
            with self.subTest(grades=grades), self.assertRaises(ValueError):
                self.write(grades=grades, evidence=PROOF)
        for i, grades in enumerate((observed, absent, dict(observed, lk='证据不足'), GRADES, dict(GRADES, dl='证据不足'))):
            version = f'dl-{i}'
            ai.register_version(self.db, version, **CONFIG)
            self.write(version, grades=grades, evidence=PROOF)
            ref = self.read(version)
            self.assertEqual(ref['grades'], grades)
            self.assertEqual(ref['status'], 'missing_evidence' if '证据不足' in grades.values() else 'computed')

    def test_old_dl_query_only(self):
        ai.migrate(self.db)
        config = dict(CONFIG, prompt_version='gt-blind-p1')
        for i, dl in enumerate(('A', 'B'), 1):
            ai.register_version(self.db, dl, **config)
            self.db.execute("""INSERT INTO gt_ai_attempts VALUES
                (?,?,?,?,?,?,?,?,'computed',?,?,NULL,'original')""",
                (i, dl, self.sid, *(self.entry[k] for k in ai._ENTRY),
                 json.dumps(dict(GRADES, dl=dl)), json.dumps(PROOF)))
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')
        before = list(self.db.iterdump())
        for i, dl in enumerate(('A', 'B'), 1):
            ref = self.read(dl)
            self.assertEqual(ref['entry'], self.entry)
            self.assertTrue(config.items() <= ref['config'].items())
            attempt, = ref['attempts']
            for item in (ref, attempt):
                self.assertEqual(item['attempt'], i)
                self.assertEqual(item['created_at'], 'original')
                self.assertEqual(item['grades'], dict(GRADES, dl=dl))
                self.assertEqual(item['evidence'], PROOF)
                self.assertEqual(item['status'], 'missing_evidence')
                self.assertRegex(item['reason'], f'DL.*{dl}.*非法.*不可用')
        self.assertEqual(list(self.db.iterdump()), before)

    def test_bad_results(self):
        self.install()
        for proof in ({}, dict(PROOF, reason=' '), dict(PROOF, bar_numbers=[]),
                      dict(PROOF, bar_numbers=[True]), dict(PROOF, bar_numbers=[3])):
            with self.assertRaises(ValueError):
                self.write(grades=GRADES, evidence=proof)
        for args in (dict(reason=' '), dict(grades={}, evidence=PROOF), dict(reason='x', grades=GRADES)):
            with self.assertRaises(ValueError):
                self.write(**args)
        self.assertEqual(self.read()['status'], 'not_computed')

    def test_bad_inputs(self):
        for key, value in (('direction','auto'), ('entry_sha','x'), ('bar_number',True)):
            original = self.entry
            self.entry = dict(original, **{key:value})
            with self.assertRaises(ValueError):
                self.packet()
            self.entry = original
        for target, key, value in (
                (self.ds,'period','1d'), (self.ds,'bar_time_convention','provider_hourly_timestamp'),
                (self.ds['bars'][0],'Close','10'), (self.ds['bars'][0],'Volume',True),
                (self.ds['bars'][0],'time','2025-03-03 10:30:00 answer'),
                (self.ds['bars'][0],'time','2025-03-03 10:31:00'),
                (self.ds['bars'][0],'time',self.ds['bars'][1]['time'])):
            original = target[key]
            target[key] = value
            self.freeze()
            with self.assertRaises(ValueError):
                self.packet()
            target[key] = original

    def test_no_answer_reads(self):
        self.install()

        def authorize(action, table, column, database, trigger):
            if action == sqlite3.SQLITE_READ and table in (
                    'labels', 'gt_annotation_reviews', 'gt_ai_attempts', 'gt_ai_versions'):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        self.db.set_authorizer(authorize)
        self.assertEqual(len(self.packet()['bars']), 2)

    def test_cutoff_required(self):
        for cutoff in (None, '', self.ds['bars'][1]['time']):
            ds = dict(self.ds)
            if cutoff is None:
                del ds['cutoff']
            else:
                ds['cutoff'] = cutoff
            source = dict(self.source, dataset=ds, sha256=market_digest(ds))
            self.entry = self.context(source)
            self.db.execute('UPDATE stocks SET score_card_json=?',
                            (json.dumps(dict(input_evidence=source)),))
            with self.assertRaises(ValueError):
                self.packet()

    def test_hk_hourly_only(self):
        self.ds.update(market='hk', timezone='Asia/Hong_Kong')
        self.ds['bars'][2]['time'] = '2025-03-03 12:00:00'
        self.freeze()
        self.assertEqual(self.packet()['market'], 'hk')
        self.ds['period'] = '1d'
        self.freeze()
        with self.assertRaises(ValueError):
            self.packet()

    def test_prepared(self):
        self.db.execute('CREATE TABLE gt_analysis_inputs(stock_id TEXT,cutoff TEXT,original_sha256 TEXT,evidence_json TEXT,original_record_json TEXT,created_at TEXT)')
        self.db.execute("UPDATE stocks SET score_card_json='{}'")
        self.db.execute("INSERT INTO gt_analysis_inputs VALUES(?,?,NULL,?,'answer','now')",
                        (self.sid, self.ds['cutoff'], json.dumps(self.source)))
        self.assertEqual(len(self.packet()['bars']), 2)
        self.db.execute("UPDATE gt_analysis_inputs SET original_sha256='wrong'")
        with self.assertRaises(ValueError):
            self.packet()

    def test_legacy_cn(self):
        self.ds['bar_time_convention'] = 'provider_hourly_timestamp'
        self.ds['bars'].append(dict(self.ds['bars'][-1], time='2025-03-03 15:00:00'))
        self.freeze('legacy_local_hourly_cache')
        self.entry = self.context(ai.verified_cn_bar_ends(self.source))
        self.assertEqual(len(self.packet()['bars']), 2)

    def test_legacy_us(self):
        self.ds.update(market='us', timezone='America/New_York',
                       bar_time_convention='provider_hourly_timestamp')
        for bar, hour in zip(self.ds['bars'], ('09', '10', '11')):
            bar['time'] = f'2025-03-03 {hour}:30:00'
        self.freeze('legacy_local_hourly_cache')
        closed = dict(self.ds, bar_time_convention='exchange_local_bar_end',
                      bars=[dict(b, time=t['time']) for b, t in
                            zip(self.ds['bars'], self.ds['bars'][1:])])
        self.entry = self.context(dict(dataset=closed, sha256=market_digest(closed)))
        bars = self.packet()['bars']
        self.assertEqual([b['Close'] for b in bars], [10, 11])
        self.assertEqual(bars[-1]['time'], self.ds['cutoff'])

    def test_corrupt_evidence(self):
        self.install()
        for raw in ('broken', json.dumps({'input_evidence': dict(self.source, sha256='bad')})):
            self.db.execute('UPDATE stocks SET score_card_json=?', (raw,))
            self.assertEqual(self.read()['status'], 'missing_evidence')
            with self.assertRaises(ValueError):
                self.write(reason='failed')
