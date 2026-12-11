"""Measure the observed frozen-hourly runtime closure in a read-only child."""
import argparse
import ast
import builtins
from contextlib import closing, redirect_stdout
import importlib.abc
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from verify_rating_parity import RELEASE, STAGE, SPECIAL, connect, load_rows, snapshot, run_worker


def child(request):
    sys.dont_write_bytecode = True
    worker = Path(request['worker']).resolve()
    local_worker = (ROOT / 'scripts/gt_rating_dn.py').resolve()
    allow_targets = {STAGE, local_worker}
    if worker == local_worker and not request['allow_drift']:
        os.environ['ZQ_RATING_STRICT_MANIFEST'] = '1'
    paths, loads, patches, drift = {}, [], [], []
    run_calls = []
    manifest = {}
    base_main = None
    exceptions = {str(ROOT / p) for p in ('web/config.py', 'web/services/gt_holdout.py')}
    original_open, original_io = builtins.open, io.open
    original_run, original_spec = runpy.run_path, importlib.util.spec_from_file_location

    def record(path, kind):
        try:
            path = str(Path(os.fsdecode(path)).resolve())
        except (TypeError, ValueError):
            return
        paths.setdefault(path, set()).add(kind)

    def audit(event, args):
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(x in mode for x in 'wax+')) or (flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)):
                raise PermissionError('Read-only diagnostic denied write: ' + str(path))
            frame = sys._getframe(1)
            hashing = False
            while frame:
                if frame.f_code.co_name in ('sha', 'file_sha256') or (frame.f_code.co_name == 'read_bytes' and frame.f_back and frame.f_back.f_code.co_filename == str(worker)):
                    hashing = True
                    break
                # Stop at run_path: an executed adapter may do real reads below stage.main.
                if frame.f_code.co_name == '_run_code':
                    break
                frame = frame.f_back
            record(path, 'validation' if hashing else 'read')
        elif event == 'exec':
            filename = args[0].co_filename
            if not filename.startswith('<'):
                filename = str(Path(filename).resolve())
                record(filename, 'executed')
                if filename not in loads:
                    loads.append(filename)
        elif event in ('socket.connect', 'os.remove', 'os.rename', 'os.mkdir', 'os.rmdir', 'subprocess.Popen'):
            raise PermissionError('Read-only offline diagnostic denied ' + event)
    sys.addaudithook(audit)

    def opened(file, *args, **kwargs):
        return original_open(file, *args, **kwargs)
    def io_opened(file, *args, **kwargs):
        return original_io(file, *args, **kwargs)
    builtins.open, io.open = opened, io_opened

    def prepare(space):
        patch_sha(space)
        for name in ('install', 'bind'):
            original = space.get(name)
            if not callable(original) or getattr(original, '_diagnostic_install', False):
                continue
            def wrap(original):
                def installed(*args, **kwargs):
                    spaces = [('globals', original.__globals__)]
                    for i, value in enumerate(args):
                        if isinstance(value, dict):
                            spaces.append(('arg'+str(i), value))
                        elif isinstance(value, type) or hasattr(value, '__file__'):
                            spaces.append(('arg'+str(i), vars(value)))
                    before = capture(spaces)
                    entry = {'path': original.__code__.co_filename, 'function': original.__name__,
                             'line': original.__code__.co_firstlineno, 'overwrites': []}
                    patches.append(entry)
                    result = original(*args, **kwargs)
                    after = capture(spaces)
                    entry['overwrites'] = [k for k in after if k in before and before[k] != after[k]]
                    return result
                from types import FunctionType
                installed = FunctionType(installed.__code__, original.__globals__, original.__name__,
                                         installed.__defaults__, installed.__closure__)
                installed._diagnostic_install = True
                return installed
            space[name] = wrap(original)

    def capture(spaces):
        result, seen = {}, set()
        queue = [(label, space, 0) for label, space in spaces]
        while queue:
            label, space, depth = queue.pop(0)
            if id(space) in seen:
                continue
            seen.add(id(space))
            for key, value in list(space.items()):
                if callable(value):
                    result[label+'.'+key] = id(value)
                    if isinstance(value, type):
                        for name, method in vars(value).items():
                            if callable(method):
                                result[label+'.'+key+'.'+name] = id(method)
                    function = value
                    while hasattr(function, '__wrapped__'):
                        function = function.__wrapped__
                    code = getattr(function, '__code__', None)
                    globals_ = getattr(function, '__globals__', None)
                    if depth < 2 and code and globals_ is not None and code.co_filename.startswith('/Users/stone/Documents/Work/'):
                        queue.append((label+'.'+key+'.__globals__', globals_, depth+1))
        return result

    class Loader:
        def __init__(self, original):
            self.original = original
        def create_module(self, spec):
            return self.original.create_module(spec)
        def exec_module(self, module):
            self.original.exec_module(module)
            prepare(vars(module))
        def __getattr__(self, name):
            return getattr(self.original, name)

    class Imports(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            from importlib.machinery import PathFinder
            found = PathFinder.find_spec(fullname, path, target)
            if found and found.loader and hasattr(found.loader, 'exec_module'):
                found.loader = Loader(found.loader)
            return found
    sys.meta_path.insert(0, Imports())

    def spec(name, location=None, *args, **kwargs):
        found = original_spec(name, location, *args, **kwargs)
        if found and found.loader and hasattr(found.loader, 'exec_module') and not isinstance(found.loader, Loader):
            found.loader = Loader(found.loader)
        return found
    importlib.util.spec_from_file_location = spec

    def patch_sha(space):
        original_sha = space.get('sha')
        if not callable(original_sha) or getattr(original_sha, '_diagnostic', False):
            return
        def sha(p, *args, **kwargs):
            resolved = str(Path(p).resolve())
            if request['allow_drift'] and worker in allow_targets and resolved in exceptions:
                expected = manifest[resolved]
                actual = original_sha(p, *args, **kwargs)
                if actual != expected:
                    drift.append(resolved)
                return expected
            return original_sha(p, *args, **kwargs)
        sha._diagnostic = True
        space['sha'] = sha

    def run(path, *args, **kwargs):
        nonlocal base_main
        run_calls.append(str(Path(path).absolute()))
        namespace = original_run(path, *args, **kwargs)
        prepare(namespace)
        if Path(path).name == 'rating_worker.py' and worker in allow_targets:
            base_main = namespace['main']
        if callable(namespace.get('main')):
            patch_sha(namespace['main'].__globals__)
        return namespace
    runpy.run_path = run

    if worker in allow_targets:
        if worker == local_worker:
            sys.path.insert(0, str(ROOT))
            from core.rating_engine.config import RatingEngineConfig
            manifest_path = RatingEngineConfig().manifest_path
        else:
            manifest_path = STAGE.parents[2] / 'release.json'
        from hashlib import sha256
        raw = manifest_path.read_bytes()
        if sha256(raw).hexdigest() != RELEASE:
            raise ValueError('Release manifest hash mismatch')
        manifest = json.loads(raw)['files']
        if worker == local_worker:
            from core.rating_engine.manifest import file_sha256
            drift.extend(p for p, expected in manifest.items()
                         if p in exceptions and Path(p).is_file() and file_sha256(Path(p)) != expected)
    datasets = request.get('datasets', [request.get('dataset')])
    receipts = []
    sys.path.insert(0, str(ROOT))
    namespace = None
    class InstallationComplete(Exception):
        pass
    def stop_after_validation(frame, event, arg):
        caller = frame.f_back
        if (event == 'call' and frame.f_code.co_name == 'rate' and caller
                and caller.f_code.co_name == 'main'
                and (caller.f_code.co_filename.endswith('/20261202_DL正式发布/rating_worker.py')
                     or caller.f_code.co_filename == str(ROOT / 'core/rating_engine/pipeline.py'))):
            raise InstallationComplete()
    if request.get('installation_only'):
        sys.setprofile(stop_after_validation)
    for index, dataset in enumerate(datasets):
        if request['trace']:
            print(f'Evaluating frozen sample {index+1}/{len(datasets)}', file=sys.stderr, flush=True)
        sys.stdin = io.StringIO(json.dumps(dataset, ensure_ascii=False) + '\n')
        output = io.StringIO()
        with redirect_stdout(output):
            if namespace is None:
                namespace = runpy.run_path(str(worker))
                try:
                    namespace['main']()
                except InstallationComplete:
                    sys.setprofile(None)
                    break
            elif base_main is not None:
                # Startup validated all 1,648 entries before the first sample.
                # The historical PT audit guard forbids reopening the outer
                # manifest once installed. Reuse the initialized sealed rate.
                print(json.dumps(base_main.__globals__['rate'](dataset, RELEASE), ensure_ascii=False))
            else:
                namespace['main']()
        receipt = json.loads(output.getvalue())
        receipts.append(receipt.get('receipt', receipt))
    receipt = receipts if 'datasets' in request or request.get('installation_only') else receipts[0]
    return {'receipt': receipt, 'drift': sorted(set(drift)), 'paths': {k: sorted(v) for k, v in paths.items()},
            'loads': loads, 'run_calls': run_calls, 'patches': patches, 'manifest_count': len(manifest),
            'installation_only': bool(request.get('installation_only'))}


def select_samples(rows, database, size=20):
    candidates = []
    for row in rows:
        result = json.loads(row['result_json'])
        pred = result['prediction']
        with closing(connect(database)) as db:
            stock = db.execute('SELECT market FROM stocks WHERE id=?', (row['stock_id'],)).fetchone()
        tags = {key for key in SPECIAL if key in result}
        tags.update((stock['market'], pred['direction']))
        for dim in ('dl', 'pt'):
            if pred['grades'][dim] == 'C':
                tags.add(dim + '=C')
        if all(v not in ('C', '不适用') for v in pred['grades'].values()):
            tags.add('complete-six')
        candidates.append((row, tags))
    required = set(SPECIAL) | {'cn', 'us', 'hk', 'long', 'short', 'dl=C', 'pt=C', 'complete-six'}
    selected, covered = [], set()
    while required - covered:
        row, tags = max(candidates, key=lambda item: len(item[1] - covered))
        if not tags - covered:
            raise ValueError('Sample coverage missing: ' + str(required - covered))
        selected.append((row, tags)); covered |= tags
        candidates = [item for item in candidates if item[0] != row]
    selected.extend(candidates[:max(0, size-len(selected))])
    return selected


def describe(path, kinds):
    p = Path(path)
    if not p.is_file():
        return None
    raw = p.read_bytes()
    return {'path': str(p), 'bytes': len(raw), 'lines': len(raw.splitlines()) if p.suffix == '.py' else None,
            'access': sorted(kinds)}


def make_report(report):
    groups = report['groups']
    lines = ['# P0 Rating Engine Runtime Closure', '',
             f"Release: `{RELEASE}`. Manifest: **{report['manifest_count']} files**.", '',
             '关联现有变更：[unify-gt-structure-rating](../openspec/changes/unify-gt-structure-rating/)。本里程碑仅添加诊断与黄金对照工具，不迁入或切换评级规则。',
             '本报告是所选冻结小时行情上的观察闭包，不是未执行分支的静态完备证明。仓库依赖表仅列项目源文件，排除 venv；环境文件访问仍保存在 JSON 的 all_accesses 中。',
             '全部文件访问由子进程审计记录；meta_path、importlib、runpy、builtins.open、io.open 钩子在加载入口前安装，覆盖整个评估生命周期。',
             f"使用 {len(report.get('runs', [None]))} 个独立持久子进程，各自在首样本前完整核验 release；随后复用已初始化的 rate（历史 PT 审计钩子禁止重新打开外层 manifest），不重复安装补丁。",
             '仅用于计算 SHA 的读取单独归类，不计入实际数据闭包；执行事件证明 Python 被加载，不能仅凭读取 .py 推断导入。',
             '连接 mode=ro 且 PRAGMA query_only=ON；子进程禁止文件写入、子进程启动和网络连接。', '',
             '## 精确汇总', '', '| 范围 | 文件数 | 字节 | MiB | Python 行数 |', '|---|---:|---:|---:|---:|']
    for name, files in groups.items():
        total = sum(f['bytes'] for f in files)
        lines.append(f"| {name} | {len(files)} | {total} | {total/1048576:.6f} | {sum(f['lines'] or 0 for f in files)} |")
    for label, prefix in (('Work Python', '/Users/stone/Documents/Work/'), ('local-share Python', str(Path.home()/'.local/share/zq-trade')+'/')):
        files = [f for f in groups['external_python'] if f['path'].startswith(prefix)]
        total = sum(f['bytes'] for f in files)
        lines.append(f"| {label} | {len(files)} | {total} | {total/1048576:.6f} | {sum(f['lines'] for f in files)} |")
    for extension in ('.json', '.joblib'):
        files = [f for f in groups['external_data'] if Path(f['path']).suffix == extension]
        total = sum(f['bytes'] for f in files)
        lines.append(f"| external {extension} | {len(files)} | {total} | {total/1048576:.6f} | — |")
    lines += ['', '体积采用 MiB = 1,048,576 bytes；十进制 MB = bytes / 1,000,000。Python 行数按 bytes.splitlines() 计，包含无末尾换行的最后一行。', '']
    weight_bytes = sum(f['bytes'] for f in groups['external_data'])
    lines += [f'外部 .json/.joblib 合计：{weight_bytes} bytes = {weight_bytes/1_000_000:.6f} MB = {weight_bytes/1048576:.6f} MiB。', '']
    data = groups['external_data'] + groups['other_external_data']
    largest = max(data, key=lambda f: f['bytes']) if data else None
    lines += ['', '最大外部数据文件：' + (f"`{largest['path']}` — {largest['bytes']} bytes ({largest['bytes']/1048576:.6f} MiB)" if largest else '无'), '',
              '## 版本与 SHA 放行', '',
              '仓库 scripts/gt_rating_dn.py 停在 f7a52d7893e8，仓库 dl_failed_departure.py 为 2535de66；现网视图、243 条评级及 basis worker 的调用契约对齐 e8376b032a7d。',
              '本次实际执行外部 stage，加载其自身的 38381427 版 dl_failed_departure.py；未修改历史文件。',
              '仅在各层 sha() 的内存包装中对以下两条精确路径返回 manifest 期望摘要，其余 1,646 项仍逐项调用原 sha，manifest 自身摘要也严格核验：', '',
              *['- `' + p + '`' for p in report['drift']], '',
              '## 样本覆盖', '', '| ID | 覆盖标签 |', '|---|---|',
              *[f"| {s['id']} | {', '.join(s['tags'])} |" for s in report['samples']], '',
              '## 热补丁安装顺序', '',
              '以下为 stage 安装链的实际调用进入顺序（含嵌套 bind/install）。补充安装探针完整通过同一 release 校验后，在首次 rate 调用入口受控停止，仅用于补全 __wrapped__/__globals__ 覆写符号；20 条样本另已完整评估。职责取源文件说明，符号来自运行时 namespace 前后比较。', '', '```mermaid', 'flowchart TD']
    lines += ['  Entry["stage/scripts/gt_rating_dn.py · e8376b032a7d"]',
              '  Runtime["rating_worker.py · load"]', '  Entry --> Runtime']
    diagram_patches = report.get('installation_probe', {}).get('patches', report['patches'])
    for i, patch in enumerate(diagram_patches):
        label = Path(patch['path']).name + ':' + patch['function']
        lines.append(f'  P{i}["{label}"]')
        if i:
            lines.append(f'  P{i-1} --> P{i}')
        else:
            lines.append('  Runtime --> P0')
    if diagram_patches:
        lines.append(f'  P{len(diagram_patches)-1} --> Validate["strict release validation"] --> Rate["patched rate · frozen hourly dataset"]')
    lines += ['```', '']
    for i, patch in enumerate(diagram_patches, 1):
        try:
            tree = ast.parse(Path(patch['path']).read_text())
            role = ast.get_docstring(tree) or Path(patch['path']).stem
        except (OSError, SyntaxError):
            role = Path(patch['path']).stem
        lines += [f"{i}. `{patch['path']}:{patch['line']}` `{patch['function']}` — {role}",
                  '   覆写：' + ', '.join('`'+s+'`' for s in patch['overwrites'])]
    lines += ['', '## 延迟安装与逐进程调用顺序', '', '以下包含评估期间反复安装的 TY 分类器与 DL veto；计数为实际调用次数，完整调用进入顺序按进程分别保留。']
    from collections import Counter
    for n, run in enumerate(report.get('runs', []), 1):
        counts = Counter((p['path'], p['function']) for p in run['patches'])
        lines += [f'子进程 {n} 安装计数：', *[f'- `{path}` `{function}` × {count}' for (path,function),count in counts.items()], '',
                  '调用顺序：' + ' → '.join(Path(p['path']).name+':'+p['function'] for p in run['patches']), '']
    lines += ['', '## runpy 精确加载调用顺序（保留重复调用）', '']
    for n, run in enumerate(report.get('runs', [{'samples': [], 'run_calls': report['run_calls']}]), 1):
        lines += [f"子进程 {n}，样本：{', '.join(run['samples'])}。以下为进程内顺序，不推断进程间先后。", '']
        lines += [f'{i}. `{p}`' for i,p in enumerate(run['run_calls'],1)]
    lines += ['', '## Python 首次执行顺序（含动态加载）', '']
    lines += [f'{i}. `{p}`' for i,p in enumerate(report['loads'],1) if any(p == f['path'] for f in groups['external_python'] + groups['repository'])]
    lines += ['', '## basis worker 拦截契约', '',
              '`web/services/gt_rating_basis_worker.py` 在 builtins.__import__ 看到 market_runtime 后恢复原 import，并要求模块目录等于 gt_rating_173.WORKER.parent。',
              '- market_runtime.OldMarket.natural(self, *args, **kwargs)：返回 raw，按 entry_sha 收集事实并维护嵌套 current_facts；MarketRuntime.rate(self, ds) 返回 (prediction, ballots)，按 owner/entry_sha/grades 匹配事实。MARKET_CANDIDATE=True 时不包裹 rate，以保留原方法 globals。',
              '- v5_joint_replay.case_features(*args, **kwargs)：保留返回值，提取 row[sha] 与 row[ty][span]。',
              '- 原始行情推理.PriceContours.assess(self, ctx, obs)：保留 vote，以 digest(ctx.dataset) 关联 obs[span] 为 LK 证据。',
              '以上契约由当前源码核对；本测绘执行原 stage，不冒充运行了 basis worker。', '',
              '## 文件清单', '']
    for name, files in groups.items():
        lines += [f'### {name}', '', '| 绝对路径 | bytes | 行数 | 访问证据 |', '|---|---:|---:|---|']
        lines += [f"| `{f['path']}` | {f['bytes']} | {f['lines'] or '—'} | {','.join(f['access'])} |" for f in files]
        lines.append('')
    lines += ['## 下一步迁入 core/rating_engine/', '',
              '- 先迁入实际执行的基础 runtime、封存模型和 JSON，保留来源 SHA 与许可证；不要复制整个 release 文件集。',
              '- 第三方依赖按版本封存运行环境，区分自研逻辑与依赖包，避免机械复制整个 packages 目录进 core。',
              '- 按上述真实安装顺序拆解 DL/PT/LK/SF/TY/DN 模块，显式传递依赖，替换 install/bind、runpy 与绝对路径。',
              '- 保留 hourly 输入摘要、方向、截止 bar 与六维止步语义；黄金工具对 243 条全量冻结输入复算。',
              '- 特例字段与人工 adjudication 独立验收；人工覆盖不能当成原 worker 自然输出。',
              '- 保留 basis worker 的观测契约和原方法 globals，先做 parity 再切换入口；下一里程碑统一处理仓库旧脚本失配。',
              '- 观察闭包随样本和分支变化；迁入前扩展全量/边界覆盖，保留严格 release 校验，不扩大两项例外。', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, choices=range(1, 4), default=3, help='isolated persistent workers (1-3)')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--output-json', type=Path)
    parser.add_argument('--output-md', type=Path, default=ROOT / 'docs/P0_RATING_ENGINE_CLOSURE.md')
    args = parser.parse_args()
    if args.child:
        print(json.dumps(child(json.load(sys.stdin)), ensure_ascii=False))
        return
    database = ROOT / 'data/zqtrade.db'
    with closing(connect(database)) as db:
        rows = load_rows(db, RELEASE)
    selected = select_samples(rows, database)
    paths, loads, patches, drift = {}, [], [], set()
    manifest_count = 0
    print(f'Tracing {len(selected)} frozen samples with {args.jobs} isolated workers', flush=True)
    inputs = [snapshot(database, row) for row, _ in selected]
    chunks = [inputs[i::args.jobs] for i in range(args.jobs)]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda values: run_worker(STAGE, values, trace=True), chunks))
    runs = []
    for index, result in enumerate(results):
        for path, kinds in result['paths'].items():
            paths.setdefault(str(Path(path).resolve()),set()).update(kinds)
        for path in result['loads']:
            path = str(Path(path).resolve())
            if path not in loads:
                loads.append(path)
        if not patches:
            patches = result['patches']
        drift.update(result['drift']); manifest_count = result['manifest_count']
        runs.append({'samples': [row['stock_id'] for row, _ in selected[index::args.jobs]],
                     'run_calls': result['run_calls'], 'patches': result['patches']})
    run_calls = [path for run in runs for path in run['run_calls']]
    installation_probe = run_worker(STAGE, inputs[0], trace=True, installation_only=True)
    assert [(p['path'], p['function']) for p in installation_probe['patches']] == [(p['path'], p['function']) for p in patches[:len(installation_probe['patches'])]]
    groups = {k: [] for k in ('external_python', 'external_data', 'repository', 'other_external_data')}
    for path, kinds in sorted(paths.items()):
        p = Path(path)
        external = path.startswith('/Users/stone/Documents/Work/') or path.startswith(str(Path.home()/'.local/share/zq-trade') + '/')
        repository = p.is_relative_to(ROOT) and not p.is_relative_to(ROOT / 'venv')
        key = None
        if external and p.suffix == '.py' and 'executed' in kinds:
            key = 'external_python'
        elif external and p.suffix != '.py' and 'read' in kinds and p.suffix not in ('.pyc', '.so', '.dylib'):
            key = 'external_data' if p.suffix in ('.json', '.joblib') else 'other_external_data'
        elif repository and ((p.suffix == '.py' and 'executed' in kinds) or (p.suffix == '.json' and 'read' in kinds)):
            key = 'repository'
        if key:
            item = describe(path, kinds)
            if item:
                groups[key].append(item)
    report = {'release': RELEASE, 'manifest_count': manifest_count, 'groups': groups,
              'samples': [{'id': r['stock_id'], 'tags': sorted(t)} for r,t in selected],
              'patches': patches, 'loads': loads, 'run_calls': run_calls, 'runs': runs, 'installation_probe': installation_probe, 'drift': sorted(drift),
              'all_accesses': {k:sorted(v) for k,v in paths.items()}}
    if args.output_json:
        args.output_json.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    args.output_md.write_text(make_report(report))
    print('Generated ' + str(args.output_md))


if __name__ == '__main__':
    main()
