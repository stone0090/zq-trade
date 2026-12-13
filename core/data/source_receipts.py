"""Capture an original HTTP response and its observation metadata."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def capture(response, directory, url, *, parameters=None) -> Path | None:
    if directory is None:
        return None
    raw = response.content
    if not isinstance(raw, bytes):
        return None
    directory = Path(directory) / uuid.uuid4().hex
    directory.mkdir(parents=True)
    (directory / 'response.body').write_bytes(raw)
    record = {
        'requested_url': url,
        'status_code': response.status_code,
        'response_sha256': hashlib.sha256(raw).hexdigest(),
        'requested_parameters': parameters if parameters is not None else {
            'range': '3mo', 'interval': '1h', 'includePrePost': 'false',
        },
        'response_observed_at': datetime.now(timezone.utc).isoformat(),
        'headers': {key: response.headers.get(key) for key in ('Date', 'Content-Type')},
        'availability_meaning': 'this complete snapshot observed by this time; per-bar first publication unknown',
    }
    write(directory / 'http.json', record)
    return directory
