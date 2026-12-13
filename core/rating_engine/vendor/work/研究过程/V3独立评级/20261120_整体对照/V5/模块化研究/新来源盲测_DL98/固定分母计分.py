"""计分只消费已封存的预测。空分母以 null 报告。"""
from collections import Counter,defaultdict
import json
from pathlib import Path
DIMS=('dl','pt','lk','sf','ty','dn')


def ratio(n,d):
    return dict(correct=int(n),total=int(d),percent=round(100*n/d,2) if d else None)


def score(pred,refs):
    if set(pred)!=set(refs):raise ValueError('Case coverage differs')
    total=Counter();prefix=Counter();eligible=Counter();dim=Counter();scored=Counter()
    groups=defaultdict(Counter);wrong=[]
    for k,r in refs.items():
        p=pred[k];cells=r['cells'];hits={}
        if not cells:raise ValueError('Whole case requires a reference')
        for c in cells:
            d=c['dim']
            if d not in DIMS or d in hits:raise ValueError('Invalid or duplicate dimension')
            hits[d]=(p['bar'],p['direction'],p['entry_sha'],p['grades'][d])==(c['at'],c['side'],c['input_sha'],c['reference'])
            dim[d]+=hits[d];scored[d]+=1
        for i,d in enumerate(DIMS):
            part=DIMS[:i+1]
            if all(j in hits for j in part):
                eligible[d]+=1;prefix[d]+=all(hits[j] for j in part)
        g=p['group']==r['group'];groups[r['group']].update(n=1,correct=g)
        total.update(n=1,whole=all(hits.values()),flat=sum(hits.values()),items=len(hits),group=g)
        if not all(hits.values()):wrong.append(k)
    return dict(prefix={d:ratio(prefix[d],eligible[d]) for d in DIMS},
                per_dimension={d:ratio(dim[d],scored[d]) for d in DIMS},
                whole=ratio(total['whole'],total['n']),flat=ratio(total['flat'],total['items']),
                opportunity=ratio(total['group'],total['n']),
                groups={g:ratio(v['correct'],v['n']) for g,v in groups.items()})


def old_scores():
    from 研究范围 import H,STUDY,OUT,scope
    read=lambda p:json.loads(p.read_text())
    meta=scope('regression');cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']].append(c)
    old=read(H/'95阶段逐例与来源验收.json')['stats'];report={}
    for v,name in [('162','旧外沿双试与跳回后完整180例.json'),('171','九十根边界反收后完整180例.json')]:
        raw=read(H/name)
        for split in ('all','development','validation'):
            selection=[m for m in meta if split=='all' or m['split']==split]
            ref={str(m['n']):dict(cells=cells[m['n']],group=m['group']) for m in selection}
            z=score({k:raw[k] for k in ref},ref);old_split=old[v][split]
            for d in DIMS:
                assert z['prefix'][d]['correct']==old_split[d] and z['prefix'][d]['total']==old_split['n_'+d]
            assert (z['flat']['correct'],z['flat']['total'],z['whole']['correct'],z['opportunity']['correct'])==(old_split['flat'],old_split['items'],old_split['whole'],old_split['group'])
            report.setdefault(v,{})[split]=z
    (OUT/'两套基线旧库冻结分数.json').write_text(json.dumps(report,ensure_ascii=False,indent=1))
    print('verified both versions, all three splits and all six denominators')
if __name__=='__main__':old_scores()
