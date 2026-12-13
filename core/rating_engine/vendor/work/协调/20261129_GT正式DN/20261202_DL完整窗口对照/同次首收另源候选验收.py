"""Check the pre-registered clock and DL candidate on fresh frozen histories."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from 历史首破人工与自动验收 import labels
from 同次释放首收完整复算 import batch
from 同次首收另源行情抽样 import OUT
from 本轮已验DL基线 import result
from 旧突破候选回归验收 import read, write
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

HERE = Path(__file__).resolve().parent
OUTCOME = OUT / "完整行情候选验收.json"


def verify_file(checksum):
    for row in checksum.read_text().splitlines():
        h, path = row.split(maxsplit=1)
        assert sha256((HERE / path).read_bytes()).hexdigest() == h


def main():
    for name in ("预先锁定候选.sha256", "人工冻结.sha256"):
        verify_file(OUT / name)
    manual = labels(OUT / "独立首收逐图参考.md")
    charts = read(OUT / "行情输入.json")
    assert len(charts) == len(manual) == 13
    jobs = [dict(chart=row["prefix"]["dataset"], source=row["prefix"]["sha256"]) for row in charts]
    results = []
    stats = Counter(total=len(jobs))
    for row, v in zip(charts, batch(jobs), strict=True):
        target = manual[row["symbol"]]
        t, d, g = (target[k] for k in ("at", "side", "grade"))
        ref = (t,d,digest(Context.freeze(row["prefix"]["dataset"],t,d).dataset),g) if t is not None and d else None
        old, new = (result(v[k]) for k in ("old", "new"))
        sharp = ref is not None and g in ("C", "S")
        t0, t1 = (ref is not None and p[:3] == ref[:3] for p in (old,new))
        dl0, dl1 = (sharp and ref == p for p in (old,new))
        stats.update(known_clock=ref is not None, checked=bool(v["proof"]), changed=old!=new,
                     clock_before=t0, clock_after=t1, clock_gain=not t0 and t1,
                     clock_loss=t0 and not t1, strict_count=sharp, strict_before=dl0,strict_after=dl1,
                     gain=not dl0 and dl1, loss=dl0 and not dl1,
                     uncertain_clock=ref is None, changed_uncertain=ref is None and old!=new)
        rec = dict(symbol=row["symbol"], manual=target, reference=ref, old=old, new=new, native=v)
        results.append(rec)
        print(row["symbol"], (t,d,g), old[:2]+old[-1:], new[:2]+new[-1:], v["stage"], flush=True)
    write(OUTCOME, dict(results=results, stats=stats, locks={p.name:sha256(p.read_bytes()).hexdigest()
                       for p in (OUT / "预先锁定候选.sha256", OUT / "人工冻结.sha256")}))
    print(dict(stats), flush=True)


if __name__ == "__main__":
    main()
