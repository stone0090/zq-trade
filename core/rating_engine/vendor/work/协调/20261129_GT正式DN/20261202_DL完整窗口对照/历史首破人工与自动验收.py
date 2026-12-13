"""Recompute strict DL and locate the earliest clock/direction mismatch on new historical charts."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

from 本轮已验DL基线 import automatic, result
from 多切点真实自动候选 import upstream
from 旧突破候选回归验收 import read, write
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

OUT = Path(__file__).resolve().parent / "历史真实首破裸图"
RAW = OUT / "行情输入.json"
NOTES = OUT / "首破逐图判读.md"
LOCK = OUT / "首破人工冻结.sha256"
RESULT = OUT / "首破完整原行情实际回执.json"


def labels(notes=NOTES):
    values = {}
    for line in notes.read_text().splitlines():
        if not line.startswith("|"):
            continue
        symbol, bar, side, grade, reason = (field.strip() for field in line.split("|")[1:-1])
        if grade not in ("S", "C", "U"):
            continue
        values[symbol] = {
            "at": int(bar[1:]) - 1 if bar.startswith("K") else None,
            "side": {"多": "long", "空": "short", "U": None}[side],
            "grade": grade,
            "reason": reason,
        }
    return values


def menu(worker, chart):
    choices = worker.ty.engine.menu(chart)
    assert choices["sha"] == digest(chart)
    ranks = {tuple(choices["coords"][j][:2]): rank
             for rank, j in enumerate(choices["order"], 1)}
    return choices, ranks


def check(job):
    row, target = job
    chart = row["prefix"]["dataset"]
    upstream.cold.__globals__["weights"]()
    source, rating = automatic(chart)
    assert source == row["prefix"]["sha256"]
    final = result(rating)
    worker = upstream.clock.runtime()
    at, side, grade = target["at"], target["side"], target["grade"]
    traced = {"known_clock": at is not None, "known_direction": side is not None}
    with worker.deps.threadpool_limits(limits=1):
        choices, ranks = menu(worker, chart)
        traced["full_ranking"] = [(point, rank) for point, rank in ranks.items() if rank <= 8]
        traced["auto_rank"] = ranks.get(final[:2])
        if at is not None and side is not None:
            wanted = (at, side)
            prefix = Context.freeze(chart, at, side).dataset
            _, own_ranks = menu(worker, prefix)
            _, own_rating = automatic(prefix)
            traced.update(reference=(*wanted, digest(prefix), grade), target_rank=ranks.get(wanted),
                          target_own_rank=own_ranks.get(wanted), auto_at_reference_stop=result(own_rating))
            if wanted in ranks:
                given = worker.deps.at(worker.ty.bank, chart, choices, wanted)
                traced["standard_given"] = (
                    given["bar"], given["direction"], given["entry_sha"], given["grades"]["dl"]
                )
                assert traced["standard_given"][:3] == traced["reference"][:3]
    return dict(symbol=row["symbol"], market=row["market"], source=source,
                human=target, automatic=final, dl_reason=rating["prediction"].get("dl_reason"),
                basis=rating.get("basis"), **traced)


def score(results):
    counts = Counter(n=len(results))
    for row in results:
        obj = row["human"]
        automatic = row["automatic"]
        known = row["known_clock"] and row["known_direction"]
        counts.update(direction_total=row["known_direction"],
                      direction_correct=row["known_direction"] and obj["side"] == automatic[1],
                      clock_total=row["known_clock"],
                      clock_correct=row["known_clock"] and obj["at"] == automatic[0],
                      point_total=known)
        if not known:
            continue
        reference = row["reference"]
        point = automatic[:3] == reference[:3]
        comparable = obj["grade"] in ("S", "C")
        given = row.get("standard_given")
        missed = not point
        counts.update(point_correct=point, strict_total=comparable,
                      strict_correct=comparable and point and automatic[-1] == obj["grade"],
                      fixed_total=bool(comparable and given),
                      fixed_correct=bool(comparable and given and given[-1] == obj["grade"]),
                      target_rank_missing=missed and row["target_rank"] is None,
                      target_was_top_at_own_close=missed and row["target_own_rank"] == 1,
                      target_picked_at_own_close=missed and row["auto_at_reference_stop"][:3] == reference[:3])
    return dict(counts)


def main():
    for line in LOCK.read_text().splitlines():
        expected, filename = line.split(maxsplit=1)
        assert sha256((OUT / Path(filename).name).read_bytes()).hexdigest() == expected
    refs = labels()
    rows = read(RAW)
    assert len(refs) == len(rows) == 21
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        results = list(pool.map(check, [(row, refs[row["symbol"]]) for row in rows]))
    write(RESULT, dict(frozen=sha256(LOCK.read_bytes()).hexdigest(), totals=score(results),
                       records=results))
    print(score(results), flush=True)
    for row in results:
        print(row["symbol"], row["human"]["at"], row["human"]["side"], row["human"]["grade"],
              row["automatic"][:2], row["automatic"][-1],
              "ranks close/full", row.get("target_own_rank"), row.get("target_rank"), flush=True)


if __name__ == "__main__":
    main()
