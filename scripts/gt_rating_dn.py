"""Current six-dimension rating for frozen hourly inputs."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.rating_engine.config import RatingEngineConfig, RELEASE_SHA
from core.rating_engine import pipeline

MARKET_CANDIDATE = True
WORKER = str(RatingEngineConfig.vendored().worker_path)


def main():
    pipeline.main()


if __name__ == '__main__':
    main()
