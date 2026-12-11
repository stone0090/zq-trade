"""Immutable, local teaching candidates. Does not write stocks, labels or CSV."""
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock
from web import config

SCHEMA = 'weekly-teacher-cases-review-v1'
IDENT = re.compile(r'[A-Za-z0-9_-]{1,100}')


class CalibrationError(ValueError):
    """Published calibration evidence is invalid; never report it as an empty run."""


def _root(root=None):
    return Path(root if root is not None else config.DATA_DIR / 'gt-candidates').resolve()


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _checked_ref(ref, suffix):
    if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
        raise ValueError('缺少原始证据文件引用')
    path = Path(ref['path'])
    if not path.is_absolute() or not path.is_file() or path.suffix.lower() != suffix:
        raise ValueError('证据路径或文件类型无效')
    if sha(path) != ref.get('sha256'):
        raise ValueError('原始证据SHA不一致：' + str(path))
    if suffix == '.png' and path.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('原帧不是PNG')
    return path


def _validate(package):
    if not isinstance(package, dict) or package.get('schema') != SCHEMA:
        raise ValueError('不支持的待复核案例包schema')
    episode = package.get('episode')
    if not isinstance(episode, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', episode):
        raise ValueError('案例期次无效')
    cases = package.get('cases')
    if not isinstance(cases, list) or not cases or package.get('case_count') != len(cases):
        raise ValueError('案例数量声明不一致')
    ids = [case.get('id') for case in cases if isinstance(case, dict)]
    if len(ids) != len(cases) or any(not isinstance(i, str) or not IDENT.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('案例ID缺失、重复或无效')
    # This importer has no approval workflow and cannot carry approved labels.
    if package.get('formal_GT_approved_count', 0) != 0 or package.get('blind_ready_count', 0) != 0:
        raise ValueError('此入口仅接收未批准的教学候选')
    for case in cases:
        qualification = case.get('GT_qualification') or {}
        if qualification.get('formal_GT_approved') is True or qualification.get('blind_test_ready') is True:
            raise ValueError('此入口不能接收正式GT或盲测就绪声明')
    return cases


def _evaluation(path, package_sha, ids):
    if path is None:
        return None
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(value, dict) or value.get('schema') != 'gt-candidate-visual-evaluation-v1' or value.get('package_sha256') != package_sha:
        raise ValueError('画面评价未绑定当前原案例包SHA')
    rows = value.get('cases')
    if not isinstance(rows, list):
        raise ValueError('画面评价cases必须为列表')
    found = [row.get('case_id') for row in rows if isinstance(row, dict)]
    if len(found) != len(rows) or len(set(found)) != len(found) or not set(found).issubset(ids):
        raise ValueError('画面评价案例ID无效或重复')
    return value


def import_package(path, root=None, evaluation_path=None):
    """Import one frozen package plus PNG/M4A assets; repeated identical import is a no-op."""
    path = Path(path)
    if not path.is_absolute() or not path.is_file():
        raise ValueError('原包必须是已存在的本地绝对路径')
    raw = path.read_bytes()
    package_sha = hashlib.sha256(raw).hexdigest()
    package = json.loads(raw)
    cases = _validate(package)
    evaluation = _evaluation(evaluation_path, package_sha, {c['id'] for c in cases})
    evidence = []
    for case in cases:
        frame = _checked_ref(case.get('original_frame'), '.png')
        audio_ref = (case.get('local_evidence') or {}).get('audio_clip_receipt')
        audio = _checked_ref(audio_ref, '.m4a')
        for kind, source, ref in [('frame', frame, case['original_frame']), ('audio', audio, audio_ref)]:
            evidence.append({'case_id': case['id'], 'kind': kind,
                             'name': case['id'] + ('.png' if kind == 'frame' else '.m4a'),
                             'source': str(source), 'sha256': ref['sha256']})
    directory = _root(root)
    directory.mkdir(parents=True, exist_ok=True)
    ident = package['episode'] + '-' + package_sha[:12]
    destination = directory / ident
    with FileLock(str(directory / '.import.lock')):
        if destination.exists():
            result = detail(ident, root=directory)
            existing = result.get('evaluation')
            if evaluation is not None and existing != evaluation:
                raise ValueError('已导入包不可覆盖评价；请另存新版本')
            for item in result['manifest']['assets']:
                asset(ident, item['case_id'], item['kind'], root=directory)
            return {**result, 'already_imported': True}
        temporary = Path(tempfile.mkdtemp(prefix='.import-', dir=directory))
        try:
            (temporary / 'assets').mkdir()
            (temporary / 'package.json').write_bytes(raw)
            for item in evidence:
                target = temporary / 'assets' / item['name']
                shutil.copyfile(item['source'], target)
                if sha(target) != item['sha256']:
                    raise ValueError('复制期间原证据变化')
            if evaluation is not None:
                (temporary / 'evaluation.json').write_text(json.dumps(evaluation, ensure_ascii=False, indent=2), encoding='utf-8')
            manifest = {'schema': 'local-gt-candidate-import-v1', 'id': ident,
                        'source_package': str(path), 'package_sha256': package_sha,
                        'episode': package['episode'], 'case_count': len(cases),
                        'assets': evidence, 'evaluation_sha256': sha(temporary / 'evaluation.json') if evaluation else None,
                        'imported_at': datetime.now(timezone.utc).isoformat(),
                        'formal_GT_approved_count': 0, 'blind_ready_count': 0,
                        'ohlc_redrawn': False}
            (temporary / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
            temporary.rename(destination)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    return {**detail(ident, root=directory), 'already_imported': False}


def _directory(ident, root):
    if not isinstance(ident, str) or not IDENT.fullmatch(ident):
        raise ValueError('案例包ID无效')
    directory = _root(root) / ident
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('待复核案例包不存在')
    return directory


def detail(ident, root=None):
    directory = _directory(ident, root)
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    raw = (directory / 'package.json').read_bytes()
    if manifest.get('id') != ident or hashlib.sha256(raw).hexdigest() != manifest.get('package_sha256'):
        raise ValueError('已导入原包SHA不一致')
    package = json.loads(raw)
    cases = _validate(package)
    evaluation = None
    if manifest.get('evaluation_sha256'):
        evaluation_file = directory / 'evaluation.json'
        if sha(evaluation_file) != manifest['evaluation_sha256']:
            raise ValueError('画面评价SHA不一致')
        evaluation = _evaluation(evaluation_file, manifest['package_sha256'], {c['id'] for c in cases})
    calibration = _load_calibration(directory, manifest['package_sha256'], cases)
    return {'id': ident, 'manifest': manifest, 'package': package,
            'evaluation': evaluation, 'case_count': len(cases),
            'categories': dict(Counter(c.get('case_category', '未分类') for c in cases)),
            'formal_GT_approved_count': 0, 'blind_ready_count': 0,
            'calibration': calibration,
            'ohlc_redrawn': bool(calibration and any(c.get('system') for c in calibration['cases']))}


def _calibration_chart(directory, row, kind):
    system = row.get('system')
    if not isinstance(system, dict):
        raise CalibrationError('该案例没有系统重绘图')
    record = system.get('chart' if kind == 'system' else 'plain_chart')
    expected = row['case_id'] + '_' + kind + '.png'
    if not isinstance(record, dict) or record.get('name') != expected or not re.fullmatch(r'[a-f0-9]{64}', str(record.get('sha256', ''))):
        raise CalibrationError('校核图件名称或SHA无效：' + row['case_id'])
    path = directory / expected
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(directory.resolve()):
        raise CalibrationError('校核图件缺失、符号链接或路径越界：' + expected)
    if sha(path) != record['sha256']:
        raise CalibrationError('校核图件SHA不一致：' + expected)
    with path.open('rb') as handle:
        if handle.read(8) != b'\x89PNG\r\n\x1a\n':
            raise CalibrationError('校核图件不是PNG：' + expected)
    return path


def _load_calibration(directory, package_sha, package_cases, run_id=None):
    """Read published runs; latest means greatest timezone-qualified created_at."""
    runs = directory / 'calibration-runs'
    if runs.is_symlink():
        raise CalibrationError('校核运行根目录不允许符号链接')
    if not runs.exists():
        if run_id is not None:
            raise ValueError('校核运行不存在')
        return None
    if not runs.is_dir():
        raise CalibrationError('校核运行目录无效')
    if run_id is not None and (not isinstance(run_id, str) or not IDENT.fullmatch(run_id)):
        raise ValueError('校核运行ID无效')
    case_map = {c['id']: c for c in package_cases}
    candidates = [runs / run_id] if run_id is not None else [p for p in runs.iterdir() if not p.name.startswith('.')]
    loaded = []
    for current in candidates:
        try:
            if current.is_symlink() or not current.is_dir() or not IDENT.fullmatch(current.name):
                raise CalibrationError('校核运行目录无效或存在符号链接：' + current.name)
            source = current / 'manifest.json'
            if source.is_symlink() or not source.is_file():
                raise CalibrationError('校核manifest缺失或为符号链接：' + current.name)
            run = json.loads(source.read_text(encoding='utf-8'))
            if not isinstance(run, dict) or run.get('schema') != 'gt-calibration-run-v1' or run.get('id') != current.name:
                raise CalibrationError('校核manifest的schema或ID无效：' + current.name)
            if run.get('source_package_sha256') != package_sha:
                raise CalibrationError('校核manifest未绑定当前原包SHA：' + current.name)
            if run.get('scope') != 'cn-us' or not isinstance(run.get('summary'), dict):
                raise CalibrationError('校核manifest范围或摘要无效：' + current.name)
            stamp = datetime.fromisoformat(run['created_at'].replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                raise CalibrationError('校核运行时间缺少时区：' + current.name)
            rows = run.get('cases')
            if not isinstance(rows, list) or not rows:
                raise CalibrationError('校核案例列表为空或无效：' + current.name)
            ids = []
            for row in rows:
                if not isinstance(row, dict) or row.get('case_id') not in case_map:
                    raise CalibrationError('校核案例不属于当前原包：' + current.name)
                case_id = row['case_id']
                ids.append(case_id)
                source_market = {'A股': 'cn', '美股': 'us'}.get(case_map[case_id].get('market'))
                if row.get('market') not in ('cn', 'us') or source_market != row['market']:
                    raise CalibrationError('校核案例市场超出A股美股范围或与原包冲突：' + case_id)
                if not isinstance(row.get('comparison_status'), str) or not isinstance(row.get('teacher_advice'), dict) or not isinstance(row.get('comparison'), dict) or not isinstance(row.get('blockers'), list):
                    raise CalibrationError('校核案例状态/老师依据/比较/限制字段缺失：' + case_id)
                if row.get('system') is not None:
                    if not isinstance(row['system'], dict):
                        raise CalibrationError('校核系统结果无效：' + case_id)
                    for kind in ('system', 'plain'):
                        _calibration_chart(current, row, kind)
            if len(ids) != len(set(ids)):
                raise CalibrationError('校核案例ID重复：' + current.name)
            loaded.append((stamp, current.name, run))
        except CalibrationError:
            raise
        except (ValueError, KeyError, OSError, TypeError, AttributeError) as error:
            raise CalibrationError('读取校核资料失败：' + current.name + '；' + str(error)) from error
    return max(loaded, key=lambda item: (item[0], item[1]))[2] if loaded else None


def calibration_asset(ident, run_id, case_id, kind, root=None):
    if kind not in ('system', 'plain') or not isinstance(case_id, str) or not IDENT.fullmatch(case_id):
        raise ValueError('校核案例ID或图表类型无效')
    directory = _directory(ident, root)
    result = detail(ident, root=root)
    run = _load_calibration(directory, result['manifest']['package_sha256'], result['package']['cases'], run_id=run_id)
    rows = [c for c in run['cases'] if c['case_id'] == case_id]
    if len(rows) != 1 or rows[0].get('system') is None:
        raise ValueError('该案例没有校核重绘图')
    return _calibration_chart(directory / 'calibration-runs' / run_id, rows[0], kind)


def listing(root=None):
    directory = _root(root)
    if not directory.exists():
        return []
    result = []
    for child in sorted(directory.iterdir(), reverse=True):
        if child.name.startswith('.') or not child.is_dir():
            continue
        item = detail(child.name, root=directory)
        result.append({k: v for k, v in item.items() if k not in ('package', 'evaluation')})
    return result


def scoped_view(result, scope='all'):
    """Select the current review scope without changing the frozen source packet."""
    if scope not in ('all', 'cn-us'):
        raise ValueError('案例范围无效')
    cases = result['package']['cases']
    visible = [c for c in cases if scope == 'all' or c.get('market') in ('A股', '美股')]
    evaluations = {r['case_id']: r for r in (result.get('evaluation') or {}).get('cases', [])}
    selected = [evaluations[c['id']] for c in visible if c['id'] in evaluations]
    fits = Counter(r.get('expected_fit') for r in selected)
    holding = sum(str(c.get('case_category', '')).startswith('持仓') for c in visible)
    visible_ids = {c['id'] for c in visible}
    calibration_cases = [c for c in (result.get('calibration') or {}).get('cases', []) if c['case_id'] in visible_ids]
    summary = {
        'conclusion': ((result.get('evaluation') or {}).get('summary') or {}).get('conclusion', '逐案校核尚未完成。'),
        'counts': {
            '当前范围案例': len(visible), '开仓或条件讨论': len(visible) - holding,
            '持仓动作（单独校核）': holding, '本轮暂不参与': len(cases) - len(visible),
            '已逐图检查': len(selected), '图形与教学理由较直观': fits['teaching_only'],
            '需补局部图或固定判断时点': fits['needs_reframe'], '关键资料不足': fits['insufficient'],
            '原始包尚未填写精确行情截止': sum(c.get('market_cutoff_time') is None for c in visible),
            '原始包周期未确认': sum(c.get('period') is None for c in visible),
            '已完成真实OHLC重绘': sum(c.get('system') is not None for c in calibration_cases),
            '本轮已定位收线分支': sum(c.get('comparison_status') == '已定位所指小时收线分支' for c in calibration_cases),
        },
    }
    return {**result, 'view_scope': scope, 'visible_cases': visible,
            'visible_case_count': len(visible), 'excluded_case_count': len(cases) - len(visible),
            'visible_categories': dict(Counter(c.get('case_category', '未分类') for c in visible)),
            'visible_calibration_cases': calibration_cases,
            'visible_evaluation_summary': summary}


def asset(ident, case_id, kind, root=None):
    if not isinstance(case_id, str) or not IDENT.fullmatch(case_id) or kind not in ('frame', 'audio'):
        raise ValueError('证据ID或类型无效')
    directory = _directory(ident, root)
    result = detail(ident, root=root)
    matches = [a for a in result['manifest']['assets'] if a.get('case_id') == case_id and a.get('kind') == kind]
    if len(matches) != 1:
        raise ValueError('案例证据不存在')
    record = matches[0]
    expected = case_id + ('.png' if kind == 'frame' else '.m4a')
    if record.get('name') != expected:
        raise ValueError('证据路径无效')
    path = directory / 'assets' / expected
    if path.is_symlink() or not path.resolve().is_relative_to((directory / 'assets').resolve()) or not path.is_file() or sha(path) != record.get('sha256'):
        raise ValueError('证据文件缺失或SHA不一致')
    return path
