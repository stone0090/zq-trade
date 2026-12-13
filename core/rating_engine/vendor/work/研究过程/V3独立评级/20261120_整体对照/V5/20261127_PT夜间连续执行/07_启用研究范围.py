"""Enable promoted research membership with the new sealed holdout excluded."""
from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PROJ = ROOT.parent/'模块化研究'
OLD_RESEARCH = PROJ/'180例_DL逐层优化/正式180例清单.json'
HIST = ROOT.parents[2]/'盲测封存'
MARKET = ROOT.parents[3]/'GT独立判图/20261120_全库复判/读图行情.json'
CELLS = ROOT.parents[1]/'full-visits-cells.json'
OUT = ROOT/'研究范围'
NEW = ROOT/'封存-48'
OLD_BLIND = PROJ/'新来源盲测_DL98'
EARLY_REFERENCE = OLD_BLIND/'方向复核与双批重读/测试集六维补全/二十例六维GT.json'
FORMAL = OLD_BLIND/'173修复_有效启动/正式173部署/冷算-f15544c06dfe'
DIMS = ('dl','pt','lk','sf','ty','dn')
OLD_MEMBERS_SHA = 'c49658197900e16eff46924a051bda1640ba49cbf3b6acdaa79586189cb39a33'

spec = spec_from_file_location('sealed_replay',ROOT/'06_官方基线.py')
replay = module_from_spec(spec)
spec.loader.exec_module(replay)
sha, read, save_once = replay.sha, replay.read, replay.save_once
digest, Context = replay.digest, replay.Context
RELEASE = replay.EXPECTED_RELEASE


def market_keys(dataset):
    fingerprint = digest([dataset['market'], dataset['symbol'].upper()])
    market_day = digest([dataset['market'], dataset['cutoff'][:10]])
    vals = [tuple(b[k] for k in ('Open','High','Low','Close','Volume')) for b in dataset['bars']]
    return dict(
        full_sha=digest(dataset),
        symbol_sha=fingerprint,
        market_day=market_day,
        sequence_full=digest(vals),
        sequence_last240=digest(vals[-240:]),
    )


def old_research():
    assert sha(OLD_RESEARCH) == OLD_MEMBERS_SHA
    members = read(OLD_RESEARCH)
    assert Counter(m['split'] for m in members) == {'development':132,'validation':48}
    markets = read(MARKET)
    labels = defaultdict(list)
    for cell in read(CELLS):
        labels[cell['n']].append({key:cell[key] for key in ('dim','at','side','input_sha','reference')})
    official = read(FORMAL/'all-核验.json')
    assert official['release'] == RELEASE
    for m in members:
        n = m['n']
        ds = markets[str(n)]
        assert digest(ds) == m['sha'] and ds['symbol'] == m['symbol']
        path = FORMAL/f'{n:03}.json'
        assert sha(path) == official['files'][str(n)]
        receipt = read(path)['response']
        official_entry(ds,receipt)
        for expected in labels[n]:
            assert expected['dim'] in DIMS
            prefix = Context.freeze(ds,expected['at'],expected['side']).dataset
            assert digest(prefix) == expected['input_sha']
        assert sum(c['dim']=='dl' for c in labels[n]) == 1
        yield dict(id=m['id'], origin='original_180', old_index=n, role=m['split'],
                   cluster=m['cluster'], label_origin=m['annotation_sha'], dataset=ds,
                   published=receipt['prediction'],
                   reference=dict(group=m['group'], cells=labels[n]),
                   source_receipt=dict(path=str(path), sha=sha(path)))


def official_entry(dataset, receipt):
    assert receipt['release'] == RELEASE and digest(dataset) == receipt['input_sha']
    p = receipt['prediction']
    assert set(p['grades']) == set(DIMS)
    assert p['entry_sha'] == digest(Context.freeze(dataset,p['bar'],p['direction']).dataset)


def promoted50():
    refs = {}
    for name,path in (('reference_sha256',EARLY_REFERENCE),('reference_sha',HIST/'批次03/references.json')):
        signature = ('参考封存.json' if name=='reference_sha256' else '人工GT封存.json')
        lock = read(path.with_name(signature))
        assert sha(path) == lock[name]
        refs.update(read(path))
    assert len(refs) == 50
    official = read(FORMAL/'固定50例核验.json')
    assert official['release'] == RELEASE and official['totals']['total']['candidate']['dl'] == 46
    display = FORMAL/'测试集展示'
    display_lock = read(display/'展示封存.json')
    assert display_lock['release'] == RELEASE and display_lock['gate'] == sha(FORMAL/'发布门槛.json')
    seen = set()
    for b in range(1,4):
        folder = HIST/f'批次0{b}'
        batch = f'blind-0{b}'
        signature = folder/('输入封存.json' if b==3 else 'seal.json')
        checks = read(signature)['files']
        for k in ('inputs.json','exclusion.json','sources.json'):
            assert sha(folder/k) == checks[k]
        members = {x['id']:x['market_sha'] for x in read(folder/'exclusion.json')['cases']}
        sites = replay.REPO/'data/gt-holdout'/batch
        live = {x['id']:x['market_sha'] for x in read(sites/'exclusion.json')['cases']}
        assert members == live
        cards = {x['id']:x for x in read(sites/'catalog.json')['cases']}
        source = {x['id']:x for x in read(folder/'sources.json')['cases']}
        rows = read(folder/'inputs.json')['cases']
        assert len(rows)==len(members)==(30 if b==3 else 10)
        for r in rows:
            ident,raw = r['id'],r['dataset']
            c = refs[ident]
            assert ident not in seen
            seen.add(ident)
            assert digest(raw) == c['market_sha'] == members[ident] and raw['symbol']==c['symbol']
            assert ident == c['id'] and source[ident]['receipt']['symbol'] == c['symbol']
            ds = replay.canonical(raw) if b == 3 else raw
            t,side = c['at']-1,c['side']
            assert digest(Context.freeze(raw,t,side).dataset) == c['entry_sha']
            prefix = Context.freeze(ds,t,side).dataset
            scored = [dict(dim=d,at=t,side=side,input_sha=digest(prefix),reference=v['grade'])
                      for d,v in c['cells'].items() if v['grade'] is not None]
            assert sum(x['dim']=='dl' for x in scored) == 1
            path = FORMAL/'固定50例'/f'{ident}.json'
            assert sha(path) == official['rows'][ident]['sha']
            receipt = read(path)
            official_entry(ds,receipt)
            display_path = display/f'{ident}.json'
            assert sha(display_path) == display_lock['rows'][ident]
            assert read(display_path)['receipt'] == receipt
            group = c.get('group') or cards[ident]['opportunity_group']
            assert group == cards[ident]['opportunity_group']
            s = source[ident]
            got = market_keys(ds)
            yield dict(id=ident,origin='promoted_50',former_batch=batch,role='development',
                       cluster=got['market_day'],dataset=ds,published=receipt['prediction'],
                       raw_market_sha=digest(raw),provider_response_sha=s['receipt']['response_sha256'],
                       reference=dict(group=group,cells=scored,detail=c),
                       source_receipt=dict(path=str(path),sha=sha(path)),
                       label_origin=digest(c))
    assert seen == set(refs) == set(official['rows'])


def protected_holdout():
    """Check new reference and official result seals; disclose only market exclusion hashes."""
    rows = replay.inputs()
    seal = read(replay.PRED_SEAL)
    assert seal['release']==RELEASE and seal['reference_seal_sha']==sha(replay.REF_SEAL)
    assert seal['adapter_sha']==sha(ROOT/'06_官方基线.py')
    score_path = NEW/'正式基线计分.json'
    score = read(score_path)
    assert score['prediction_seal_sha']==sha(replay.PRED_SEAL) and score['breakdown']['all']['whole']['total']==48
    source = {x['id']:x for x in read(ROOT/'sources.json')['cases']}
    exclusion = {x['id']:x['market_sha'] for x in read(NEW/'exclusion.json')['cases']}
    assert set(source)==set(exclusion)==set(seal['prediction_files'])=={x['id'] for x in rows}
    protected = []
    for row in rows:
        ident,raw = row['id'],row['dataset']
        assert digest(raw)==exclusion[ident]
        assert sha(replay.STORE/f'{ident}.json')==seal['prediction_files'][ident]
        protected.append(dict(id=ident, **market_keys(replay.canonical(raw)),
                              raw_sha=digest(raw), provider_response_sha=source[ident]['provider_response_sha']))
    return dict(n=48,exclusion_sha=sha(NEW/'exclusion.json'), reference_seal_sha=sha(replay.REF_SEAL),
                baseline_seal_sha=sha(replay.PRED_SEAL), baseline_score_sha=sha(score_path), rows=protected)


MATCH_FIELDS = ('id','full_sha','symbol_sha','market_day','sequence_full','sequence_last240')


def index(rows,fields):
    return {field:{r[field] for r in rows if r.get(field)} for field in fields}


def deny_overlap(a,b,fields):
    left, right = index(a,fields), index(b,fields)
    if any(left[field] & right[field] for field in fields):
        reasons = {f:len(left[f] & right[f]) for f in fields if left[f]&right[f]}
        raise ValueError(f'Research or holdout intersection {reasons}')


def identity(row):
    return dict(id=row['id'], cluster=row['cluster'], **market_keys(row['dataset']),
                provider_response_sha=row.get('provider_response_sha'),raw_sha=row.get('raw_market_sha'))


def build():
    protected = protected_holdout()
    old = list(old_research())
    promoted = list(promoted50())
    members = old+promoted
    assert len(members)==len({r['id'] for r in members})==len({digest(r['dataset']) for r in members})==230
    training = [r for r in members if r['role']=='development']
    validation = [r for r in members if r['role']=='validation']
    assert len(training)==182 and len(validation)==48 and len(promoted)==50
    f = MATCH_FIELDS
    deny_overlap(list(map(identity,training)),list(map(identity,validation)),f+('cluster',))
    deny_overlap(list(map(identity,members)),protected['rows'],f+('provider_response_sha','raw_sha'))
    OUT.mkdir(exist_ok=True)
    files = {}
    for name, rows in (('development',training),('validation',validation)):
        filename = name+'.json'
        path = OUT/filename
        save_once(path,dict(role=name,cases=rows))
        files[filename] = sha(path)
    path = OUT/'新独立测试排除摘要.json'
    save_once(path,protected)
    files[path.name] = sha(path)
    rows_for_report = []
    for r in members:
        row = identity(r)
        rows_for_report.append(dict(**row,n=r.get('old_index'), role=r['role'], origin=r['origin'],
                                    former_batch=r.get('former_batch'), label_origin=r['label_origin']))
    receipt = dict(release=RELEASE, counts=dict(development=182,validation=48,independent_test=48),
                   original_180_sha=OLD_MEMBERS_SHA, old50_replay_sha=sha(FORMAL/'固定50例核验.json'),
                   files=files, membership=rows_for_report,
                   isolation=dict(holdout_compared=f+('provider_response_sha','raw_sha'),
                                  validation_compared=f+('cluster',)))
    save_once(OUT/'启用研究范围封存.json',receipt)
    print('Active research split',receipt['counts'],flush=True)


def load_split(role):
    """The module consumes exactly one approved research split, with no test API."""
    if role not in ('development','validation'):
        raise ValueError('Only approved development or validation is loadable by research')
    manifest = read(OUT/'启用研究范围封存.json')
    path = OUT/(role+'.json')
    deny = OUT/'新独立测试排除摘要.json'
    for p in (path,deny):
        assert sha(p)==manifest['files'][p.name]
    expected = {r['id']:r for r in manifest['membership'] if r['role']==role}
    payload = read(path)
    rows = payload['cases']
    assert payload['role']==role and len(rows)==len(expected)==manifest['counts'][role]
    assert {r['id'] for r in rows}==set(expected) and all(r['role']==role for r in rows)
    checked = [identity(r) for r in rows]
    assert all(all(expected[r['id']][k]==v for k,v in r.items()) for r in checked)
    protected = read(deny)
    deny_overlap(checked,protected['rows'],MATCH_FIELDS+('provider_response_sha','raw_sha'))
    other = 'validation' if role=='development' else 'development'
    deny_overlap(checked,[r for r in manifest['membership'] if r['role']==other],MATCH_FIELDS+('cluster',))
    return rows


if __name__ == '__main__':
    if sys.argv[1]=='build':
        build()
    elif sys.argv[1]=='audit':
        for role in ('development','validation'):
            rows = load_split(role)
            print(role,len(rows),dict(Counter(r['origin'] for r in rows)),flush=True)
    else:
        raise ValueError('build or audit')

