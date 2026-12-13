"""Carry the earlier paid clock through the existing six-dimension runner."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 本轮已验DL基线 import automatic, result
from 历史首破人工与自动验收 import menu
from 多切点真实自动候选 import upstream
from 重复试边后同次释放首收 import PRECHECK, first_paid, sources
from 旧突破候选回归验收 import read, write
from scripts.v3_benchmark.modular_v5.contracts import Context, digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE = Path(__file__).resolve().parent
OUT = HERE / "重复试沿后同次释放保留短档完整补证.json"


def rate(chart, before, proof):
    point = result(before)
    if proof is None or first_paid(chart, point) != proof:
        return before, "no_shape"
    worker = upstream.clock.runtime()
    destination = proof["at"], proof["side"]
    own = Context.freeze(chart, *destination).dataset
    with worker.deps.threadpool_limits(limits=1):
        _, own_ranks = menu(worker, own)
        if own_ranks.get(destination) != 1:
            return before, "not_first_when_closed"
        choices, ranks = menu(worker, chart)
        if destination not in ranks:
            return before, "not_available"
        prior = worker.deps.at(worker.ty.bank, chart, choices, destination)
        new = worker.rate(chart, worker.ty.sf.rate(chart, prior))
        if point[-1] == "C" and result(new)[-1] != "C":
            return before, "retain_terminal_short_grade"
    assert result(new)[:3] == (*destination, digest(own))
    assert new["input_sha"] == digest(chart)
    return new, "original_chain_rescored"


def cold(job):
    chart = job["chart"]
    upstream.cold.__globals__["weights"]()
    source, before = automatic(chart)
    assert source == job["source"]
    p = result(before)
    proof = first_paid(chart, p)
    if "checked" in job:
        assert p == tuple(job["checked"])
    new, stage = rate(chart, before, proof)
    return plain(dict(source=source, old=before, new=new, proof=proof, stage=stage))


def batch(rows):
    if not rows:
        return []
    with ProcessPoolExecutor(min(6, len(rows)), mp_context=get_context("spawn")) as pool:
        return list(pool.map(cold, rows))


def main():
    known = read(PRECHECK)
    jobs = []
    for row in sources():
        if row["scope"] != "historical" or not first_paid(row["chart"], row["point"]):
            continue
        jobs.append(row | dict(checked=row["point"]))
    assert len(jobs) == known["counts"]["historical"]["selected"]
    totals = Counter()
    ledger = []
    for row, receipt in zip(jobs, batch(jobs), strict=True):
        old, new = (result(receipt[x]) for x in ("old", "new"))
        raw = row["reference"]
        ref = tuple(raw) if raw and raw[-1] in ("C", "S") else None
        totals.update(checked=1, eligible=ref is not None, gain=old!=ref==new, loss=old==ref!=new,
                      changed=old!=new, correct_before=old==ref, correct_after=new==ref)
        ledger.append(dict(symbol=row["chart"]["symbol"], target=raw,
                           old=old, new=new, actual=receipt))
        print(row["chart"]["symbol"], old[:2]+old[-1:], new[:2]+new[-1:], receipt["stage"], flush=True)
    write(OUT, dict(stats=totals, rows=ledger, precheck=sha256(PRECHECK.read_bytes()).hexdigest(),
                    recipe=sha256(Path(__file__).read_bytes()).hexdigest()))
    print(dict(totals), flush=True)


if __name__ == "__main__":
    main()
