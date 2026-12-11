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
# Sealed in e8376b032a7d; remove only in a scheduled re-seal release.
ALLOWED_LEGACY_CORE_WEB = {'core/data/fetcher.py'}
REQUIRED_IGNORE = ('*.db', 'logs/', '/logs*/', 'charts/', '/data/rating_bundle/', '/data/rating_models/')


def run_checks(root=ROOT, check_bundle=False):
    root = Path(root).resolve()
    checks = {}
    errors, legacy = [], []
    for path in sorted((root / 'core').rglob('*.py')):
        rel = path.relative_to(root).as_posix()
        try:
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=rel)
            for node in ast.walk(tree):
                names = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module or ''] if isinstance(node, ast.ImportFrom) else []
                if any(n == 'web' or n.startswith('web.') for n in names):
                    finding = f'{rel}:{node.lineno}: web import'
                    (legacy if rel in ALLOWED_LEGACY_CORE_WEB else errors).append(finding)
        except (SyntaxError, UnicodeError, OSError) as exc:
            errors.append(f'{rel}: {exc}')
    checks['core_no_web_imports'] = dict(ok=not errors, errors=errors, allowed_legacy=legacy)
    errors = []
    paths = sorted(p for folder in ('core', 'web', 'scripts') for p in (root / folder).rglob('*.py'))
    with tempfile.TemporaryDirectory(prefix='zq-compile-') as temporary:
        for i, path in enumerate(paths):
            try:
                py_compile.compile(str(path), cfile=str(Path(temporary) / f'{i}.pyc'), doraise=True)
            except (py_compile.PyCompileError, OSError) as exc:
                errors.append(f'{path.relative_to(root)}: {exc}')
    checks['py_compile_all'] = dict(ok=not errors, errors=errors, checked_count=len(paths))
    targets = [*(root / 'core/rating_engine').glob('*.py'),
               *(root / 'scripts' / n for n in ('service_ctl.py', 'cleanup_runtime.py',
                 'sync_rating_bundle.py', 'export_gt_doubtful_brief.py', 'check_architecture.py'))]
    errors = []
    # Construct the forbidden prefix so this checker does not flag its own rule.
    forbidden = '/' + 'Users/'
    for path in sorted(targets):
        if not path.is_file():
            continue
        with tokenize.open(path) as stream:
            source = stream.read()
        findings = {i for i, line in enumerate(source.splitlines(), 1) if forbidden in line}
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
            from core.rating_engine.config import RatingEngineConfig
            from core.rating_engine.manifest import audit_bundle
            audit = audit_bundle(RatingEngineConfig(repo_root=root))
            ok = not audit['unexpected_mismatch'] and not audit['missing'] and all(p['status'] == 'ok' for p in audit['patch_checks'])
            checks['bundle'] = dict(ok=ok, audit=audit)
        except Exception as exc:
            checks['bundle'] = dict(ok=False, errors=[str(exc)])
        finally:
            sys.path.pop(0)
    return dict(ok=all(c['ok'] for c in checks.values()), checks=checks)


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
            for legacy in check.get('allowed_legacy', []):
                print(f'  sealed legacy: {legacy}')
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
