"""Replay the seven frozen GT ratings without updating any application state."""
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.attention_v5 import classify_attention_v5
from core.opportunity_horizon import classify

SYMBOLS = "603233 300346 TBCH FOXA FLEX 002459 TGLS".split()
REPORT = ROOT / "openspec/changes/add-attention-v5-structure-watch/shadow_eval_7.md"


def main():
    release = json.loads((ROOT / "core/rating_engine/active_release.json").read_text())["release_sha"]
    lines = ["# 七例 GT 冻结评级影子对照", "", f"发布版本 `{release}`。两版使用同一系统卡。未注入交易日历，独立轮次只取 PT 结构字段，不从触点推断。", "",
             "|代码|截止|N|DL/PT/LK/SF|独立轮次|v4|v5|缺证|行情摘要前12位|",
             "|---|---|---|---|---|---|---|---|---|"]
    uri = (ROOT / "data/zqtrade.db").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        for symbol in SYMBOLS:
            rows = db.execute("""SELECT s.market, r.cutoff, r.result_json, r.source_sha
                FROM stocks s
                LEFT JOIN gt_analysis_inputs p ON p.stock_id=s.id AND p.cutoff=s.kline_end_time
                  AND p.original_sha256 IS json_extract(s.score_card_json,'$.input_evidence.sha256')
                JOIN gt_current_ratings r ON s.id=r.stock_id
                WHERE s.is_gt_sample=1 AND s.symbol=? AND r.release=?
                  AND r.cutoff=s.kline_end_time AND r.source_sha=CASE
                    WHEN json_extract(s.score_card_json,'$.input_evidence.dataset.period')='1h'
                    THEN json_extract(s.score_card_json,'$.input_evidence.sha256')
                    ELSE json_extract(p.evidence_json,'$.sha256') END""", (symbol, release)).fetchall()
            [(market, cutoff, raw, source)] = rows
            result = json.loads(raw)
            grades, card = result["grades"], result["score_card"]
            n = card["dl_result"].get("kline_count")
            pt = card.get("pt_result") or {}
            rounds = pt.get("clean_pt_rounds")
            evidence = dict(grades, card=card, market=market, cutoff_dt=datetime.fromisoformat(cutoff),
                            n=n, clean_pt_rounds=rounds, waiting_third=pt.get("waiting_third"),
                            structure_broken=card["dl_result"].get("structure_broken"),
                            excessive_release=(card.get("sf_result") or {}).get("excessive_release"))
            old, _ = classify(grades, card)
            new = classify_attention_v5(evidence)
            labels = "/".join(str(grades.get(k+"_grade")) for k in ("dl", "pt", "lk", "sf"))
            count = "缺" if rounds is None else rounds
            lines.append(f"|{symbol}|{cutoff}|{n if n is not None else '缺'}|{labels}|{count}|{old}|{new['horizon']}|{new['insufficient_evidence']}|{source[:12]}|")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
