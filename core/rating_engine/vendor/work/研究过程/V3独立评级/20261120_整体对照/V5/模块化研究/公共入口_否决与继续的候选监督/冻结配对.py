from collections import defaultdict
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
STUDY = ROOT.parents[1]
CUR = ROOT/'PT穿回旧价带后的重新测试'


def read(path):
    return json.loads(path.read_text())


def run():
    choices = read(OUT/'仅行情收线和方向.json')
    actual = read(CUR/'实际自动全库.json')
    source = read(STUDY/'manifest.json')
    refs = defaultdict(list)
    for cell in read(STUDY/'full-visits-cells.json'):
        refs[str(cell['n'])].append(cell)
    cache = read(Path(read(ROOT/'active_research_control.json')['context_receipts']))['records']
    old_changes = read(ROOT/'PT旧反应在所选价带越线后的有效性/上下文变更回执.json')
    current = read(CUR/'连续两根离带行情封存.json')
    rows = []
    for m in source:
        n = str(m['n'])
        c = refs[n]
        p = actual[n]
        z = choices[n]
        assert m['sha']==z['sha'] and z['points']['base']==[p['bar'],p['direction']]
        veto = len(c)==1 and (c[0]['dim'],c[0]['reference'])==('dl','C')
        results = {}
        for arm,point in z['points'].items():
            hits = []
            pos = []
            for cell in c:
                right = [cell['at'],cell['side']]==point
                pos.append(right)
                if not right:
                    hits.append(False)
                    continue
                key = f"{n}/{point[0]}_{point[1]}"
                ctx = cache[key]
                change = current[key]
                assert ctx['input_sha']==change['sha']==cell['input_sha']
                if point==z['points']['base']:
                    assert p['entry_sha']==cell['input_sha']
                    value = p['grades'][cell['dim']]
                else:
                    prior = old_changes.get(key,ctx)['grades']
                    assert prior['pt']==change['base']
                    if prior['pt']==change['new'] or cell['dim'] in ('dl','lk'):
                        value = prior[cell['dim']]
                    elif cell['dim']=='pt':
                        value = change['new']
                    else:
                        value = None
                hits.append(None if value is None else value==cell['reference'])
            results[arm] = dict(position=all(pos),flat=sum(h is True for h in hits),
                                unknown=sum(h is None for h in hits),
                                exact=all(h is True for h in hits),
                                possible=all(h is not False for h in hits))
        rows.append(dict(n=int(n),split=m['split'],only_dl_c=veto,points=z['points'],results=results))
    stats = {}
    for split in ('all','development','validation'):
        group = [r for r in rows if split=='all' or r['split']==split]
        stats[split] = {}
        for arm in choices['1']['points']:
            s = {}
            for mask,suffix in ((group,''),([r for r in group if r['only_dl_c']],'_C')):
                for metric in ('position','exact','possible','flat','unknown'):
                    s[metric+suffix] = sum(r['results'][arm][metric] for r in mask)
                for metric in ('position','exact'):
                    for sign in ('gain','loss'):
                        s[f'{metric}_{sign}{suffix}'] = [
                            r['n'] for r in mask
                            if r['results'][arm][metric] != r['results']['base'][metric]
                            and r['results'][arm][metric]==(sign=='gain')]
            s['changed_points']=sum(r['points'][arm]!=r['points']['base'] for r in group)
            stats[split][arm]=s
    assert (stats['all']['base']['exact'],stats['all']['base']['flat'],stats['all']['base']['position'])==(65,333,131)
    assert sum(r['only_dl_c'] for r in rows)==45 and stats['all']['base']['exact_C']==21
    result=dict(stats=stats,rows=rows)
    path=OUT/'全库静态整例与入口得失.json'
    if path.exists():assert read(path)==result
    else:path.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    for s,arms in stats.items():
        for a,v in arms.items():
            print(s,a,*[v[k] for k in ('position','exact','possible','flat','unknown','position_C','exact_C','position_gain_C','exact_loss_C')])
    for arm in choices['1']['points']:
        if arm!='base':
            print(arm,[(s,a[arm]['exact_gain'],a[arm]['exact_loss']) for s,a in stats.items()])


if __name__=='__main__':
    run()
