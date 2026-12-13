"""Default GT TY release for frozen hourly inputs."""
from pathlib import Path
import runpy

RELEASE_SHA = '23f5c7d2e502fd996ec79aa74b48439a56cc7ba929ce38abea1258706d613b46'
WORKER = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261129_GT正式TY/发布入口.py')

def main():
    runpy.run_path(str(WORKER))["main"](RELEASE_SHA)

if __name__ == "__main__":
    main()
