"""Default GT LK release entry for frozen hourly market inputs."""
from pathlib import Path
import runpy

RELEASE_SHA = '856d5840aadf730e4adacf335ab6abd736fe1a85cf41b267155fc976bf1f6343'
WORKER = Path('/Users/stone/Documents/Work/交易体系研究/协调/20261128_GT正式LK/发布入口.py')

def main():
    runpy.run_path(str(WORKER))["main"](RELEASE_SHA)

if __name__ == "__main__":
    main()
