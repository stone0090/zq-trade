"""Read a retained PT band in an isolated, verified rating runtime."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import runpy
import sys


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    with redirect_stdout(sys.stderr):
        from core.rating_engine import pipeline
        from core.rating_engine.config import RatingEngineConfig, RELEASE_SHA
        from web.services.gt_rating_display import entry, market_digest

        request = json.load(sys.stdin)
        dataset, prediction = request['dataset'], request['prediction']
        if dataset['period'] != '1h':
            raise ValueError('需要冻结小时行情')
        entry(dataset, prediction)
        receipt = dict(release=RELEASE_SHA, input_sha=market_digest(dataset), prediction=prediction)
        cfg = RatingEngineConfig.vendored()
        runtime = pipeline.build_runtime(cfg)
        retained = runpy.run_path(str(cfg.patch_path('platform_worker')))['retained_platform']
        pt = retained(runtime['prior_runtime'](), dataset, prediction)
    json.dump(dict(receipt=receipt, marks={'pt': pt}), sys.stdout, allow_nan=False)


if __name__ == '__main__':
    main()
