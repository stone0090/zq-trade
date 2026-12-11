"""Align historical coordinate ledgers without promoting text matches to truth."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
from .audit import read, save
from .contracts import digest


def run(study, source, out):
    trial=study/'V5/连续性核验'
    manifest={m['n']:m for m in read(study/'manifest.json')}
    cells=read(study/'full-visits-cells.json');indexed={(c['n'],c['dim']):c for c in cells}
    markets=read(source/'读图行情.json')
    notes={n:read(source/f'{n:03}_逐维精读.json') for n in manifest}
    records=[]
    # PT's reproduction explicitly binds its events to the parent ledger.
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    for filename,dim in [('SF先行段坐标监督.tsv','sf'),('SF末次调整留出坐标.tsv','sf'),('PT测试事件登记.tsv','pt')]:
        for line in (trial/filename).read_text().splitlines():
            values=line.split('\t');n,start,end=map(int,values[:3]);c=indexed.get((n,dim))
            note=notes[n][dim+'_note']
            tokens=set(map(int,re.findall(r'(?<!\d)(\d+)(?!\d)',note)))
            tokens_match=start in tokens and end in tokens
            # PT's old test ledger is tied to the original entry and may have a
            # different cutoff from this dimension's current frozen reference.
            h=parents.get(n)
            if dim=='pt' and h is None:
                raise ValueError(f'Missing original PT parent binding for {n}')
            at=c['at'] if dim=='sf' and c else h['at']
            side=c['side'] if dim=='sf' and c else h['side']
            entry_matches=bool(c and (at,side)==(c['at'],c['side']))
            record=dict(n=n,dimension=dim,split=manifest[n]['split'],source=str(trial/filename),
                span=[start,end],at=at,side=side,within_cutoff=0<=start<=end<at,
                endpoints_mentioned_in_note=tokens_match,entry_matches_current_reference=entry_matches,
                semantic_review='required',note=note,
                grade_reference=c['reference'] if c else None)
            records.append(record)
    for r in read(trial/'开发父窗监督.json'):
        n=r['n'];ds=markets[str(n)];bars=ds['bars'][:r['at']+1];c=indexed.get((n,'dl'))
        prefix=digest({**ds,'bars':bars,'cutoff':bars[-1]['time']})
        assert r['sha']==prefix and r['annotation_sha']==manifest[n]['annotation_sha']
        records.append(dict(n=n,dimension='parent',split=manifest[n]['split'],
            source=str(trial/'开发父窗监督.json'),span=[r['start'],r['end']],at=r['at'],side=r['side'],
            within_cutoff=0<=r['start']<=r['end']<=r['at'],
            touches_assessment_bar=r['end']==r['at'],
            entry_matches_current_reference=bool(c and (r['at'],r['side'],prefix)==(c['at'],c['side'],c['input_sha'])),
            semantic_review='existing_explicit_parent_ledger',note=r['note']))
    stats=defaultdict(Counter)
    for r in records:
        for scope in ('all',r['split']):
            z=stats[scope+'/'+r['dimension']]
            z.update(rows=1,within_cutoff=r['within_cutoff'],reference_clock_aligned=r['entry_matches_current_reference'])
            if r.get('touches_assessment_bar'):z['touches_assessment_bar']+=1
            if 'endpoints_mentioned_in_note' in r:z['endpoints_mentioned_in_note']+=r['endpoints_mentioned_in_note']
    issues=[r for r in records if not r['within_cutoff'] or not r['entry_matches_current_reference']
            or r.get('endpoints_mentioned_in_note') is False]
    save(out/'evidence_ledger_alignment.json',dict(stats=stats,issues=issues,records=records,
        warning='Endpoint text matching checks provenance consistency only. It does not prove shoulder/release/adjustment semantics. Original ledgers are unchanged.'))
    print(dict(stats));print('issues',[(r['n'],r['dimension'],r['span']) for r in issues])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
