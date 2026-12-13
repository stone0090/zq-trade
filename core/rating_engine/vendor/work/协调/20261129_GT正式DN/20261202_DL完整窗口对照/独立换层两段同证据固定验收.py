"""Freeze a common structure proof and only score aggregate fixed-set outcomes."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import sys

from 本轮已验DL基线 import BASE,accepted,receipt,result
from 备用窗到行情首根的独立补图 import shape
from 实际独立换层贯穿两个判级点 import REPORT,replay,parallel
from 另源备用窗真实断层候选验收 import RESULT_FILE
from 截窗左缘前真实独立换层 import inspect, unbound
from 回访之间有独立实体换区 import confirm,work
from 旧突破候选回归验收 import read,write,check_before

HERE=Path(__file__).resolve().parent
LOCK=HERE/"真实断层贯穿DL两处候选冻结.json"
CONTROL=HERE/"两端实体换区价格不变量.json"


def sha(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def qualifies(r):
    return shape(r["chart"],r["point"]) is not None


def path(role):
    return HERE/f"{role}-换层共用判据验收.json"


def fingerprints():
    f=(Path(__file__),Path(shape.__code__.co_filename),Path(replay.__code__.co_filename),
       Path(inspect.__code__.co_filename),Path(confirm.__code__.co_filename),
       Path(work.__code__.co_filename),REPORT,RESULT_FILE,CONTROL,
       RESULT_FILE.parent/"裸图冻结.sha256",HERE/"本轮已验DL基线.py",
       receipt("development"),receipt("validation"))
    return {str(x):sha(x) for x in f}


def freeze():
    tested=read(REPORT)["stats"]
    assert tested["gain"]>=3 and tested["independent_gain"]>=2 and tested["loss"]==0
    dev=read(path("development"))
    assert dev["protected"] and dev["definition"]==fingerprints()
    assert dev["score"]["all"]["after"]["dl_hit"]==188
    write(LOCK,fingerprints())


def run(role):
    if role=="validation":
        assert read(LOCK)==fingerprints()
    rows,prior=accepted(role)
    pool=[]
    for r in rows:
        p=result(prior[r["id"]])
        if p[-1]=="S":
            pool.append(dict(id=r["id"],chart=r["dataset"],point=p[:3],checked=True))
    stats=Counter(n=len(rows),prescreen=len(pool))
    with ProcessPoolExecutor(6,mp_context=get_context("spawn")) as workers:
        tasks=[r for r,ok in zip(pool,workers.map(qualifies,pool,chunksize=5),strict=True) if ok]
    stats["nominations"]=len(tasks)
    changed={}
    for r,source in zip(tasks,parallel(tasks),strict=True):
        ident=r["id"]
        a,b=source["old"],source["new"]
        check_before(prior[ident],a)
        p,q=result(a),result(b)
        if p[:3]!=q[:3]:
            stats["coordinate_redirects_rejected"]+=1
            continue
        if p!=q:
            assert p[-1]=="S" and q[-1]=="C"
            changed[ident]={k:b[k] for k in BASE.PUBLIC if k in b}
            stats["early_changed"]+=source["early"] is True
    stats["changes"]=len(changed)
    observed=BASE.scope_score(rows,prior,prior|changed)
    protected=not any(z["losses"] for z in observed.values())
    for z in observed.values():
        z["gain_count"]=len(z["gains"])
        z["loss_count"]=len(z["losses"])
        if role=="validation":
            del z["gains"],z["losses"]
    write(path(role),dict(stats=stats,protected=protected,score=observed,
                          definition=fingerprints(),freeze=sha(LOCK) if role=="validation" else None))
    x=observed["all"]
    print(role,protected,x["before"]["dl_hit"],x["after"]["dl_hit"],dict(stats),flush=True)


if __name__=="__main__":
    job=sys.argv[1]
    if job in ("development","validation"):
        run(job)
    else:
        assert job=="freeze"
        freeze()
