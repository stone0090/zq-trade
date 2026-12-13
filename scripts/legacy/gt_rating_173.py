"""Default GT rating release, after 180-case raw market acceptance."""
import hashlib
from pathlib import Path
import runpy

RELEASE_SHA = 'f15544c06dfe6aebe0b5feb309ddc3e51a6751a3a5c5b199b564e706a31cfcd0'
WORKER = Path('/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/模块化研究/新来源盲测_DL98/173修复_有效启动/正式版50例DL46_确认短台优先/release_entry.py')
STUDY = WORKER.parent.parent.parent
WORKER_SHA = 'f57d4a6c2cc4d700fdf93998c1c70f371cf9bfec0d853288cfefd671465d5983'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    if sha(WORKER) != WORKER_SHA or sha(WORKER.parent/'发布封存.json') != RELEASE_SHA:
        raise ValueError('默认评级发布摘要不一致')
    runpy.run_path(str(WORKER),run_name='__main__')


if __name__ == '__main__':
    main()
