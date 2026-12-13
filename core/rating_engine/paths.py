"""Resolve paths within the repository and the relocated research tree."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_WORK_ROOT = Path(__file__).resolve().parent / 'vendor' / 'work'


def resolve_vendor_path(relative: str | Path) -> Path:
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f'评级依赖路径越界：{relative}')
    path = (VENDOR_WORK_ROOT / relative).resolve()
    if not path.is_relative_to(VENDOR_WORK_ROOT):
        raise ValueError(f'评级依赖路径越界：{relative}')
    return path


def vendor_source_relative(path: str) -> str:
    """Normalize the research path stored as provenance in frozen model rows."""
    parts = Path(path).parts
    if '交易体系研究' not in parts:
        return path
    return Path(*parts[parts.index('交易体系研究') + 1:]).as_posix()
