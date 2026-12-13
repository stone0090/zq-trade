"""Default GT PT release and the standard market-only entry point."""
from pathlib import Path
import runpy

RELEASE_SHA = '386655cb385fa6bd86cf23e2f3ae37f2af6c3412d2b012553ef1bee7b2b22ede'
WORKER = Path('/Users/stone/Documents/Work/交易体系研究/研究过程/V3独立评级/20261120_整体对照/V5/20261127_PT夜间连续执行/PT正式接入候选/发布入口.py')


def main():
    runpy.run_path(str(WORKER))['main'](RELEASE_SHA)


if __name__ == '__main__':
    main()
