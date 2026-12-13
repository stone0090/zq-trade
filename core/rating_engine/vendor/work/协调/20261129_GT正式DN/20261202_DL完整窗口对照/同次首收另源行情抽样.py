"""Find fresh released and unextended tests before inspecting the selector."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import runpy

from 历史已收时段抽样 import ROOT, freeze, local, prospects
from 历史首破人工与自动验收 import RAW as PREVIOUS
from 历史自动终判队列 import RAW
from 历史终判市场方向补足 import EXTRA
from 历史旧价回返独立抽样 import RAW_CUTS
from 历史足长收敛真实自动入口 import QUEUE
from 重复试边后同次释放首收 import first_paid
from 首收待推进的原筛 import first_paid as unguarded
from 旧突破候选回归验收 import read, write

OUT = Path(__file__).resolve().parent / "另源首收与后续推进裸图"


def previous_symbols():
    sources = [read(PREVIOUS), *(read(p)[key] for p,key in
                                ((RAW,"records"),(EXTRA,"records"),(RAW_CUTS,"rows"),(QUEUE,"rows")))]
    return {(r["market"], r["symbol"].upper()) for batch in sources for r in batch}


def main():
    skip = previous_symbols()
    stats = Counter()
    enroll = defaultdict(list)
    for market, symbol, path, source, ends in local():
        if (market,symbol) in skip:
            continue
        frame = source["payload"]["frame"]
        bars = [dict(zip(frame["columns"], row, strict=True)) for row in frame["data"]]
        shapes = {}
        for a, d, day, _, _ in prospects(source["payload"], ends):
            stats["historical_cutoffs"] += 1
            chart = {"bars": bars[a-299:a+1]}
            with_confirmation = first_paid(chart, (299,d)) is not None
            without_confirmation = with_confirmation or unguarded(chart, (299,d)) is not None
            if not without_confirmation:
                continue
            key = market,d,with_confirmation
            token = sha256(f"paid-clock-v2/{market}/{symbol}/{ends[a]}".encode()).hexdigest()
            if key not in shapes or token < shapes[key][0]:
                shapes[key] = (token, day, symbol, path, a)
            stats["/".join((market,d,str(with_confirmation)))] += 1
        for key, record in shapes.items():
            enroll[key].append(record)
    keep = []
    used = set()
    for (market,d,verified), candidates in sorted(enroll.items(), key=lambda x:(not x[0][-1], x[0])):
        in_arm = 0
        dates = set()
        for token,day,symbol,path,a in sorted(candidates):
            if (market,symbol) in used or day[:7] in dates:
                continue
            from 历史已收时段抽样 import datetime, ZoneInfo, ZONES
            cached = read(path)
            days = [datetime.fromisoformat(s).astimezone(ZoneInfo(ZONES[market])).isoformat()
                    for s in cached["payload"]["attrs"]["closed_bar_times"]]
            try:
                row, source = freeze(cached,a,d,market,symbol,days)
            except (ValueError, OSError, AssertionError):
                continue
            keep.append(row | dict(lineage=source, arm=(market,d,verified), sampling=token))
            used.add((market,symbol))
            dates.add(day[:7])
            in_arm += 1
            if in_arm >= (3 if verified else 1):
                break
    assert keep
    (OUT / "单品种裸图").mkdir(parents=True, exist_ok=True)
    quote = OUT / "行情输入.json"
    visible = [{k:r[k] for k in ("market","symbol","prefix","at","side","end")} for r in keep]
    write(quote, visible)
    write(OUT / "来源及抽样冻结.json", dict(method=sha256(Path(__file__).read_bytes()).hexdigest(),
          signal=sha256(Path(first_paid.__code__.co_filename).read_bytes()).hexdigest(),
          input=sha256(quote.read_bytes()).hexdigest(), cases=keep, counts=stats))
    draw = runpy.run_path(str(ROOT / "20261130_DL反例补样" / "准备裸图.py"))["draw"]
    draw.__globals__["OUT"] = OUT
    for row in visible:
        print(row["market"], draw(row), row["prefix"]["dataset"]["cutoff"], flush=True)
    print(dict(stats), len(visible), flush=True)


if __name__ == "__main__":
    main()
