"""Local runtime configuration; environment overrides keep tests and user data isolated."""
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

def _path(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return Path(str(default)).expanduser().resolve()
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw) or '\\012' in raw:
        raise ValueError(f'{name} contains invalid control characters')
    cleaned = raw.strip()
    if not cleaned:
        return Path(str(default)).expanduser().resolve()
    return Path(cleaned).expanduser().resolve()

def _bool(name, default=True):
    value = os.environ.get(name, str(int(default))).lower()
    if value not in ('1', '0', 'true', 'false'):
        raise ValueError(f'{name} must be 1/0 or true/false')
    return value in ('1', 'true')

DATA_DIR = _path('ZQ_DATA_DIR', ROOT_DIR / 'data')
GT_RULE_REPLAY_ROOT = _path('ZQ_GT_RULE_REPLAY_ROOT', ROOT_DIR)
DB_PATH = _path('ZQ_DB_PATH', DATA_DIR / 'zqtrade.db')
CHARTS_DIR = _path('ZQ_CHARTS_DIR', ROOT_DIR / 'charts' / 'web' if DATA_DIR == ROOT_DIR / 'data' else DATA_DIR / 'charts')
LABELED_CASES_CSV = _path('ZQ_LABELS_CSV', DATA_DIR / 'labeled_cases.csv')
LOG_DIR = _path('ZQ_LOG_DIR', ROOT_DIR / 'logs' if DATA_DIR == ROOT_DIR / 'data' else DATA_DIR / 'logs')
HOST = os.environ.get('ZQ_HOST', '127.0.0.1')
PORT = int(os.environ.get('ZQ_PORT', '8000'))
if not 1 <= PORT <= 65535:
    raise ValueError('ZQ_PORT must be between 1 and 65535')
SCHEDULER_ENABLED = _bool('ZQ_SCHEDULER_ENABLED')
IMPORT_LABELED_CASES = _bool('ZQ_IMPORT_LABELED_CASES')
ANALYSIS_QUEUE_LIMIT = int(os.environ.get('ZQ_ANALYSIS_QUEUE_LIMIT', '32'))
if not 1 <= ANALYSIS_QUEUE_LIMIT <= 1000:
    raise ValueError('ZQ_ANALYSIS_QUEUE_LIMIT must be between 1 and 1000')
CORS_ORIGINS = tuple(filter(None, (s.strip() for s in os.environ.get('ZQ_CORS_ORIGINS', '').split(','))))

PUBLIC_URL = os.environ.get("ZQ_PUBLIC_URL", f"http://127.0.0.1:{PORT}").rstrip("/")
from urllib.parse import urlsplit
_public_url = urlsplit(PUBLIC_URL)
if _public_url.scheme not in ('http','https') or not _public_url.netloc or _public_url.username or _public_url.query or _public_url.fragment:
    raise ValueError('ZQ_PUBLIC_URL must be an HTTP/HTTPS base URL without credentials or query parameters')

# P14 local research is opt-in until independent validation/deployment.
INTENT_RESEARCH_ENABLED = os.environ.get("ZQ_INTENT_RESEARCH_ENABLED", "0") == "1"
# Explicitly supplied local public archive audit; never fetches from a UI request.
PROFILE_SAMPLE_DIR = _path('ZQ_PROFILE_SAMPLE_DIR', ROOT_DIR / 'logs/plan-research/p15') if os.environ.get('ZQ_PROFILE_SAMPLE_DIR') else None
