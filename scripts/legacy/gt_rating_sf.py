"""Default GT SF release for frozen hourly inputs."""
from pathlib import Path
import runpy

RELEASE_SHA = '686e38d2e80afb7507923ab191f2edf39fadef1736b1b12d79a78e2a0ee8f8b0'
WORKER = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式SF/发布入口.py')

def main():
    runpy.run_path(str(WORKER))["main"](RELEASE_SHA)

if __name__ == "__main__":
    main()
