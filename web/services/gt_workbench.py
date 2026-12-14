"""只读 GT 工作台，build_workbench 返回普通字典。

mode/q/market/sample/release 保留查询（空选择解析为默认值），active_release、
releases 为活动 SHA 和可选 SHA 列表。samples/selected 为样本摘要列表和选中项
(id,symbol,symbol_name,market,kline_end_time)，未匹配时 selected=None。
status/message 表示冻结输入状态，snapshot 为共享小时证据或 None。
left/right 为 V1、V2 或自检 V1 面板，隐藏时 None。
面板有 version/release/status/message/entry/grades/pt_band/criteria，entry 为
entry_context，grades 和 criteria 按小写维度索引，pt_band=[low,high]。
status 取 ok/missing/uncomputed/failed，未选中为 not_found。
rows 按 dims 排序，每项 dim/left/right/grade/criterion，比较值 same/different/missing。
differences 为已证差异列表，first_diff 为首项或 None，含 dim/field/left/right。
comparison 为 same/different/missing/disabled。C 不参与判差。

D 适配器返回 None 或 dict(stock_id,input_sha,source_sha,cutoff,version,
release,entry,grades)，version 为 V2，release 为独立发行 SHA，
entry 必须完整，grades 可部分提供，可选 pt_band 和 criteria（各维判据文本）。
"""
from contextlib import closing
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path
import re
import sqlite3

from web import config
from web.services import chart_coordinates, gt_ai_labels as ai, gt_holdout
from web.services import gt_inputs, gt_rating_basis, gt_rating, gt_rating_display, gt_rule_versions

DIMS = ('pt', 'dl', 'lk', 'sf', 'ty', 'dn')
SHA = re.compile('[0-9a-f]{64}')
INVALID = (ValueError, TypeError, LookupError, AttributeError, OverflowError)


def _references(conn, page):
    sample, version = page['sample'], page['ai_version']
    try:
        page['legacy'] = ai.read_legacy(conn, sample)
    except sqlite3.Error:
        page['legacy'] = dict(source='legacy', labels=None, entry=None, version=None,
                              model=None, prompt_version=None, prompt_sha=None, rules_sha=None,
                              message='历史 labels 表缺失或读取失败')
    if not version:
        return
    members = None
    for side, panel in (('v1', page['left']), ('v2', page['right'])):
        if panel is None or (side == 'v2' and page['mode'] == 'self'):
            continue
        if not panel['entry']:
            page[side] = dict(source='ai', stock_id=sample, version=version, attempts=[],
                              status='missing_evidence')
            continue
        if members is None:
            try:
                members = gt_holdout.membership()
            except (OSError, ValueError, LookupError, TypeError):
                members = []
        try:
            page[side] = ai.read_reference(conn, sample, version, panel['entry'], holdout=members)
        except sqlite3.Error as exc:
            status = 'missing_evidence' if 'no such table' in str(exc) else 'failed'
            page[side] = dict(source='ai', stock_id=sample, version=version, attempts=[],
                              status=status, reason='资格或 AI 数据表缺失或读取失败')


def read_v2(conn, stock, snapshot):
    return None


def _require(condition):
    if not condition:
        raise ValueError('证据不匹配')


def _panel(version, status, message, release=None):
    return dict(version=version, release=release, status=status, message=message,
                entry=None, grades={}, pt_band=None, criteria={})


def _source(snapshot):
    original = (snapshot.get('historical_source') or {}).get('original_frozen_sha256',
                                                             snapshot['sha256'])
    _require(SHA.fullmatch(original))
    return original


def _binding(stock, snapshot):
    return dict(stock_id=stock['id'], input_sha=snapshot['sha256'],
                source_sha=_source(snapshot), cutoff=stock['kline_end_time'])


def _valid_band(band):
    return (isinstance(band, list) and len(band) == 2
            and all(type(x) in (int, float) and isfinite(x) for x in band)
            and 0 < band[0] <= band[1])


def _pt_mark(marks, pred):
    try:
        mark = marks['pt']
        if isinstance(mark, (list, tuple)):
            start, end, low, high = mark
            if (type(start) is type(end) is int and 0 <= start <= end <= pred['bar']
                    and _valid_band([low, high])):
                return list(mark)
    except INVALID:
        pass
    return None


def _optional_basis(snapshot, result):
    pred = result['prediction']
    passing = pred['grades']['pt'] in ('S', 'A', 'B')
    formal = None
    if passing:
        try:
            coords = chart_coordinates.read(config.CHARTS_DIR, snapshot, pred,
                                            result['release'], gt=True)
            formal = _pt_mark(coords, pred)
        except Exception:
            # Optional display evidence must never invalidate the saved prediction.
            pass
    try:
        basis = gt_rating_basis.saved(config.CHARTS_DIR, snapshot, result)
    except Exception:
        basis = None
    if not isinstance(basis, dict):
        basis = {}
    lines = basis.get('lines')
    display = {k: v for k, v in lines.items()
               if k in DIMS and isinstance(v, str) and v.strip()} if isinstance(lines, dict) else {}
    marks = [m for m in (formal, _pt_mark(result.get('marks'), pred),
                         _pt_mark(basis.get('marks'), pred)) if m]
    bands = [m[2:] for m in marks]
    bands.extend(b for b in (result.get('pt_band'), pred.get('pt_band')) if _valid_band(b))
    if passing and (any(m != marks[0] for m in marks) or any(b != bands[0] for b in bands)):
        return None, display, '正式 PT 价带证据冲突'
    if not bands or pred['grades']['pt'] == '不适用':
        return None, display, '缺少正式 PT 价带证据' if passing else ''
    return bands[0], display, ''


def _saved(conn, stock, snapshot, release):
    binding = _binding(stock, snapshot)
    row = conn.execute('''SELECT * FROM gt_current_ratings
        WHERE stock_id=? AND release=? AND input_sha=?''',
        (stock['id'], release, snapshot['sha256'])).fetchone()
    if row is None:
        return None
    _require(all(row[k] == v for k, v in binding.items()))
    result = json.loads(row['result_json'], object_pairs_hook=gt_rating._unique_object)
    pred = result['prediction']
    context = gt_rating_display.entry_context(snapshot, pred)
    _require(result['record'] == context['entry_sha'] and result['release'] == release)
    expected = dict(binding, release=release, version='V1', entry_sha=context['entry_sha'],
                    direction=context['direction'], entry_time=context['time'])
    for obj in (result, pred):
        for key, value in expected.items():
            _require(obj.get(key, value) == value)
        _require(obj.get('entry', context) == context and not obj.get('error'))
    grades = pred['grades']
    _require(set(grades) == set(DIMS))
    _require(result['grades'] == {k + '_grade': v for k, v in grades.items()})
    card = result.get('score_card', {})
    _require(card.get('analysis_direction', context['direction']) == context['direction'])
    for dim, value in grades.items():
        _require(card.get(dim + '_result', {}).get('score', value) == value)
    band, lines, message = _optional_basis(snapshot, result)
    return dict(binding, version='V1', release=release, entry=context, grades=grades,
                pt_band=band, criteria=result.get('criteria', {}), lines=lines, message=message)


def _checked(raw, version, stock, snapshot, releases):
    _require(raw['version'] == version and SHA.fullmatch(raw['release']))
    _require(version == 'V1' or raw['release'] not in releases)
    _require(all(raw[k] == v for k, v in _binding(stock, snapshot).items()))
    entry = raw['entry']
    _require(type(entry['bar_number']) is int)
    pred = dict(bar=entry['bar_number'] - 1, direction=entry['direction'],
                entry_sha=entry['entry_sha'])
    _require(entry == gt_rating_display.entry_context(snapshot, pred))
    grades = raw['grades']
    criteria = raw.get('criteria', {})
    _require(isinstance(grades, dict) and isinstance(criteria, dict))
    _require(set(grades) | set(criteria) <= set(DIMS))
    for dim, grade in grades.items():
        allowed = ('1st', '2nd', '3rd') if dim == 'sf' else ('S', 'A', 'B', 'C')
        if version == 'V1':
            allowed += ('待定', '未形成', '证据不足')
        _require(grade in (*allowed, '不适用'))
    _require(all(isinstance(v, str) and v.strip() for v in criteria.values()))
    band = raw.get('pt_band')
    if band is not None:
        _require(_valid_band(band))
    _require(grades or criteria or band)
    _require(band is None or grades.get('pt') != '不适用')
    return dict(version=version, release=raw['release'], status='ok', message='',
                entry=entry, grades=grades, criteria=criteria, pt_band=band)


def _read(conn, page, version):
    stock, snapshot = page['selected'], page['snapshot']
    release = page['release'] if version == 'V1' else None
    if snapshot is None:
        return _panel(version, page['status'], page['message'], release)
    try:
        if version == 'V1':
            _require(release and release in page['releases'])
            raw = _saved(conn, stock, snapshot, release)
        else:
            raw = read_v2(conn, stock.copy(), deepcopy(snapshot))
        if raw is None:
            return _panel(version, 'uncomputed', '未计算', release)
        if raw.get('error') or raw.get('status') == 'failed':
            return _panel(version, 'failed', '回执报告失败', release)
        _require(raw.get('status', 'ok') == 'ok')
        panel = _checked(raw, version, stock, snapshot, page['releases'])
        if version == 'V1':
            panel['_lines'] = raw['lines']
            panel['message'] = raw['message']
        return panel
    except INVALID:
        return _panel(version, 'missing', '回执缺证或校验不通过', release)
    except Exception:
        return _panel(version, 'failed', '回执读取失败', release)


def _compare(page):
    left, right = page['left'], page['right']
    differences = page['differences']

    def compare(dim, field, a, b):
        if a is None or b is None or (field == 'grade' and '证据不足' in (a, b)):
            return 'missing'
        if a == b:
            return 'same'
        differences.append(dict(dim=dim, field=field, left=a, right=b))
        return 'different'

    missing = compare('entry', 'entry', left['entry'], right['entry']) == 'missing'
    for dim in DIMS:
        a, b = left['grades'].get(dim), right['grades'].get(dim)
        if dim == 'pt':
            criterion = compare(dim, 'pt_band', left['pt_band'], right['pt_band'])
            if dim in left['criteria'] or dim in right['criteria']:
                detail = compare(dim, 'criteria', left['criteria'].get(dim), right['criteria'].get(dim))
                missing |= detail == 'missing'
                if detail == 'different':
                    criterion = detail
        else:
            criterion = compare(dim, 'criteria', left['criteria'].get(dim), right['criteria'].get(dim))
        grade = compare(dim, 'grade', a, b)
        page['rows'].append(dict(dim=dim, left=a, right=b, grade=grade, criterion=criterion))
        missing |= 'missing' in (grade, criterion)
    page['first_diff'] = differences[0] if differences else None
    page['comparison'] = 'different' if differences else 'missing' if missing else 'same'


def build_workbench(database, *, mode='compare', sample='', q='', market='', release='', ai_version=''):
    if mode not in ('compare', 'self', 'v2'):
        raise ValueError('未知工作台模式')
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('BEGIN')
        active = gt_rating.active_view_release(conn)
        releases = [active] if active else []
        for (sha,) in conn.execute('SELECT DISTINCT release FROM gt_current_ratings ORDER BY release'):
            if isinstance(sha, str) and SHA.fullmatch(sha) and sha != active:
                releases.append(sha)
        samples = [dict(row) for row in conn.execute('''
            SELECT id,symbol,symbol_name,market,kline_end_time FROM stocks
            WHERE is_gt_sample=1 AND (?='' OR market=?)
            AND instr(lower(symbol || ' ' || coalesce(symbol_name,'') || ' ' || id),lower(?))>0
            ORDER BY symbol,market,kline_end_time DESC,id''', (market, market, q.strip()))]
        selected = next((s for s in samples if not sample or s['id'] == sample), None)
        page = dict(mode=mode, sample=selected['id'] if selected else sample, q=q, market=market,
                    release=release or active, active_release=active, releases=releases,
                    samples=samples, selected=selected, status='not_found', message='未找到样本',
                    snapshot=None, structure_preview=None, left=None, right=None, dims=list(DIMS),
                    ai_version=ai_version if ai_version.strip() else '', v1=None, v2=None,
                    legacy=None, ai_config=None, ai_versions=[], ai_message='',
                    rows=[], differences=[], first_diff=None, comparison='disabled')
        try:
            page['ai_versions'] = ai.list_versions(conn)
            page['ai_config'] = next((v for v in page['ai_versions'] if v['version'] == ai_version), None)
            if not page['ai_versions']:
                page['ai_message'] = 'AI 版本表缺失或暂无注册版本'
            elif page['ai_version'] and not page['ai_config']:
                page['ai_message'] = '未知 AI 版本'
        except sqlite3.Error:
            page['ai_message'] = 'AI 版本表读取失败'
        if not selected:
            return page
        try:
            snapshot = gt_rule_versions.snapshot_from_connection(conn, selected['id'])
            ds = snapshot['dataset']
            _require(ds['cutoff'] == selected['kline_end_time'] and ds['period'] == '1h')
            _require(gt_rating_display.market_digest(ds) == snapshot['sha256'])
            source = _source(snapshot)
            if source != snapshot['sha256']:
                card = conn.execute('SELECT score_card_json FROM stocks WHERE id=?',
                                    (selected['id'],)).fetchone()[0]
                original = gt_inputs.original_evidence(dict(selected, score_card_json=card))
                if (original.get('dataset') or {}).get('period') != '1h':
                    prepared = conn.execute(
                        'SELECT evidence_json FROM gt_analysis_inputs WHERE stock_id=? '
                        'AND cutoff=? AND original_sha256 IS ?',
                        (selected['id'], ds['cutoff'], original.get('sha256'))).fetchone()
                    original = json.loads(prepared[0])
                _require(original['sha256'] == source)
            page.update(snapshot=snapshot, status='ok', message='')
        except INVALID:
            page.update(status='missing', message='冻结小时行情缺证或校验不通过')
        except Exception:
            page.update(status='failed', message='冻结行情读取失败')
        if mode != 'v2':
            page['left'] = _read(conn, page, 'V1')
        page['right'] = deepcopy(page['left']) if mode == 'self' else _read(conn, page, 'V2')
        if mode != 'v2':
            _compare(page)
            left, right = page['left'], page['right']
            if mode == 'compare' and left['status'] == right['status'] == 'ok':
                missing = []
                for row in page['rows']:
                    dim = row['dim']
                    if row['grade'] == 'missing':
                        missing.append(dim.upper() + ' 评级')
                    if dim == 'pt':
                        if left['pt_band'] is None or right['pt_band'] is None:
                            missing.append('PT 价带')
                        if ('pt' in left['criteria']) != ('pt' in right['criteria']):
                            missing.append('PT 判据')
                    elif row['criterion'] == 'missing':
                        missing.append(dim.upper() + ' 判据')
                page['missing_items'] = missing
                page['matched_grades'] = sum(row['grade'] == 'same' for row in page['rows'])
            # Saved explanations are for display only, never rule comparisons.
            for panel in (page['left'], page['right']):
                lines = panel.pop('_lines', {})
                if not panel['criteria']:
                    panel['criteria'] = lines
        _references(conn, page)
        if mode in ('compare', 'v2') and page['snapshot'] and page['release'] in releases:
            from .gt_structure_preview import preview
            page['structure_preview'] = preview(conn, selected, page['snapshot'], page['release'])
        return page
