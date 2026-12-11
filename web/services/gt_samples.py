"""Explicit, offline promotion of teaching material into ordinary GT samples.

This module never creates human labels and never fetches market data. Source
case identities survive deletion, so neither startup nor repeated imports can
resurrect a sample which the user removed.
"""
import copy
import hashlib
import io
import json
import math
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from web import config
from web.services import gt_candidates


def migrate(conn):
    """Schema/history migration only; called by init_db, with no case import."""
    columns = {row['name'] for row in conn.execute('PRAGMA table_info(stocks)')}
    for name, definition in [('is_gt_sample', 'INTEGER NOT NULL DEFAULT 0'),
                             ('sample_purpose', "TEXT NOT NULL DEFAULT 'entry'"),
                             ('gt_source_key', 'TEXT')]:
        if name not in columns:
            conn.execute(f'ALTER TABLE stocks ADD COLUMN {name} {definition}')
    conn.execute("UPDATE stocks SET is_gt_sample=1 WHERE is_gt_sample=0 AND end_date IS NOT NULL AND end_date!=''")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS gt_teacher_materials (
            package_id TEXT NOT NULL,
            case_id TEXT NOT NULL,
            stock_id TEXT UNIQUE REFERENCES stocks(id) ON DELETE SET NULL,
            original_stock_id TEXT NOT NULL,
            source_root TEXT NOT NULL,
            source_package_sha256 TEXT NOT NULL,
            calibration_run_id TEXT,
            calibration_manifest_sha256 TEXT,
            materials_json TEXT NOT NULL,
            evidence_dir TEXT,
            evidence_manifest_sha256 TEXT,
            created_at TEXT NOT NULL,
            PRIMARY KEY (package_id, case_id)
        );
        CREATE INDEX IF NOT EXISTS idx_stocks_gt_samples ON stocks(is_gt_sample,created_at);
        CREATE TRIGGER IF NOT EXISTS stocks_dated_insert_is_gt
        AFTER INSERT ON stocks
        WHEN NEW.is_gt_sample=0 AND NEW.end_date IS NOT NULL AND NEW.end_date!=''
        BEGIN UPDATE stocks SET is_gt_sample=1 WHERE id=NEW.id; END;
        CREATE TRIGGER IF NOT EXISTS stocks_dated_update_is_gt
        AFTER UPDATE OF end_date ON stocks
        WHEN NEW.is_gt_sample=0 AND NEW.end_date IS NOT NULL AND NEW.end_date!=''
        BEGIN UPDATE stocks SET is_gt_sample=1 WHERE id=NEW.id; END;
    """)


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _file(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('GT冻结证据缺失或为符号链接：' + str(path))
    return path.read_bytes()


def _stamp(value, *, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not re.match(r'^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}', value):
        raise ValueError('GT证据时间必须包含日期和时间')
    return datetime.fromisoformat(value)


def _frame(raw, *, symbol, market, period, timezone_name):
    import pandas as pd
    if period not in ('1h', '15m'):
        raise ValueError('GT冻结行情周期无效')
    if timezone_name != ('Asia/Shanghai' if market == 'cn' else 'America/New_York'):
        raise ValueError('GT冻结行情时区与市场不符')
    ZoneInfo(timezone_name)
    frame = pd.read_csv(io.BytesIO(raw), index_col=0)
    frame.index = pd.to_datetime(frame.index, errors='raise')
    if frame.empty or frame.index.tz is not None or not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('GT冻结行情须为唯一递增的交易所本地时间')
    columns = ('Open', 'High', 'Low', 'Close', 'Volume')
    if not set(columns).issubset(frame.columns):
        raise ValueError('GT冻结行情缺少OHLCV字段')
    for column in columns:
        frame[column] = pd.to_numeric(frame[column], errors='raise')
    for _, row in frame.iterrows():
        if any(not math.isfinite(float(row[key])) for key in columns):
            raise ValueError('GT冻结行情存在非有限数值')
        if min(row['Open'], row['High'], row['Low'], row['Close']) <= 0 or row['Volume'] < 0:
            raise ValueError('GT冻结行情价格或成交量无效')
        if row['Low'] > min(row['Open'], row['Close']) or row['High'] < max(row['Open'], row['Close']) or row['Low'] > row['High']:
            raise ValueError('GT冻结行情OHLC不一致')
    dataset = {'schema_version': 1, 'symbol': symbol, 'market': market,
               'period': period, 'timezone': timezone_name,
               'bar_time_convention': 'exchange_local_bar_end',
               'cutoff': str(frame.index[-1]),
               'bars': [{'id': index, 'time': str(stamp),
                         **{key: float(row[key]) for key in columns}}
                        for index, (stamp, row) in enumerate(frame.iterrows())]}
    return frame, dataset


def _name(case, comparison):
    text = str(case.get('symbol') or '')
    parts = [part.strip() for part in text.split('/')]
    symbol = comparison.get('symbol') or parts[-1]
    if not isinstance(symbol, str) or not re.fullmatch(r'[A-Z0-9.^-]{1,20}', symbol):
        raise ValueError('GT来源股票代码未确认：' + case['id'])
    return symbol, parts[0] if len(parts) > 1 else symbol


def _prepare_case(package, case, row, source_root):
    """Validate every input before a single database row is inserted."""
    from core.serializer import extract_grades
    market = {'A股': 'cn', '美股': 'us'}[case['market']]
    symbol, name = _name(case, row or {})
    system = (row or {}).get('system')
    purpose = 'holding' if str(case.get('case_category', '')).startswith('持仓') or (system or {}).get('engine') == 'holding-chronology' else 'entry'
    prepared = {'case': case, 'comparison': row, 'symbol': symbol, 'name': name,
                'market': market, 'purpose': purpose, 'card': None, 'files': {},
                'grades': {key + '_grade': None for key in ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')}}
    if system is None:
        return prepared
    run = package['calibration']
    directory = source_root / package['id'] / 'calibration-runs' / run['id']
    input_raw = _file(directory / (case['id'] + '_input.csv'))
    if _sha(input_raw) != system.get('input_sha256'):
        raise ValueError('GT冻结输入SHA不一致：' + case['id'])
    source = system.get('source_csv') or {}
    if source.get('time_label') != 'end':
        raise ValueError('GT冻结输入未声明收盘时间标签')
    frame, dataset = _frame(input_raw, symbol=symbol, market=market,
                            period=source.get('period'), timezone_name=source.get('timezone'))
    if _stamp(system.get('input_last')) != frame.index[-1].to_pydatetime() or _stamp(system.get('input_first')) != frame.index[0].to_pydatetime() or system.get('bars') != len(frame):
        raise ValueError('GT冻结输入边界或根数与校核记录不符：' + case['id'])
    result_raw = _file(directory / (case['id'] + '_result.json'))
    result = json.loads(result_raw)
    if not isinstance(result, dict) or result.get('symbol') != symbol or result.get('market') != market:
        raise ValueError('GT分析结果不属于该品种：' + case['id'])
    if _stamp(result.get('data_start')) != frame.index[0].to_pydatetime() or _stamp(result.get('data_end')) != frame.index[-1].to_pydatetime() or result.get('total_klines') != len(frame):
        raise ValueError('GT分析结果未绑定当前冻结输入边界：' + case['id'])
    grades = extract_grades(result)
    if any(grades.values()) and source['period'] != '1h':
        raise ValueError('不能将非小时行情作为小时六维评分输入')
    if {key.split('_')[0].upper(): value for key, value in grades.items()} != system.get('grades'):
        raise ValueError('GT分析六维与校核manifest不一致：' + case['id'])
    if result.get('position_size') != system.get('position_size') or result.get('position_reason') != system.get('decision_reason'):
        raise ValueError('GT分析动作与校核manifest不一致：' + case['id'])
    card = copy.deepcopy(result)
    card['input_evidence'] = {'dataset': dataset, 'sha256': _sha(_json_bytes(dataset))}
    card['analysis_metadata'] = {'engine': system.get('engine'), 'sample_purpose': purpose,
                                 'frozen_replay_available': True,
                                 'source_package_sha256': package['manifest']['package_sha256'],
                                 'source_case_id': case['id'], 'calibration_run_id': run['id'],
                                 'result_sha256': _sha(result_raw), 'input_csv_sha256': _sha(input_raw)}
    prepared.update(card=card, grades=grades, dataset=dataset,
                    files={'input.csv': input_raw, 'result.json': result_raw},
                    system_chart=gt_candidates.calibration_asset(package['id'], run['id'], case['id'], 'system', root=source_root).read_bytes(),
                    plain_chart=gt_candidates.calibration_asset(package['id'], run['id'], case['id'], 'plain', root=source_root).read_bytes())
    return prepared


def import_weekly_samples(ident, *, db_path=None, root=None, charts_dir=None, evidence_dir=None):
    """Import the CN/US cases once; call init_db first. No labels/CSV/network IO.

    Missing system results stay pending with their source evidence. A published
    but invalid result aborts the entire import instead of reporting completion.
    """
    from web.database import get_connection
    source_root = gt_candidates._root(root)
    package = gt_candidates.detail(ident, root=source_root)
    run = package.get('calibration')
    run_manifest = source_root / ident / 'calibration-runs' / run['id'] / 'manifest.json' if run else None
    run_sha = _sha(_file(run_manifest)) if run_manifest else None
    if run_manifest and json.loads(_file(run_manifest)) != run:
        raise ValueError('校核记录在导入准备期间发生变化')
    comparisons = {row['case_id']: row for row in (run or {}).get('cases', [])}
    selected = [case for case in package['package']['cases'] if case.get('market') in ('A股', '美股')]
    prepared = [_prepare_case(package, case, comparisons.get(case['id']), source_root) for case in selected]
    chart_root = Path(charts_dir or config.CHARTS_DIR).resolve() / 'gt-samples'
    evidence_root = Path(evidence_dir or config.DATA_DIR / 'gt-samples').resolve()
    now = datetime.now(timezone.utc).isoformat()
    report = {'package_id': ident, 'imported': 0, 'skipped': 0, 'deleted_sources': 0,
              'stock_ids': [], 'human_labels_written': 0, 'csv_written': False,
              'source_package_sha256': package['manifest']['package_sha256']}
    created = []
    conn = get_connection(db_path)
    try:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='gt_teacher_materials'").fetchone():
            raise ValueError('请先执行init_db完成GT样本schema迁移')
        for item in prepared:
            case = item['case']
            previous = conn.execute('SELECT * FROM gt_teacher_materials WHERE package_id=? AND case_id=?', (ident, case['id'])).fetchone()
            if previous:
                if previous['stock_id'] is None:
                    report['deleted_sources'] += 1
                else:
                    report['skipped'] += 1
                    report['stock_ids'].append(previous['stock_id'])
                continue
            stock_id = str(uuid.uuid4())
            card = item['card']
            last = (card or {}).get('input_evidence', {}).get('dataset', {}).get('cutoff')
            # This application uses end_date as the frozen analysis boundary.
            # It does not mean the teacher's decision time is confirmed; that
            # independent nullable field stays in the linked source material.
            analysis_cutoff = last
            teacher = {'case': case, 'calibration': item['comparison'],
                       'sample_purpose': item['purpose']}
            evidence_path = None
            evidence_sha = None
            chart_path = None
            if card is not None:
                evidence_path = evidence_root / stock_id
                chart_path = chart_root / stock_id / 'system.png'
                for path in (evidence_path, chart_path.parent):
                    path.mkdir(parents=True, exist_ok=False)
                    created.append(path)
                files = dict(item['files'])
                for name, raw in files.items():
                    (evidence_path / name).write_bytes(raw)
                chart_path.write_bytes(item['system_chart'])
                (chart_path.parent / 'plain.png').write_bytes(item['plain_chart'])
                receipt = {'schema': 'gt-sample-frozen-input-v1', 'stock_id': stock_id,
                           'package_id': ident, 'case_id': case['id'],
                           'source_package_sha256': package['manifest']['package_sha256'],
                           'calibration_run_id': run['id'],
                           'calibration_manifest_sha256': run_sha, 'code_hashes': run.get('code_hashes', {}),
                           'sample_purpose': item['purpose'], 'dataset_sha256': card['input_evidence']['sha256'],
                           'source_csv': item['comparison']['system']['source_csv'],
                           'files': {name: _sha(raw) for name, raw in files.items()},
                           'charts': {str(chart_path): _sha(item['system_chart']),
                                      str(chart_path.parent / 'plain.png'): _sha(item['plain_chart'])}}
                receipt_raw = _json_bytes(receipt)
                (evidence_path / 'manifest.json').write_bytes(receipt_raw)
                evidence_sha = _sha(receipt_raw)
            grades = item['grades']
            from web.services.stock_names import cached_name, meaningful_name
            name = item['name']
            if not meaningful_name(name, item['symbol']):
                name = cached_name(conn, item['symbol'], item['market'])[0] or name
            conn.execute('''INSERT INTO stocks
                (id,symbol,symbol_name,market,end_date,status,score_card_json,chart_path,
                 dl_grade,pt_grade,lk_grade,sf_grade,ty_grade,dn_grade,conclusion,position_size,
                 created_at,analyzed_at,updated_at,kline_end_time,is_gt_sample,sample_purpose,
                 source_type,gt_source_key)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,'weekly-teaching',?)''',
                (stock_id, item['symbol'], name, item['market'], analysis_cutoff,
                 'completed' if card else 'pending', json.dumps(card, ensure_ascii=False) if card else None,
                 str(chart_path) if chart_path else None,
                 *[grades[key + '_grade'] for key in ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')],
                 (card or {}).get('position_reason'), (card or {}).get('position_size'),
                 now, (run or {}).get('created_at') if card else None, now, last,
                 item['purpose'], ident + '/' + case['id']))
            conn.execute('''INSERT INTO gt_teacher_materials
                (package_id,case_id,stock_id,original_stock_id,source_root,source_package_sha256,
                 calibration_run_id,calibration_manifest_sha256,materials_json,evidence_dir,
                 evidence_manifest_sha256,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                (ident, case['id'], stock_id, stock_id, str(source_root), package['manifest']['package_sha256'],
                 run['id'] if run else None,
                 run_sha,
                 json.dumps(teacher, ensure_ascii=False), str(evidence_path) if evidence_path else None,
                 evidence_sha, now))
            tag_name = '周会 ' + package['manifest']['episode']
            tag = conn.execute('SELECT id FROM tags WHERE name=?', (tag_name,)).fetchone()
            tag_id = tag['id'] if tag else str(uuid.uuid4())
            if not tag:
                conn.execute('INSERT INTO tags(id,name,created_at) VALUES (?,?,?)', (tag_id, tag_name, now))
            conn.execute('INSERT INTO stock_tags(stock_id,tag_id) VALUES (?,?)', (stock_id, tag_id))
            report['imported'] += 1
            report['stock_ids'].append(stock_id)
        if run_manifest and _sha(_file(run_manifest)) != run_sha:
            raise ValueError('导入期间校核记录发生变化，未发布混合版本')
        if gt_candidates.sha(source_root / ident / 'package.json') != package['manifest']['package_sha256']:
            raise ValueError('导入期间原案例包发生变化')
        conn.commit()
        return report
    except Exception:
        conn.rollback()
        for path in reversed(created):
            shutil.rmtree(path, ignore_errors=True)
        raise
    finally:
        conn.close()


def _linked(stock_id, db_path=None):
    from web.database import get_connection
    conn = get_connection(db_path)
    try:
        row = conn.execute('SELECT * FROM gt_teacher_materials WHERE stock_id=?', (stock_id,)).fetchone()
        stock = conn.execute('SELECT * FROM stocks WHERE id=?', (stock_id,)).fetchone()
        return (dict(row) if row else None), (dict(stock) if stock else None)
    finally:
        conn.close()


def _verified_receipt(link, stock, *, check_current=True, db_path=None):
    directory = Path(link['evidence_dir'])
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('GT冻结证据目录缺失或为符号链接')
    raw = _file(directory / 'manifest.json')
    if _sha(raw) != link['evidence_manifest_sha256']:
        raise ValueError('GT冻结证据manifest校验失败')
    receipt = json.loads(raw)
    if receipt.get('schema') != 'gt-sample-frozen-input-v1' or receipt.get('stock_id') != stock['id'] or receipt.get('package_id') != link['package_id'] or receipt.get('case_id') != link['case_id']:
        raise ValueError('GT冻结证据身份绑定失败')
    for name in ('input.csv', 'result.json'):
        if _sha(_file(directory / name)) != receipt.get('files', {}).get(name):
            raise ValueError('GT冻结证据文件SHA不一致：' + name)
    for path, digest in receipt.get('charts', {}).items():
        if _sha(_file(path)) != digest:
            raise ValueError('GT冻结图件SHA不一致')
    card = json.loads(stock.get('score_card_json') or '{}')
    if check_current:
        source = card.get('input_evidence') or {}
        dataset = source.get('dataset')
        if not isinstance(dataset, dict) or _sha(_json_bytes(dataset)) != source.get('sha256'):
            raise ValueError('GT冻结行情数据库绑定失败')
        if source['sha256'] != receipt.get('dataset_sha256'):
            from web.services.gt_inputs import verifies_revision
            if not verifies_revision(stock, receipt.get('dataset_sha256'), source['sha256'], db_path):
                raise ValueError('GT冻结行情数据库绑定失败')
    return receipt, card


def load_frozen_input(stock_id, *, db_path=None):
    """Return {frame,cutoff,period,timezone,sha256,...}, None if never frozen."""
    import pandas as pd
    link, stock = _linked(stock_id, db_path)
    if not stock:
        raise ValueError('GT样本不存在')
    if not stock.get('score_card_json'):
        return None
    card = json.loads(stock['score_card_json'])
    dataset = (card.get('input_evidence') or {}).get('dataset')
    if not dataset:
        return None
    source = card['input_evidence']
    if _sha(_json_bytes(dataset)) != source.get('sha256'):
        raise ValueError('GT冻结行情SHA不一致')
    receipt = None
    if link and link['evidence_dir']:
        receipt, card = _verified_receipt(link, stock, db_path=db_path)
    frame = pd.DataFrame(dataset['bars'])
    frame.index = pd.to_datetime(frame.pop('time'))
    if 'id' in frame:
        frame = frame.drop(columns=['id'])
    if frame.empty or not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('GT冻结行情索引无效')
    return {'frame': frame, 'cutoff': dataset['cutoff'], 'period': dataset['period'],
            'timezone': dataset.get('timezone'), 'sha256': source['sha256'],
            'csv_sha256': (receipt or {}).get('files', {}).get('input.csv'),
            'sample_purpose': stock['sample_purpose'], 'score_card': card}


def teacher_label_draft(material):
    """Prefill source text only; system grades never become teacher ratings."""
    verdict=str(material.get('verdict') or '').strip()
    if not verdict:
        return None
    def lines(value):
        return [str(v).strip() for v in (value if isinstance(value,list) else [value]) if v and str(v).strip()]
    parts=lines(material.get('reason'))
    conditions=lines(material.get('conditions'))
    if conditions:
        parts.append('适用条件：'+'；'.join(conditions))
    if material.get('qualification'):
        parts.append('资料核对说明：'+str(material['qualification']))
    source=' · '.join(str(material.get(key) or '') for key in ('source_title','case_id') if material.get(key))
    if source:
        parts.append('来源：'+source)
    if material.get('source_url'):
        parts.append('原始资料：'+str(material['source_url']))
    return {'verdict':verdict,'reason':'\n'.join(parts)}


def teacher_comparison(stock_id, *, db_path=None):
    """Read linked teacher material; broken evidence raises instead of passing."""
    link, stock = _linked(stock_id, db_path)
    if not link:
        return None
    package = gt_candidates.detail(link['package_id'], root=link['source_root'])
    if package['manifest']['package_sha256'] != link['source_package_sha256']:
        raise ValueError('GT老师资料与原包SHA绑定失败')
    materials = json.loads(link['materials_json'])
    case, row = materials['case'], materials.get('calibration') or {}
    original = None
    if case not in package['package']['cases'] or case['id'] != link['case_id']:
        raise ValueError('GT老师案例与原包内容不一致')
    if link['calibration_run_id']:
        manifest = Path(link['source_root']) / link['package_id'] / 'calibration-runs' / link['calibration_run_id'] / 'manifest.json'
        if _sha(_file(manifest)) != link['calibration_manifest_sha256']:
            raise ValueError('GT老师校核记录SHA不一致')
        original = gt_candidates._load_calibration(manifest.parent.parent.parent,
                    link['source_package_sha256'], package['package']['cases'], link['calibration_run_id'])
        if row and row not in original['cases']:
            raise ValueError('GT老师校核记录内容不一致')
    advice = row.get('teacher_advice') or {}
    system = copy.deepcopy(row.get('system') or {})
    if link['evidence_dir']:
        # The teacher comparison is an immutable earlier run. Current analysis
        # may legitimately be edited/recomputed without erasing that history.
        receipt, _ = _verified_receipt(link, stock, check_current=False)
        system['result_sha256'] = receipt['files']['result.json']
    for kind in ('frame', 'audio'):
        gt_candidates.asset(link['package_id'], link['case_id'], kind, root=link['source_root'])
    base = '/api/gt-candidates/' + link['package_id']
    run_id = link['calibration_run_id']
    if system:
        system.update(chart_url=(f'{base}/calibration/{run_id}/cases/{link["case_id"]}/charts/system' if run_id else None),
                      plain_chart_url=(f'{base}/calibration/{run_id}/cases/{link["case_id"]}/charts/plain' if run_id else None))
    reasons = advice.get('reason') or case.get('reasons') or []
    material = {'source_title': package['manifest']['episode'] + '周会',
            'source_date': package['manifest']['episode'],
            'source_url': f'/annotations/candidates/{link["package_id"]}?scope=cn-us#{link["case_id"]}',
            'package_id': link['package_id'], 'case_id': link['case_id'],
            'comparison_run_id': link['calibration_run_id'],
            'comparison_created_at': original.get('created_at') if original else None,
            'verdict': advice.get('verdict') or case.get('teacher_conclusion_from_existing_ASR'),
            'reason': [reasons] if isinstance(reasons, str) else reasons,
            'qualification': advice.get('qualification') or case.get('ASR_quotation_status'),
            'conditions': case.get('experience_conditions') or [],
            'frame_url': f'{base}/cases/{link["case_id"]}/assets/frame',
            'audio_url': f'{base}/cases/{link["case_id"]}/assets/audio',
            'comparison': row.get('comparison') or {'status': '尚无系统校核', 'notes': []},
            'blockers': list(dict.fromkeys((row.get('blockers') or []) + (case.get('additional_limits') or []) + (case.get('GT_qualification', {}).get('blind_limit') or []))),
            'time': {'teacher_decision_time': case.get('market_cutoff_time'),
                     'calibration_cutoff': row.get('cutoff'), 'time_basis': row.get('time_basis'),
                     'input_last': system.get('input_last'),
                     'timezone': (system.get('source_csv') or {}).get('timezone'),
                     'period': (system.get('source_csv') or {}).get('period') or case.get('period')},
            'system': system, 'sample_purpose': stock['sample_purpose'],
            'frozen_replay_available': bool(link['evidence_dir'])}
    material['label_draft'] = teacher_label_draft(material)
    return material
