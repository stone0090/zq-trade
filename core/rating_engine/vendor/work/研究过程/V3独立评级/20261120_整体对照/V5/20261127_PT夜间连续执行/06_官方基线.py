"""Replay the published CLI on sealed market inputs, then score frozen results."""
from core.rating_engine.paths import REPO_ROOT
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SCOPE = ROOT / '封存-48'
STORE = SCOPE / '基线'
REPO = REPO_ROOT
sys.path.insert(0, str(REPO))
from core.rating_engine.legacy_releases import RELEASE_173_ENTRY, RELEASE_173_SHA as RELEASE_SHA
from core.rating_engine.paths import resolve_vendor_path

WORKER = resolve_vendor_path(RELEASE_173_ENTRY)
from scripts.v3_benchmark.modular_v5.contracts import Context, DIMS, digest

PUBLIC_CLI = REPO / 'scripts/legacy/gt_rating_173.py'
SCORER = ROOT.parent / '模块化研究/新来源盲测_DL98/固定分母计分.py'
EXPECTED_RELEASE = 'f15544c06dfe6aebe0b5feb309ddc3e51a6751a3a5c5b199b564e706a31cfcd0'
REF_SEAL = SCOPE / '人工GT封存.json'
PRED_SEAL = STORE / '正式基线预测封存.json'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save_once(path, value):
    encoded = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode()
    if path.exists():
        if path.read_bytes() != encoded:
            raise ValueError(f'Frozen result differs {path}')
        return
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(encoded)
    temporary.replace(path)


def canonical(dataset):
    zone = ZoneInfo(dataset['timezone'])
    bars = []
    for i, bar in enumerate(dataset['bars']):
        stamp = datetime.fromisoformat(bar['time'])
        local = stamp.astimezone(zone)
        assert stamp.tzinfo is not None and local.utcoffset() == stamp.utcoffset() and 'id' not in bar
        bars.append({**bar, 'id': i, 'time': local.replace(tzinfo=None).isoformat(sep=' ')})
    return {**dataset, 'bars': bars, 'cutoff': bars[-1]['time']}


def inputs():
    lock = read(REF_SEAL)
    assert sha(ROOT/'输入封存.json') == lock['input_selection_sha']
    assert lock['n'] == 48 and lock['migration_coverage']
    for filename, want in lock['files'].items():
        assert sha(SCOPE/filename) == want, filename
    rows = read(SCOPE/'inputs.json')['cases']
    assert len(rows) == len({row['id'] for row in rows}) == 48
    return rows


def verify(row, raw, market, output):
    assert output['release'] == EXPECTED_RELEASE
    assert output['input_sha'] == digest(market)
    p = output['prediction']
    at, side = p['bar'], p['direction']
    assert set(p['grades']) == set(DIMS)
    assert p['entry_sha'] == digest(Context.freeze(market, at, side).dataset)
    return dict(id=row['id'], raw_input_sha=digest(raw),
                raw_entry_sha=digest(Context.freeze(raw, at, side).dataset),
                official=output)


def replay_batch(rows):
    todo = [row for row in rows if not (STORE/(row['id']+'.json')).is_file()]
    if not todo:
        return
    command = [sys.executable, '-I', '-B', str(PUBLIC_CLI)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:
        assert worker.stdin and worker.stdout
        try:
            for row in todo:
                raw = row['dataset']
                market = canonical(raw)
                worker.stdin.write(json.dumps(market, ensure_ascii=False, allow_nan=False)+'\n')
                worker.stdin.flush()
                line = worker.stdout.readline()
                if not line:
                    raise ValueError(f'Official CLI stopped before receipt for {row["id"]}')
                receipt = verify(row, raw, market, json.loads(line))
                save_once(STORE/(row['id']+'.json'), receipt)
        finally:
            worker.stdin.close()
        if worker.wait(timeout=30) != 0:
            raise ValueError('Official CLI returned failure')


def replay():
    assert RELEASE_SHA == EXPECTED_RELEASE == sha(WORKER.parent/'发布封存.json')
    rows = inputs()
    STORE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for done in pool.map(replay_batch, (rows[i::4] for i in range(4))):
            pass
    receipts = {}
    for row in rows:
        raw = row['dataset']
        path = STORE/(row['id']+'.json')
        value = read(path)
        assert verify(row, raw, canonical(raw), value['official']) == value
        receipts[row['id']] = sha(path)
    save_once(PRED_SEAL, dict(release=RELEASE_SHA, reference_seal_sha=sha(REF_SEAL),
                              adapter_sha=sha(Path(__file__).resolve()), n=len(rows),
                              prediction_files=receipts))
    print('Official baseline verified and sealed', len(receipts), flush=True)


def score():
    seal = read(PRED_SEAL)
    assert seal['release'] == EXPECTED_RELEASE and seal['reference_seal_sha'] == sha(REF_SEAL)
    assert seal['adapter_sha'] == sha(Path(__file__).resolve())
    rows = inputs()
    refs = read(SCOPE/'references.json')
    assert set(seal['prediction_files']) == set(refs) == {r['id'] for r in rows}
    predictions = {}
    formal = {}
    slices = defaultdict(list)
    entry = defaultdict(Counter)
    pair_pt = Counter()
    for row in rows:
        ident = row['id']
        path = STORE/(ident+'.json')
        assert sha(path) == seal['prediction_files'][ident]
        gt = refs[ident]
        receipt = read(path)
        assert receipt['raw_input_sha'] == gt['input_sha'] and receipt['id'] == ident
        p = predictions[ident] = {**receipt['official']['prediction'], 'entry_sha': receipt['raw_entry_sha']}
        t, s = gt['at']-1, gt['direction']
        assert digest(Context.freeze(row['dataset'], t, s).dataset) == gt['prefix_sha']
        formal[ident] = dict(group=gt['group'], cells=[
            dict(dim=d, at=t, side=s, input_sha=gt['prefix_sha'], reference=c['grade'])
            for d, c in gt['cells'].items() if c['grade'] is not None])
        slices['all'].append(ident)
        slices[gt['market']].append(ident)
        slices['side_'+s].append(ident)
        for label in ('all', gt['market'], 'side_'+s):
            entry[label].update(n=1, at=p['bar']==t, side=p['direction']==s,
                                entry=(p['bar'],p['direction'],p['entry_sha'])==(t,s,gt['prefix_sha']),
                                dl_grade=p['grades']['dl']==gt['cells']['dl']['grade'])
        if gt['cells']['pt']['grade']:
            pair_pt.update(scored=1, raw_grade=p['grades']['pt']==gt['cells']['pt']['grade'],
                           aligned=(p['bar'],p['direction'],p['entry_sha'])==(t,s,gt['prefix_sha']))
    scorer = runpy.run_path(str(SCORER))['score']
    breakdown = {}
    for label, ids in slices.items():
        breakdown[label] = scorer({i:predictions[i] for i in ids}, {i:formal[i] for i in ids})
        breakdown[label]['entry'] = dict(entry[label])
    report = dict(release=EXPECTED_RELEASE, prediction_seal_sha=sha(PRED_SEAL),
                  score_method_sha=sha(SCORER), breakdown=breakdown, pt_diagnostics=dict(pair_pt))
    save_once(SCOPE/'正式基线计分.json', report)
    print(json.dumps({'all':report['breakdown']['all'], 'pt_diagnostics':report['pt_diagnostics']},
                     ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    {'replay':replay, 'score':score}[sys.argv[1]]()

