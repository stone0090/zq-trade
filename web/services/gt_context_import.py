"""Import a source audit as metadata on existing identities, never as new labels.

The complete stock/label snapshot is an optimistic concurrency guard. Only the
review tables are written; a changed original record requires a fresh audit.
"""
import copy
import json
from pathlib import Path

from web.database import get_connection
from web.services.gt_context import _checked_file, checked_context, digest, migrate, save_review


def gt_snapshot(conn):
    return {
        'stocks': [dict(r) for r in conn.execute('SELECT * FROM stocks WHERE is_gt_sample=1 ORDER BY id')],
        'labels': [dict(r) for r in conn.execute('''SELECT l.* FROM labels l JOIN stocks s
                     ON s.id=l.stock_id WHERE s.is_gt_sample=1 ORDER BY l.stock_id''')],
    }


def build_reviews(conn, ledger_path):
    path = Path(ledger_path).resolve()
    ledger = json.loads(path.read_text())
    if ledger.get('schema') != 'gt-teacher147-source-pass-qualification-ledger-v1':
        raise ValueError('来源资格清单格式不符')
    before = gt_snapshot(conn)
    if digest(before) != ledger['production_gt_labels_sha256']:
        raise ValueError('原GT或人工标注已变化；拒绝以旧清单写入')
    stocks = {r['id']: r for r in before['stocks']}
    reviews, seen = [], set()
    for row in ledger['case_rows']:
        sid = row['stock_id']
        if sid in seen or sid not in stocks or row['symbol'] != stocks[sid]['symbol']:
            raise ValueError('来源清单有重复或错误GT身份')
        seen.add(sid)
        ref = {'path': row['review_path'], 'sha256': row['review_sha256'], 'role': 'audit_review'}
        raw = json.loads(_checked_file(ref).read_text())
        if raw.get('stock_id') != sid or raw.get('symbol') != row['symbol']:
            raise ValueError('逐例复核身份与清单不符')
        links = [dict(r) for r in conn.execute('''SELECT package_id,case_id,source_package_sha256,source_root
                    FROM gt_teacher_materials WHERE stock_id=? ORDER BY package_id,case_id''', (sid,))]
        pairs = [{k: r[k] for k in ('package_id', 'case_id')} for r in links]
        if not pairs or sorted(row['source_bindings'], key=lambda x: (x['package_id'], x['case_id'])) != pairs:
            raise ValueError('逐例清单与原老师材料绑定不符')
        for link in links:
            _checked_file({'path': str(Path(link['source_root']) / link['package_id'] / 'package.json'),
                           'sha256': link['source_package_sha256']})
        if row['time_status'] == 'confirmed':
            if raw.get('schema') != 'gt-context-review-v1' or raw.get('time_status') != 'confirmed':
                raise ValueError('不能由清单摘要升级确认老师决策时点')
            review = copy.deepcopy(raw)
        else:
            review = dict(schema='gt-context-review-v1', stock_id=sid, symbol=row['symbol'],
                          market=stocks[sid]['market'], origin='weekly_teacher',
                          time_status=row['time_status'], teacher_decision_time=row['source_decision_time_if_explicit'],
                          period=row['source_period'], direction=row['direction'],
                          direction_status=row['direction_status'], case_scope=row['case_scope'],
                          source_bindings=[{k: r[k] for k in ('package_id', 'case_id', 'source_package_sha256')}
                                           for r in links], decision_evidence=[])
        review.update(review_status=row['review_status'], next_required=row['next_required'],
                      qualification='source_review_diagnostic_only', blind_test_ready=False,
                      formal_teacher_GT_approved=False, source_audit=ref,
                      independent_dimension_review=row['source_dimensions'],
                      period_branches=row['period_branches'])
        reviews.append(review)
    for sid in ledger['user14']['stock_ids']:
        if sid in seen or sid not in stocks:
            raise ValueError('用户基准身份重复或丢失')
        seen.add(sid)
        stock = stocks[sid]
        reviews.append(dict(schema='gt-context-review-v1', stock_id=sid, symbol=stock['symbol'],
                            market=stock['market'], origin='user_reference',
                            time_status='trusted_user_baseline_deferred', direction='unknown',
                            direction_status='deferred', qualification='trusted_user_baseline_deferred',
                            require_teacher_video_matching=False,
                            next_required='老师案例复核与程序优化验收后，再评估用户标注；目前按正确保留'))
    if seen != set(stocks) or len(ledger['case_rows']) != ledger['teacher_cases']:
        raise ValueError('清单没有完整覆盖现有老师案例和用户基准')
    return reviews, before


def import_audit(ledger_path, db_path, *, apply=False):
    conn = get_connection(db_path)
    try:
        conn.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
        reviews, before = build_reviews(conn, ledger_path)
        changed = 0
        if apply:
            migrate(conn)
            for review in reviews:
                changed += save_review(conn, review)
            if gt_snapshot(conn) != before:
                raise ValueError('来源状态入库意外修改原GT或人工标注，整批撤回')
            conn.commit()
        else:
            conn.rollback()
        # Verification uses the same public replay gate after a committed write.
        allowed = []
        if apply:
            for stock in before['stocks']:
                try:
                    checked_context(stock, db_path)
                    allowed.append(stock['id'])
                except (ValueError, KeyError, TypeError, OSError):
                    pass
        return dict(applied=apply, reviews=len(reviews), changed=changed,
                    skipped=len(reviews)-changed if apply else 0,
                    teacher_reviews=sum(r['origin']=='weekly_teacher' for r in reviews),
                    user_baselines=sum(r['origin']=='user_reference' for r in reviews),
                    gt_and_labels_sha256=digest(before),
                    source_context_replay_allowed=allowed,
                    formal_accuracy_claimed=False)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
