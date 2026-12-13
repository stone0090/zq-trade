"""Validate and seal independent PT coordinates transcribed from archival notes."""
from collections import Counter
from csv import DictReader
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parent/'PT技术验证/原注具名反应补覆盖'


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,value):
    payload=json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n'
    if path.exists():
        assert path.read_text()==payload,path
    else:
        path.write_text(payload)


def coordinates(note):
    if re.search(r'K\s*\d+、\d+以及\d+',note):
        note=re.sub(r'(K\s*\d+、\d+以及)(\d+)',r'\1K\2',note)
    positions={int(p) for p in re.findall(r'K\s*(\d+)',note)}
    for group in re.findall(r'K\s*\d+(?:(?:、|及|与|和)\s*(?:K\s*)?\d+)+',note):
        positions.update(map(int,re.findall(r'\d+',group)))
    for lo,hi in re.findall(r'K\s*(\d+)\s*[–—~-]\s*K?\s*(\d+)',note):
        if 0<int(hi)-int(lo)<=15:
            positions.update(range(int(lo),int(hi)+1))
    return positions


def record(source,correction,market):
    coords=correction['coordinates']
    if coords=='-':
        return dict(status='excluded',reason=correction['note'],witnesses=[])
    points=list(map(int,coords.split(',')))
    assert len(points)>=3 and points==sorted(set(points))
    span=source['bounds']
    bands=source['reference_bands']
    assert len(bands)==1,source['n']
    lo,hi=bands[0]
    eps=max(abs(lo),abs(hi),1)*2e-7
    bars=market['bars']
    side=source['side']
    assert all(span[0]<=k<=span[1] for k in points)
    assert all(k in coordinates(source['pt_note']) for k in points), (points,source['pt_note'])
    assert all(bars[k]['High']>=lo-eps and bars[k]['Low']<=hi+eps for k in points), (source['n'],points)
    def inward(b):
        return b['High']<lo-eps if side=='long' else b['Low']>hi+eps
    def distance(b):
        return lo-b['High'] if side=='long' else b['Low']-hi
    def crosses(b):
        body=sorted((b['Open'],b['Close']))
        return body[0]<lo-eps and body[1]>hi+eps
    join=[]
    for a,b in zip(points,points[1:]+[span[1]+1]):
        exits=[k for k in range(a+1,b) if inward(bars[k])]
        if not exits:
            raise ValueError(f'{source["n"]} no detached candle after K{a} before K{b}')
        far=max(exits,key=lambda k:distance(bars[k]))
        join.append(dict(contact=a,first_entirely_inside=exits[0],furthest_inside=far,
                         peak_price=bars[a]['High' if side=='long' else 'Low'],
                         contact_time=bars[a]['time'],distance=distance(bars[far])))
    crosses_in_scope=[k for k in range(points[0],points[-1]+1) if crosses(bars[k])]
    return dict(status='registered',reason=correction['note'],witnesses=points,event_evidence=join,
                full_body_crosses_between_named_episodes=crosses_in_scope,
                triplet_alternatives=[list(p) for p in combinations(points,3)])


def build(role,write):
    p=ROOT/role
    source_seal=p/'输入封存.json'
    for path,want in load(source_seal)['files'].items():
        assert sha(p/path)==want
    sources=load(p/'原注与闭图索引.json')['records']
    transcribed=p/'原注逐例登记.tsv'
    with transcribed.open() as file:
        judgments={int(row['n']):row for row in DictReader(file,delimiter='\t')}
    assert set(judgments)=={a['n'] for a in sources}
    rows=[]
    failures=[]
    for source in sources:
        n=source['n']
        assert sha(Path(source['source_file']))==source['note_hash']
        try:
            proof=record(source,judgments[n],load(p/'匿名读图'/f"{source['code']}.json"))
        except (AssertionError,ValueError) as exc:
            failures.append(n)
            print("review source or detach",role,n,exc,flush=True)
            continue
        crosses=proof.get('full_body_crosses_between_named_episodes',[])
        if crosses:
            print('review body crosses',role,n,crosses,flush=True)
        rows.append(dict(id=source['id'],n=n,code=source['code'],note_hash=source['note_hash'],**proof))
    if write:
        assert not failures,failures
        assert not any(row.get('full_body_crosses_between_named_episodes',[]) for row in rows)
        receipt=dict(role=role,reference_origin='archived notes, frozen anonymous OHLC, no research prediction loaded',
                     files={q.name:sha(q) for q in (source_seal,transcribed,ROOT/'登记口径.md',Path(__file__))},
                     rows=rows)
        save(p/'登记封存.json',receipt)
    print(role,len(rows),dict(Counter(q['status'] for q in rows)),flush=True)


if __name__=='__main__':
    build(sys.argv[1],sys.argv[2]=='seal')
