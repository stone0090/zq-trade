from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
import json,sys
from unittest.mock import patch
import numpy as np
from 旧区外往返研究入口 import predict, joint
from clock_return_runtime import previous
from 回踩事件 import read,SRC,STUDY,CUR
from scripts.v3_benchmark.modular_v5.contracts import digest,Context
from scripts.v3_benchmark.modular_v5.research_runtime_v14 import load

here=Path(__file__).resolve().parent
root=here.parent


def save(path,obj):
    if path.exists():
        assert read(path)==obj
    else:
        temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))
        temp.replace(path)


def run():
    market=read(SRC/'读图行情.json')
    meta=read(STUDY/'manifest.json')
    base=root/'公共入口_早次穿出后返回旧价带'
    audit=read(base/'研究版本核验.json')
    actual=read(base/'实际自动全库.json')
    assert audit['stats']['all']['exact']==68
    for filename,expected in audit['hashes'].items():
        assert sha256(Path(filename).read_bytes()).hexdigest()==expected
    index={r['n']:r for r in read(here/'目标价带保护的实际得失.json')['rows'] if r['role']=='auto'}
    assert len(index)==182
    profiles=read(STUDY/'learned-events.json')
    weights=read(CUR/'源外系数与完整开发系数.json')['held_source']
    fits=read(CUR/'来源隔离旧反应归属与整例.json')['models']
    source={m['n']:m['cluster'] for m in meta}
    held={m['cluster'] for m in meta if m['split']=='validation'}
    folder=here/'触价保护新增依赖'
    folder.mkdir(exist_ok=True)
    result={}
    for m in meta:
        n=m['n'];p=actual[str(n)];ds=market[str(n)]
        assert digest(ds)==m['sha'] and digest(Context.freeze(ds,p['bar'],p['direction']).dataset)==p['entry_sha']
        if p['grades']['dl']!='S' or not index[n]['outcomes']['touch']['reset']:
            result[str(n)]=p
            continue
        path=folder/f'{n}.json'
        if not path.exists():
            assert all(source[i]!=m['cluster'] and source[i] not in held for i in fits[m['cluster']]['train_cases'])
            model=load(STUDY,profiles[str(n)]['profile'])
            cache=read(root/'入口启动前原父窗长度/market_facts'/f'{n:03}.json')
            assert cache['market_sha']==m['sha']
            coords=cache['coords'];x=np.asarray(cache['original16'])
            picks=[j for j,c in enumerate(coords) if c[:2]==[p['bar'],p['direction']]]
            assert len(picks)==1
            probs=np.zeros((len(coords),2));probs[:,0]=1;probs[picks[0]]=[0,1]
            outer=previous.outer_clock
            def reuse_clock(snapshot,bundle,head):
                assert snapshot['sha256']==cache['market_sha']
                return outer.clocks.previous_predict(snapshot,outer.clocks.install_clock(bundle,x,probs))
            with patch.object(outer,'market_predict',reuse_clock),patch.object(joint,'proposals',return_value=(coords,x)):
                out=predict(dict(dataset=ds,sha256=m['sha']),model,weights[m['cluster']])
            save(path,out)
        out=read(path)
        assert out['old_range']['veto'] and out['old_range']['band']==index[n]['support']['band']
        assert out['old_range']['left']==index[n]['support']['left_touch'] and out['old_range']['right']==index[n]['support']['right_touch']
        assert all(out[k]==p[k] for k in ('bar','direction','entry_sha')) and out['source_sha']==m['sha']
        assert out['grades']=={d:('C' if d=='dl' else '不适用') for d in p['grades']}
        result[str(n)]=dict(bar=p['bar'],direction=p['direction'],entry_sha=p['entry_sha'],
                            grades=out['grades'],group=out['research_horizon'],research_variant=out['research_variant'])
    save(here/'触价保护隔离支线182例.json',result)
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    stats=defaultdict(Counter);groups=defaultdict(Counter);dims=defaultdict(Counter)
    changes=defaultdict(lambda:dict(gain=[],loss=[],group_gain=[],group_loss=[]))
    for m in meta:
        n=m['n'];p=result[str(n)];old=actual[str(n)]
        def hits(record):
            return {d:(record['bar'],record['direction'],record['entry_sha'],record['grades'][d])==
                    (c['at'],c['side'],c['input_sha'],c['reference']) for d,c in cells[n].items()}
        before=hits(old);now=hits(p);g=p['group']==m['group'];g0=old['group']==m['group']
        for scope in (m['split'],'all'):
            stats[scope].update(n=1,cells=len(now),exact=int(all(now.values())),flat=sum(now.values()),group=int(g))
            if all(now.values())!=all(before.values()):
                changes[scope]['gain' if all(now.values()) else 'loss'].append(n)
            if g!=g0:changes[scope]['group_gain' if g else 'group_loss'].append(n)
        groups[m['group']].update(n=1,correct=int(g))
        for d,v in now.items():dims[d].update(n=1,correct=int(v))
    affected=sorted(int(p.stem) for p in folder.glob('*.json'))
    assert len(affected)==5 and stats['all']['cells']==601
    save(here/'触价保护隔离支线计分.json',dict(stats=stats,changes=changes,groups=groups,dimensions=dims,
         computed=affected,reused=182-len(affected),unscored=182*6-stats['all']['cells']))
    print(dict(stats),dict(changes),flush=True)


if __name__=='__main__':
    run()
