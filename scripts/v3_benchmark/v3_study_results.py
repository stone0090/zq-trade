"""Verify saved artifacts and assemble the comparable case and dimension denominators."""
import argparse
from pathlib import Path
from evaluate_v3_frozen import read, save, fingerprint, validate_input
from v3_candidate_replay import predict, calibrated
from v3_entry_events import RATED, DIMS, measure_entry, measure_repeated_tests


def verified_cells(source,out,variant):
    suffix='-visits' if variant=='visits' else ''
    profiles={p.stem:read(p) for p in (out/('profiles'+suffix)).glob('*.json')}
    filename='entry-predictions-'+variant+'.json'
    base=read(out/filename)
    ds=read(source/'读图行情.json')
    manifest={r['n']:r for r in read(out/'manifest.json')}
    supplemental=read(out/'分时点入口索引.json')
    cells=[]
    for r in base:
        n=r['n']
        e=read(out/'entries'/f'{n:03}.json')
        name=read(out/'event-watch'/f'{n:03}.json')['profile']
        profile=profiles[name]
        assert r['split']==manifest[n]['split'] and e['cluster'] not in profile['train_clusters']
        bars=ds[str(n)]['bars'][:e['endpoint']+1]
        facts={**e['features'],**measure_entry(bars,e['side'])}
        if variant=='visits':
            facts.update(measure_repeated_tests(bars,e['side']))
        assert calibrated(profile,facts,e['grades'])==r['candidate']
        for d in DIMS:
            if r['reference'][d] in RATED:
                cells.append(dict(n=n,dim=d,at=e['endpoint'],side=e['side'],input_sha=e['input_sha'],
                                  reference=r['reference'][d],v3=r['current_v3'][d],candidate=r['candidate'][d]))
    for key,by_cut in supplemental.items():
        n=int(key)
        m=manifest[n]
        src={'dataset':ds[key],'sha256':m['sha']}
        validate_input(src)
        name=read(out/'event-watch'/f'{n:03}.json')['profile']
        assert m['cluster'] not in profiles[name]['train_clusters']
        ref=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(ref)==m['annotation_sha']
        for cut,dims in by_cut.items():
            result=predict(src,profiles[name],'long',int(cut))
            for d in dims:
                grade=ref[d+'_grade']
                if grade in RATED:
                    cells.append(dict(n=n,dim=d,at=int(cut),side='long',input_sha=result['entry_sha'],
                                      reference=grade,v3=result['original_grades'][d+'_grade'],
                                      candidate=result['grades'][d+'_grade']))
    expected={(n,d) for n in manifest for d in DIMS
              if read(source/f'{n:03}_逐维精读.json')[d+'_grade'] in RATED}
    assert len(cells)==len(expected) and {(c['n'],c['dim']) for c in cells}==expected
    save(out/f'full-{variant}-cells.json',cells)
    summary={}
    for scope in ('all','development','validation'):
        group=[c for c in cells if scope=='all' or manifest[c['n']]['split']==scope]
        table={}
        for dim in (*DIMS,'total'):
            subset=[c for c in group if dim=='total' or c['dim']==dim]
            table[dim]={'n':len(subset),**{arm:sum(c[arm]==c['reference'] for c in subset)
                                          for arm in ('v3','candidate')}}
        summary[scope]=table
    save(out/f'full-{variant}-scores.json',summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    for variant in ('events','visits'):
        verified_cells(args.source,args.output,variant)
