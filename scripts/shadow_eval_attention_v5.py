"""Replay the seven frozen GT ratings without updating any application state."""
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.attention_v5 import classify_attention_v5
from core.attention_v5_evidence import extract_attention_evidence
from core.data.attention_calendar import make_hourly_calendar
from core.data.market_clock import ZONES
from core.opportunity_horizon import classify

SYMBOLS = "603233 300346 TBCH FOXA FLEX 002459 TGLS".split()
REPORT = ROOT / "openspec/changes/add-attention-v5-structure-watch/shadow_eval_7.md"


def controls():
    start = date(2026, 12, 13)
    status = {date(2026, 12, i): "normal" for i in range(14, 28)}
    status[date(2026, 12, 14)] = "suspended"
    calendar = make_hourly_calendar(security_status=status)
    for label, n, broken in [("发育正例", 54, None), ("发育反例", 53, None),
                             ("成熟正例", 100, False), ("成熟反例", 100, True)]:
        mature = broken is not None
        card = dict(dl_result=dict(kline_count=n, structure_broken=broken),
                    pt_result=dict(clean_pt_rounds=2, waiting_third=mature),
                    sf_result=dict(excessive_release=False))
        evidence = dict(market="CN", cutoff_dt=start, dl_grade="S" if mature else "C",
                        pt_grade="C", lk_grade="B", sf_grade="1st",
                        **extract_attention_evidence({}, card).values())
        result = classify_attention_v5(evidence, calendar)
        yield label, evidence, result


def main():
    release = json.loads((ROOT / "core/rating_engine/active_release.json").read_text())["release_sha"]
    lines = ["# 七例 GT 冻结评级影子对照", "", f"发布版本 `{release}`。同卡只读测算，仅计交易所日程，未核验个股停复牌。",
             "缺证列列出五个结构字段中无精确值的项，含分支可选项。LK/SF 不适用也不能通过共同门槛。所有结果均无交易及通知资格。", "",
             "|代码|截止|DL/PT/LK/SF|future_14d_hours|v4|v5|缺证|已确认否决|行情摘要前12位|",
             "|---|---|---|---|---|---|---|---|---|"]
    uri = (ROOT / "data/zqtrade.db").as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for symbol in SYMBOLS:
            rows = db.execute("""SELECT s.market, r.cutoff, r.result_json, r.source_sha, r.input_sha
                FROM stocks s
                LEFT JOIN gt_analysis_inputs p ON p.stock_id=s.id AND p.cutoff=s.kline_end_time
                  AND p.original_sha256 IS json_extract(s.score_card_json,'$.input_evidence.sha256')
                JOIN gt_current_ratings r ON s.id=r.stock_id
                WHERE s.is_gt_sample=1 AND s.symbol=? AND r.release=?
                  AND r.cutoff=s.kline_end_time AND r.source_sha=CASE
                    WHEN json_extract(s.score_card_json,'$.input_evidence.dataset.period')='1h'
                    THEN json_extract(s.score_card_json,'$.input_evidence.sha256')
                    ELSE json_extract(p.evidence_json,'$.sha256') END""", (symbol, release)).fetchall()
            [(market, cutoff, raw, source, input_sha)] = rows
            result = json.loads(raw)
            grades, card = result["grades"], result["score_card"]
            dt = datetime.fromisoformat(cutoff)
            if dt.tzinfo:
                dt = dt.astimezone(ZoneInfo(ZONES[market.lower()]))
            snapshot = dict(release=release, cutoff=cutoff, input_sha=input_sha,
                            entry_sha=result["record"])
            report = extract_attention_evidence(snapshot, result)
            evidence = dict(grades, card=card, market=market, cutoff_dt=dt, **report.values())
            old, _ = classify(grades, card)
            new = classify_attention_v5(evidence, make_hourly_calendar(symbol=symbol, as_of=dt))
            labels = "/".join(str(grades.get(k+"_grade")) for k in ("dl", "pt", "lk", "sf"))
            missing = ", ".join(k for k, f in report.fields.items() if f.value is None)
            rounds = report.fields["clean_pt_rounds"]
            veto = "—"
            if rounds.reason == "upper_bound" and rounds.upper_bound < 2:
                veto = f"{rounds.source} 最多 {rounds.upper_bound} 轮，排除等待第三轮"
            lines.append(f"|{symbol}|{cutoff}|{labels}|{new['future_14d_hours']}|{old}|"
                         f"{new['horizon']}|{missing}|{veto}|{source[:12]}|")
    lines.extend(["", "## 合成对照（非 GT）", "",
                  "CN 截止 2026-12-13，次日全天停牌，其余正常。均为两轮、LK=B、SF=1st、无过度释放。成熟组明确等待第三轮，仅切换破位标志。", "",
                  "|夹具|DL/PT|n + future_14d_hours|破位|v5|", "|---|---|---|---|---|"])
    for label, e, result in controls():
        n, hours = e["n"], result["future_14d_hours"]
        lines.append(f"|{label}|{e['dl_grade']}/{e['pt_grade']}|{n}+{hours}={n+hours}|"
                     f"{e['structure_broken']}|{result['horizon']}|")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
