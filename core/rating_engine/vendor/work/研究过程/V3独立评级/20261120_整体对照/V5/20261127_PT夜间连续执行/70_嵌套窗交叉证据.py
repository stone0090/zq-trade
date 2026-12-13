"""Check a stable same-price PT proof across nested observed windows."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('quote_options',ROOT/'65_正式位置的候选窗与PT预算.py')
windows=module_from_spec(spec)
spec.loader.exec_module(windows)
bench=windows.bench
OUT=windows.OUT
CONFIG=OUT/'嵌套窗交叉证据封存.json'
DEV=OUT/'development-嵌套窗交叉证据.json'
ACCEPT=OUT/'嵌套窗交叉证据准入.json'
ARMS=('keep_current','same_level_across_different_starts','same_level_plus_active_body')


def corroborates(candidate,other):
    p,q=candidate['line'],other['line']
    if not p['band'][0]<=q['center']<=p['band'][1] or not q['band'][0]<=p['center']<=q['band'][1]:
        return False
    shared=set(p['current_triangles'])&set(q['current_triangles'])
    return len(shared)>=3


def choose(frozen,market):
    official=next((q for q in frozen['options'] if 'official' in q['families']),None)
    base=official if official and official['line'] and official['line']['gate'] else None
    stable=dict.fromkeys(ARMS,base)
    if base or not official or frozen['dl']!='S':
        return stable,None
    left,right=official['window']
    proposals=[]
    for c in frozen['options']:
        v=c['line']
        if not v or not v['gate'] or len(v['current_triangles'])<3:
            continue
        a,b=c['window']
        if a>=left or b not in (right,min(frozen['at']-1,right)):
            continue
        old_enough=any(j<left for j in v['current_triangles'])
        still_active=any(left<=j<=right for j in v['current_triangles'])
        if old_enough and still_active:
            proposals.append(c)
    if not proposals:
        return stable,None
    ranked=[]
    for c in proposals:
        same=[o for o in proposals if corroborates(c,o)]
        unique_starts={q['window'][0] for q in same}
        if len(unique_starts)>=2:
            ranked.append((c,unique_starts))
    if not ranked:
        return stable,None
    c,starts=max(ranked,key=lambda x:(len(x[1]),max(x[1])-min(x[1]),-x[0]['window'][0]))
    stable[ARMS[1]]=c
    sign=1 if frozen['side']=='long' else -1
    outer=max(sign*z for z in c['line']['band'])
    t=market['bars'][frozen['at']]
    if sign*t['Open']<=outer<sign*t['Close']:
        stable[ARMS[2]]=c
    return stable,dict(corroborating_starts=sorted(starts),shared_side='published DL',published_window=official['window'])


def run(role, selected=None):
    scope=windows.trial.guard
    scope.load_split(role)
    source=OUT/role
    receipt=bench.read(source/'几何候选封存.json')
    settings=dict(trial=bench.sha(Path(__file__)),algorithm=bench.sha(ROOT/'65_正式位置的候选窗与PT预算.py'),
                  scope=bench.sha(scope.ACTIVE),variants=list(ARMS))
    if role=='development':
        bench.save_once(CONFIG,settings)
    else:
        assert role=='validation' and bench.read(CONFIG)==settings and selected in ARMS[1:]
        permit=bench.read(ACCEPT)
        assert permit['method']==selected and permit['dev_sha']==bench.sha(DEV)
    cases,_=bench.configure(role)
    metrics=defaultdict(lambda:defaultdict(Counter))
    answers=[]
    methods=(ARMS[0],selected) if selected else ARMS
    for raw,r in cases:
        p=source/(r['id']+'.json')
        assert bench.sha(p)==receipt['files'][r['id']]
        item=bench.read(p)
        market=raw['dataset']
        assert item['market_sha']==bench.digest(market)
        aligned=(item['at'],item['side'],item['entry'])==(r['at'],r['side'],r['prefix_sha'])
        opts,proof=choose(item,market)
        old=opts[ARMS[0]]
        prior=bool(old and aligned and bench.inside(old['line'],r))
        yes=r['grade']!='C'
        ret={}
        for mode in methods:
            pred=opts[mode]
            valid=bool(pred and aligned and bench.inside(pred['line'],r))
            for sample in ('all',r['grade'],r['side'],r['origin']):
                metrics[sample][mode].update(n=1,positive=yes,negative=not yes,
                   geometrical_hit=yes and valid,extra_positive=yes and valid and not prior,
                   prior_hit_lost=yes and prior and not valid,
                   output_addition=pred is not None and old is None,
                   added_false=not yes and aligned and pred is not None and old is None,
                   false_accept=not yes and aligned and pred is not None)
            ret[mode]=dict(new=pred,line_hit=valid)
        answers.append(dict(id=r['id'],n=r['n'],side=r['side'],gold=r['grade'],
                      formal_coordinates_align=aligned,proof=proof,outcomes=ret))
    bench.save_once(OUT/(role+'-嵌套窗交叉证据.json'),dict(role=role,config=bench.sha(CONFIG),
              objects=bench.sha(source/'几何候选封存.json'),metrics=metrics,cases=answers))
    for k,v in metrics['all'].items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    run(*sys.argv[1:])
