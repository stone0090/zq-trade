"""Read-only audit of current instrument DL=S ratings on the saved inputs."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from datetime import datetime
from functools import lru_cache
import json
from multiprocessing import get_context
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPAIRS = ROOT / "20261204_DL同段修复"
RELEASE = ROOT / "20261202_DL正式发布"
sys.path[:0] = [str(REPAIRS), str(RELEASE)]
from 试算 import initialize, read


def inventory():
    from deploy import APP, ENTRY, RETAINED_RECEIPT, live_source, sha
    from scripts.v3_benchmark.modular_v5.contracts import Context, digest

    _, _, _, path, _ = live_source()
    source = read(RETAINED_RECEIPT)
    assert sha(APP / ENTRY) == source["entry"]
    rows, unavailable, counts = [], [], Counter()
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        data = conn.execute("""SELECT id,symbol,symbol_name,market,dl_grade,score_card_json FROM stocks
            WHERE is_gt_sample=0 AND end_date IS NULL AND monitoring_state='enabled' ORDER BY market,symbol""")
        for r in data:
            row = {k: r[k] for k in ("id","symbol","symbol_name","market")}
            card = json.loads(r["score_card_json"] or "{}")
            current, frozen = card.get("six_dimension_rating"), card.get("input_evidence")
            counts[r["market"],r["dl_grade"] or "missing"] += 1
            if not current or not frozen or current["release"] != source["release"]:
                unavailable.append(row | {"dl": r["dl_grade"],"reason":"缺当前入口的冻结评级"})
                continue
            chart = frozen["dataset"]
            pred = current["prediction"]
            if (chart["symbol"] != r["symbol"] or current["input_sha"] != frozen["sha256"]
                    or frozen["sha256"] != digest(chart) or pred["grades"]["dl"] != r["dl_grade"]):
                unavailable.append(row | {"dl":r["dl_grade"],"reason":"保存输入或评级摘要不一致"})
                continue
            if r["dl_grade"] != "S":
                continue
            prefix = Context.freeze(chart,pred["bar"],pred["direction"])
            assert digest(prefix.dataset) == pred["entry_sha"]
            rows.append(row | {"snapshot": frozen, "rating": current})
    count = {" / ".join(key): value for key,value in sorted(counts.items())}
    return dict(at=datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds"),
                entry=source["entry"],counts=count, unavailable=unavailable, rows=rows)


def departures(bars, end):
    """Surface persistent signed relocations for individual chart inspection."""
    o,h,l,c = np.asarray([[bar[k] for k in ("Open","High","Low","Close")] for bar in bars]).T
    m = (o+c)/2
    previous = np.r_[c[0],c[:-1]]
    true_range = np.maximum(h-l,np.maximum(abs(h-previous),abs(l-previous)))
    found = []
    for j in range(max(64,end-88),end-11):
        u = float(np.median(true_range[j-48:j]))
        if u <= 0:
            continue
        for s in (-1,1):
            old = s*m[j-64:j]
            rail = float(np.quantile(old,.90))
            centre = float(np.median(old))
            tail = s*m[j:end+1]
            if not (s*c[j-1] <= rail < min(s*c[j:j+2])):
                continue
            inner = float(np.quantile(tail,.15))
            near = float(np.median(tail[:12]))
            now = float(np.median(tail[-12:]))
            if min(near,now) <= rail + u or inner <= centre + u or float(tail.min()) <= centre:
                continue
            distance = min(near,now) - rail
            found.append(dict(start=j, direction="long" if s==1 else "short", old_rail=s*rail,
                              centre=s*centre, typical=u, separation=distance/u, count=end-j+1))
    return found


@lru_cache(maxsize=1)
def tools():
    from 跨期回访间另有完整运行 import components, opposite_move
    from 回访之间有独立实体换区 import confirm
    from scripts.v3_benchmark.modular_v5.facts import plain
    from v3_entry_events import measure_entry
    from 延续跌离 import screen
    from 同段边界 import new_area
    engine, _, _, grade = components()
    context = grade.__globals__
    return (engine, context["evidence"],context["saved_heads"](),opposite_move,confirm,
            context["market_resets"],plain,measure_entry,screen,new_area)


def inspect_structure(ds, pred):
    engine, evidence, heads, opposite, confirm, resets, plain, measure_entry, retained, new_area = tools()
    t,d=pred["bar"],pred["direction"]
    bars=ds["bars"][:t+1]
    end=t-int(measure_entry(bars,d)["proposal_bars"])
    with engine.deps.threadpool_limits(limits=1):
        _,spans,counts,_ = engine.ty.engine.observations(ds,t,d)
        geometry = evidence(bars,d,heads)
    proof = confirm(bars,d,geometry)
    reverse = opposite(bars,d,geometry) if geometry["supported"] else None
    events = resets(bars,t,d,end).get("0.5",[]) if end>=90 else []
    change = departures(bars,end)
    return plain(dict(stamp=pred["entry_sha"],at=t,direction=d,date=bars[-1]["time"],
                      group=pred["group"],end=end,spans=spans,counts=counts,geometry=geometry,
                      detached=proof,opposite=reverse,resets=events,moves=change,
                      current_boundary=new_area(bars,d,t,end,spans.get("selected_structure")),
                      retained_boundary=retained(ds,{"prediction":pred})))


def inspect(row):
    identity = {k:row[k] for k in ("id","symbol","symbol_name","market")}
    return {**identity,**inspect_structure(row["snapshot"]["dataset"],row["rating"]["prediction"])}


if __name__ == "__main__":
    initialize()
    if sys.argv[1] == "inventory":
        print(json.dumps(inventory(),ensure_ascii=False,indent=2),flush=True)
    else:
        saved=read(HERE / "冻结快照.json")
        with ProcessPoolExecutor(6,mp_context=get_context("spawn"),initializer=initialize) as pool:
            results=list(pool.map(inspect,saved["rows"],chunksize=3))
        print(json.dumps(results,ensure_ascii=False,indent=2),flush=True)
