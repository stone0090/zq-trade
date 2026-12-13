"""Generate or strictly verify the repository-local rating release."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.rating_engine import seal


def atomic_write(path, content):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_bytes(content)
        temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--generate', action='store_true')
    mode.add_argument('--verify', action='store_true')
    parser.add_argument('--strict-no-pyc', action='store_true',
                        help='also reject bytecode caches in sealed source directories outside vendor')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.generate:
            raw = seal.canonical(seal.generate_manifest(ROOT))
            release = sha256(raw).hexdigest()
            manifest, active = (seal.checked_path(ROOT, name) for name in (seal.MANIFEST, seal.ACTIVE))
            atomic_write(manifest, raw)
            atomic_write(active, seal.canonical({'manifest': seal.MANIFEST, 'release_sha': release}))
        result, _ = seal.audit(ROOT, strict_no_pyc=args.strict_no_pyc)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result = {'ok': False, 'error': str(exc)}
    if args.json or not result['ok']:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f"{result['release']}  {result['ok_count']}/{result['checked_count']} verified")
    return int(not result['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
