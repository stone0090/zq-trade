"""Release candidate entry point. Reads raw frozen markets on stdin."""
from core.rating_engine.paths import REPO_ROOT
from core.rating_engine.manifest import read_nested_release
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
STUDY = ROOT.parent.parent
REPO = REPO_ROOT



def main(release):
    manifest = read_nested_release(ROOT / '发布封存.json')
    files = manifest['files']
    sys.path[:0] = [str(REPO), str(STUDY), str(ROOT), str(ROOT.parent),
                    str(ROOT.parent/'公共入口_收线验证')]
    os.chdir(REPO)
    os.environ['LOKY_MAX_CPU_COUNT']='1'
    suffixes = {'.json','.jsonl','.csv','.tsv','.db','.sqlite','.sqlite3','.joblib','.pkl','.npz','.npy','.parquet'}

    def restrict(event, args):
        if event in ('socket.connect','sqlite3.connect','subprocess.Popen','os.system'):
            raise PermissionError('No external input in rating')
        if event!='open' or not isinstance(args[0], (str,bytes,os.PathLike)):
            return
        p=Path(os.fsdecode(args[0])).resolve()
        if p.suffix in suffixes and p not in files and (p.is_relative_to(STUDY.parents[5])
                or p.is_relative_to(REPO/'data') or p.suffix in {'.db','.sqlite','.sqlite3'}):
            raise PermissionError('Undeclared rating dependency: '+p.name)

    sys.addaudithook(restrict)
    from threadpoolctl import threadpool_limits
    from scripts.v3_benchmark.modular_v5.contracts import Context, DIMS, digest
    from market_runtime import MarketRuntime
    with threadpool_limits(limits=1):
        engine=MarketRuntime(manifest['banks'])
        for line in sys.stdin:
            dataset=json.loads(line)
            if dataset['period']!='1h' or len(dataset['bars'])<97:
                raise ValueError('至少需要 97 根冻结小时线')
            prediction, ballots=engine.rate(dataset)
            assert set(prediction['grades'])==set(DIMS)
            assert prediction['entry_sha']==digest(Context.freeze(dataset,prediction['bar'],prediction['direction']).dataset)
            print(json.dumps(dict(release=release,input_sha=digest(dataset),prediction=prediction,
                                  ballots=ballots),allow_nan=False),flush=True)


