"""Bind PT object references to exact pre-existing or promoted research inputs."""
from collections import Counter
import csv
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'PT技术验证'
MODULES = ROOT.parent/'模块化研究'
EVIDENCE = MODULES/'PT与LK_正式基线单因素/正式180证据覆盖与错项.json'
PARENTS = MODULES/'LK现行分级在登记父窗的左右端对照/登记父窗分项诊断.json'
OLD_NOTES = ROOT.parents[3]/'GT独立判图/20261120_全库复判'
REGISTER = ROOT/'旧50条PT证据登记.tsv'

spec = spec_from_file_location('authorized_scope',ROOT/'07_启用研究范围.py')
scope = module_from_spec(spec)
spec.loader.exec_module(scope)
sha,read,save_once,digest = scope.sha,scope.read,scope.save_once,scope.digest

# These three explicit rejection notes were not in the price-band register.
# Source indexing for the original 180 references starts at 0.
ORIGINAL_REJECTS = {
    10: ([331,427], [79.50,79.57], [406,416]),
    41: ([400,491], [17.00,17.16], [404,464]),
    42: ([252,369], [6.87,6.90], [300,344]),
}
COORD = ('at','side','input_sha')


def indexed_cells(row):
    return {c['dim']:c for c in row['reference']['cells']}


def same_coordinate(a,b):
    return all(a.get(k)==b.get(k) for k in COORD)


def promoted_refs():
    with REGISTER.open() as f:
        rows = list(csv.reader(f,delimiter='\t'))[1:]
    return {sym:dict(bands=[[float(lo),float(hi)]],
                     witness_sets=[[int(k)-1 for k in pts.split(',')]], evidence_note=note)
            for sym,lo,hi,pts,note in rows}


def old_reference(row, registry, parent_registry, pt):
    n = row['old_index']
    basics = registry[n]
    if pt['reference'] == 'C':
        assert n in ORIGINAL_REJECTS
        note_path = OLD_NOTES/f'{n:03}_逐维精读.json'
        note = read(note_path)
        assert digest(note)==row['label_origin']
        parent,band,witnesses = ORIGINAL_REJECTS[n]
        return dict(parent=parent,bands=[band],witness_sets=[witnesses],
                    pairs=[],reason=note['pt_note'], evidence='原始DL和PT明确反证')
    parents = parent_registry.get(n)
    bands = basics['objects'].get('pt_band')
    if parents is None or not bands:
        return None
    assert (parents['key'],parents['sha'],parents['annotation_sha']) == (
        f"{n}/{pt['at']}_{pt['side']}",pt['input_sha'],row['label_origin'])
    parent = parents['readings']['both']['span']
    assert parent == basics['objects']['lk_parent'][0]
    witnesses = []
    for alternatives in basics['objects'].get('pt_three_visits',[]):
        for item in alternatives:
            coords = item['pivots']
            if all(parent[0]<=k<=parent[1] for k in coords):
                witnesses.append(coords)
    pairs = [r for r in basics['objects'].get('pt_visit_pair',[])
             if all(parent[0]<=r[k]<=parent[1] for k in ('a','b'))]
    return dict(parent=parent,bands=bands,witness_sets=witnesses,
                pairs=pairs,evidence='原DL原注登记的父窗与同入口PT价带')


def validate(row, ref, pt):
    a,b = ref['parent']
    at,side = pt['at'],pt['side']
    assert 0<=a<=b<=at and b-a+1>=90, (row['id'],a,b,at)
    assert all(lo<=hi for lo,hi in ref['bands'])
    assert ref['bands']
    ds = row['dataset']
    prefix = scope.Context.freeze(ds,at,side,ref['parent'])
    assert digest(prefix.dataset)==pt['input_sha']
    # Promoted anchors and hand-bound negatives have exact OHLC contact.
    # Historical triplet annotations sometimes include near tests for width
    # comparisons, and are retained with that provenance.
    if row['origin']=='promoted_50' or pt['reference']=='C':
        for witnesses in ref['witness_sets']:
            for i in witnesses:
                candle = ds['bars'][i]
                assert a<=i<=b
                assert any(candle['High']>=lo-max(abs(hi),1)*2e-7 and
                           candle['Low']<=hi+max(abs(hi),1)*2e-7 for lo,hi in ref['bands']), (row['id'],i)
    return dict(id=row['id'],n=row.get('old_index'),origin=row['origin'],role=row['role'],
                cluster=row['cluster'],grade=pt['reference'],at=at,side=side, prefix_sha=pt['input_sha'],
                **ref)


def build():
    registry = {r['n']:r for r in read(EVIDENCE)['rows']}
    parents = {r['n']:r for r in read(PARENTS)['rows']}
    promoted = promoted_refs()
    outputs = {}
    OUT.mkdir(exist_ok=True)
    for name in ('development','validation'):
        candidates = []
        missing = Counter()
        rows = scope.load_split(name)
        for row in rows:
            cells = indexed_cells(row)
            pt = cells.get('pt')
            if not pt:
                missing['PT没有可评分参考'] += 1
                continue
            if cells['dl']['reference']!='S' or not same_coordinate(pt,cells['dl']):
                missing['DL没有通过或相同入口'] += 1
                continue
            if row['origin']=='original_180':
                ref = old_reference(row,registry,parents,pt)
            else:
                d = row['reference']['detail']
                reg = promoted[row['dataset']['symbol']]
                ref = {**reg,'parent':[d['start']-1,d['end']-1],'pairs':[],
                       'evidence':'旧测试已公开GT逐例PT原注与同入口OHLC复核'}
                if pt['reference']!='C':
                    ref['pairs'] = [{'a':a,'b':b,'separate':True}
                                    for wins in reg['witness_sets'] for a,b in zip(wins,wins[1:])]
            if ref is None:
                missing['缺同入口DL原注父窗或PT价带'] += 1
                continue
            candidates.append(validate(row,ref,pt))
        out = OUT/(name+'-参考.json')
        save_once(out,dict(role=name,cases=candidates,excluded=dict(missing)))
        outputs[out.name] = sha(out)
        print(name,len(candidates),dict(Counter((r['origin'],r['side'],r['grade']) for r in candidates)),
              'excluded',dict(missing),flush=True)
    save_once(OUT/'参考证据封存.json',dict(files=outputs, sources={str(p):sha(p) for p in (
        EVIDENCE,PARENTS,REGISTER,Path(__file__).resolve(),scope.OUT/'启用研究范围封存.json')}))


if __name__=='__main__':
    build()

