"""Require qualifying DL evidence to belong to the active, confirmed price area."""


def commitment(row):
    """Find a conservative boundary before the active area could have existed."""
    end = row["end"]
    size = row["counts"].get("selected_structure") or 0
    fallback = [row["counts"].get(f"balance_envelope_{limit}") or 0 for limit in (32,64,96)]
    side = row["direction"]
    witnesses = []

    def add(first, source):
        # The maximum possible count includes transitional candles after the
        # cut. No later start or artificial gap is selected to get under 90.
        if 0 <= first <= end and end - first + 1 < 90:
            witnesses.append({"start": first, "end": end, "source": source})

    for reset in row["resets"]:
        if reset["wide"] and not reset["prior_current"]:
            add(reset["j"], "持续旧价带已被独立换区")
    for move in row["moves"]:
        shift = 1 if move["direction"] == "long" else -1
        verified = any(reset["side"] == shift and abs(reset["j"] - move["start"]) <= 8
                       for reset in row["resets"])
        if verified and move["separation"] >= 2:
            add(move["start"], "持续离开旧价带并获收线确认")
        if 0 < size < 90 and move["direction"] != side and move["separation"] >= 3:
            add(move["start"], "持续整段换区且未回到旧交易中心")
    if 0 < size < 90 and row["geometry"]["supported"]:
        for gap in row["gaps"]:
            add(gap["start"], "跳空远离旧区后的独立成交")
        if sum(0 < amount < 90 for amount in fallback) >= 2:
            for evidence in row["opposite"] or ():
                add(evidence["departed"][0], "旧试价与新试价间发生完整离区运行")
            for move in row["moves"]:
                if move["direction"] == side:
                    add(move["start"], "回测宽窗前已转入较窄的独立价区")
    # When independent witnesses disagree, keep the longest supported span.
    return min(witnesses, key=lambda r: r["start"], default=None)
