"""Fast offline checks for dependency direction, syntax and repository hygiene."""
import argparse
import ast
import json
from pathlib import Path
import py_compile
import sys
import tempfile
import tokenize

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_LEGACY_CORE_WEB = set()
REQUIRED_IGNORE = ('*.db', 'logs/', '/logs*/', 'charts/', '/data/rating_bundle/', '/data/rating_models/')


def web_import_lines(tree):
    nodes = list(ast.walk(tree))
    importlib_names = {name.asname or name.name for node in nodes if isinstance(node, ast.Import)
                       for name in node.names if name.name == 'importlib'}
    loader_names = {'__import__'}
    loader_names.update(name.asname or name.name for node in nodes
                        if isinstance(node, ast.ImportFrom) and not node.level
                        and node.module == 'importlib' for name in node.names
                        if name.name == 'import_module')
    for node in nodes:
        if isinstance(node, ast.Import):
            names = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names = [node.module or '']
        elif isinstance(node, ast.Call) and node.args:
            loader = node.func
            if not ((isinstance(loader, ast.Name) and loader.id in loader_names)
                    or (isinstance(loader, ast.Attribute) and loader.attr == 'import_module'
                        and isinstance(loader.value, ast.Name) and loader.value.id in importlib_names)):
                continue
            argument = node.args[0]
            names = [argument.value] if isinstance(argument, ast.Constant) and isinstance(argument.value, str) else []
        else:
            continue
        if any(name == 'web' or name.startswith('web.') for name in names):
            yield node.lineno


def run_checks(root=ROOT, check_bundle=False):
    root = Path(root).resolve()
    checks = {}
    errors = []
    for path in sorted((root / 'core').rglob('*.py')):
        rel = path.relative_to(root).as_posix()
        try:
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=rel)
            errors.extend(f'{rel}:{line}: web import' for line in sorted(set(web_import_lines(tree))))
        except (SyntaxError, UnicodeError, OSError) as exc:
            errors.append(f'{rel}: {exc}')
    checks['core_no_web_imports'] = dict(ok=not errors, errors=errors,
                                       allowed_legacy=sorted(ALLOWED_LEGACY_CORE_WEB))
    errors = []
    paths = sorted(p for folder in ('core', 'web', 'scripts') for p in (root / folder).rglob('*.py'))
    with tempfile.TemporaryDirectory(prefix='zq-compile-') as temporary:
        for i, path in enumerate(paths):
            try:
                py_compile.compile(str(path), cfile=str(Path(temporary) / f'{i}.pyc'), doraise=True)
            except (py_compile.PyCompileError, OSError) as exc:
                errors.append(f'{path.relative_to(root)}: {exc}')
    checks['py_compile_all'] = dict(ok=not errors, errors=errors, checked_count=len(paths))
    targets = [*(root / 'core/rating_engine').rglob('*.py'),
               *(root / 'core/rating_engine').rglob('*.json'),
               *(root / 'core/data').rglob('*.py'),
               root / 'core/opportunity_horizon.py',
               *(root / 'web/services').glob('gt_rating*.py'),
               *(root / 'scripts' / n for n in ('service_ctl.py', 'cleanup_runtime.py',
                 'sync_rating_bundle.py', 'export_gt_doubtful_brief.py', 'check_architecture.py',
                 'gt_rating_dn.py'))]
    errors = []
    # Construct the forbidden prefix so this checker does not flag its own rule.
    forbidden = '/' + 'Users/'
    for path in sorted(targets):
        if not path.is_file():
            continue
        try:
            if path.suffix == '.py':
                with tokenize.open(path) as stream:
                    source = stream.read()
            else:
                source = path.read_text(encoding='utf-8')
        except (SyntaxError, UnicodeError, OSError) as exc:
            errors.append(f'{path.relative_to(root)}: {exc}')
            continue
        findings = {i for i, line in enumerate(source.splitlines(), 1) if forbidden in line}
        if path.suffix == '.py':
            try:
                findings.update(n.lineno for n in ast.walk(ast.parse(source))
                                if isinstance(n, ast.Constant) and isinstance(n.value, str) and forbidden in n.value)
            except SyntaxError:
                pass  # Reported by py_compile_all.
        errors.extend(f'{path.relative_to(root)}:{line}: hardcoded user path' for line in sorted(findings))
    checks['no_hardcoded_user_paths'] = dict(ok=not errors, errors=errors)
    ignore = root / '.gitignore'
    entries = set(ignore.read_text(encoding='utf-8').splitlines()) if ignore.is_file() else set()
    missing = [rule for rule in REQUIRED_IGNORE if rule not in entries]
    checks['gitignore_hygiene'] = dict(ok=not missing, errors=[f'missing .gitignore entry: {v}' for v in missing])
    if check_bundle:
        try:
            sys.path.insert(0, str(root))
            from core.rating_engine.seal import audit
            bundle, _ = audit(root)
            checks['bundle'] = dict(ok=bundle['ok'], audit=bundle)
        except Exception as exc:
            checks['bundle'] = dict(ok=False, errors=[str(exc)])
        finally:
            sys.path.pop(0)
    violations = [error for check in checks.values() for error in check.get('errors', [])]
    return dict(ok=all(c['ok'] for c in checks.values()), checks=checks, violations=violations)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--check-bundle', action='store_true')
    args = parser.parse_args(argv)
    result = run_checks(args.root, args.check_bundle)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for name, check in result['checks'].items():
            print(f'{"PASS" if check["ok"] else "FAIL"} {name}')
            for error in check.get('errors', []):
                print(f'  {error}')
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
