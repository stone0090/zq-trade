"""Reproduce the complete locked milestone from raw quotes in both fixed splits."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

from 本轮已验DL基线 import BASE, accepted, automatic, result
from 多切点真实自动候选 import upstream
from 实际独立换层贯穿两个判级点 import replay
from 独立换层两段同证据固定验收 import LOCK, fingerprints, path, qualifies, sha
from 旧突破候选回归验收 import check_before, read, write

HERE = Path(__file__).resolve().parent
DEST = HERE / "严格DL阶段达标243条原始行情复验.json"


def raw(job):
    c=job["chart"]
    upstream.cold.__globals__["weights"]()
    source, prior=automatic(c)
    assert source==job["input"]
    p=result(prior)
    selected=p[-1]=="S" and qualifies(dict(chart=c,point=p[:3]))
    if not selected:
        return dict(old=prior,new=prior,visited=False,early=False,redirect=False)
    candidate=replay(dict(chart=c,point=p[:3],checked=True))
    check_before(prior,candidate["old"])
    after=candidate["new"]
    redirect=result(after)[:3]!=p[:3]
    return dict(old=prior,new=prior if redirect else after,visited=True,
                early=candidate["early"] is True and not redirect,redirect=redirect)


def merge_metrics(a,b):
    return {k:a[k]+b[k] for k in a.keys() & b.keys()}


def main():
    stamp=sha(LOCK)
    assert read(LOCK)==fingerprints()
    accepted_results={k:read(path(k)) for k in ("development","validation")}
    assert accepted_results["validation"]["freeze"]==stamp
    references={k:accepted(k) for k in accepted_results}
    work=[]
    for role,(rows,prior) in references.items():
        for record in rows:
            job=dict(chart=record["dataset"], input=record["input_sha"])
            work.append((role,record["id"],job))
    assert len(work)==243
    # Interleave sources without looking at labels or model outcomes.
    work.sort(key=lambda r:r[2]["input"])
    run=defaultdict(Counter)
    outputs=defaultdict(dict)
    changes=defaultdict(dict)
    with ProcessPoolExecutor(12,mp_context=get_context("spawn")) as pool:
        pending={pool.submit(raw,job):(role,ident) for role,ident,job in work}
        for i,f in enumerate(as_completed(pending),1):
            role, ident=pending[f]
            got=f.result()
            old,new=got["old"],got["new"]
            reference=references[role][1][ident]
            check_before(reference,old)
            p,q=result(old),result(new)
            assert p[:3]==q[:3]
            learn=outputs[role]
            learn[ident]={k:new[k] for k in BASE.PUBLIC if k in new}
            if p!=q:
                changes[role][ident]=learn[ident]
            run[role].update(raw_replays=1,nominated=got["visited"],changed=p!=q,
                             early_changed=got["early"] and p!=q,rejected_redirects=got["redirect"])
            if i%20==0 or i==243:
                print("原始行情实际已完成",i,"/243",flush=True)
    final={}
    for role,(rows,prior) in references.items():
        score=BASE.scope_score(rows,prior,outputs[role])
        assert all(not group["losses"] for group in score.values())
        finished={}
        for key,s in score.items():
            expected=accepted_results[role]["score"][key]
            assert (s["before"]==expected["before"] and s["after"]==expected["after"] and
                    len(s["gains"])==expected["gain_count"] and len(s["losses"])==expected["loss_count"])
            finished[key]={k:v for k,v in s.items() if k not in ("gains","losses")}
            finished[key].update(gain_count=len(s["gains"]),loss_count=len(s["losses"]))
        final[role]=finished
    assert final["development"]["all"]["after"]["dl_hit"]==188
    assert final["validation"]["all"]["after"]["dl_hit"]>=49
    both={scope:{arm:merge_metrics(final["development"][scope][arm],final["validation"][scope][arm])
          for arm in ("before","after")} for scope in ("all","old")}
    assert both["old"]["before"]==both["old"]["after"]
    assert sum(x["raw_replays"] for x in run.values())==243
    assert read(LOCK)==fingerprints()
    write(DEST,dict(locked=stamp,job=sha(Path(__file__)),candidate_verification=final,raw_stats=run,
                    combined=both,completed=True,protected=True))
    for label,v in both.items():
        print(label,v["after"],flush=True)


if __name__=="__main__":
    main()
