"""Read only caller-selected, same-entry rating projections. No replay or I/O."""
from dataclasses import dataclass
from collections.abc import Mapping


@dataclass(frozen=True)
class Field:
    value: int | bool | None
    source: str
    reason: str
    upper_bound: int | None = None


@dataclass(frozen=True)
class EvidenceReport:
    fields: dict[str, Field]
    provenance: dict

    def values(self):
        return {key: item.value for key, item in self.fields.items()}


def _upper(window):
    if "parents" not in window:
        return window.get("upper_rounds")
    bounds = []
    for parent in window["parents"]:
        for band in [parent["original"], *parent.get("comparisons", [])]:
            limit = band["upper_rounds"]
            if type(limit) is not int or limit < 0:
                return None
            bounds.append(limit)
    return max(bounds, default=None)


def extract_attention_evidence(snapshot, rating, *, native_receipt=None, basis=None):
    """Inputs must already be bound by the caller. Reject contradictory identifiers.

    selected_dl_span is inclusive. PT parent spans are recorded separately.
    """
    sections = dict(n="dl_result", clean_pt_rounds="pt_result",
                    structure_broken="dl_result", waiting_third="pt_result",
                    excessive_release="sf_result")
    claims = {key: [] for key in sections}
    identifiers = "release input_sha entry_sha cutoff direction span band".split()
    provenance = dict.fromkeys(identifiers)
    conflicts = set()
    bounds = []
    sources = [("snapshot", snapshot), ("rating", rating), ("native", native_receipt),
               ("basis", basis)]
    if isinstance(native_receipt, Mapping):
        sources.append(("native.basis", native_receipt.get("basis")))
    for name, obj in sources:
        if not isinstance(obj, Mapping):
            continue
        card = obj.get("score_card") or obj
        pred = obj.get("prediction") or {}
        for key in identifiers:
            for value in (obj.get(key), pred.get(key), card.get(key)):
                if value is not None:
                    if provenance[key] is not None and provenance[key] != value:
                        conflicts.add(key)
                    provenance[key] = value
        if name == "snapshot":
            continue
        for field, section in sections.items():
            block = card.get(section) or {}
            key = "kline_count" if field == "n" else field
            if block.get(key) is not None:
                claims[field].append((f"{name}.{section}.{key}", block[key]))
            if field != "n" and obj.get(key) is not None:
                claims[field].append((f"{name}.{key}", obj[key]))
        dl = card.get("dl_result") or {}
        span = obj.get("selected_dl_span", dl.get("selected_span"))
        if span is not None:
            valid = (isinstance(span, (list, tuple)) and len(span) == 2
                     and all(type(i) is int for i in span) and 0 <= span[0] <= span[1])
            if provenance["span"] is not None and provenance["span"] != span:
                conflicts.add("span")
            provenance["span"] = span
            claims["n"].append((name+".selected_dl_span", span[1]-span[0]+1 if valid else None))
        window = obj.get("platform_short_window")
        if window is None and "upper_rounds" in obj:
            window = obj
        if window:
            try:
                limit = _upper(window)
                if type(limit) is int and limit >= 0:
                    bounds.append((name+".platform_short_window", limit))
                    provenance["pt_parents"] = window.get("parents", [])
                    mark = window.get("mark")
                    if isinstance(mark, (list, tuple)) and len(mark) == 4:
                        if provenance["band"] is not None and provenance["band"] != mark[2:]:
                            conflicts.add("band")
                        provenance["band"] = mark[2:]
                    if window.get("mark"):
                        provenance["pt_mark"] = window["mark"]
            except (KeyError, TypeError, AttributeError):
                continue

    fields = {}
    for key, items in claims.items():
        source = ", ".join(path for path, _ in items)
        if conflicts:
            fields[key] = Field(None, source, "conflict: " + ", ".join(sorted(conflicts)))
        elif not items:
            fields[key] = Field(None, "", "missing")
        else:
            value = items[0][1]
            numeric = key in ("n", "clean_pt_rounds")
            valid = all(type(v) is (int if numeric else bool) and v == value
                        and (not numeric or v >= int(key == "n")) for _, v in items)
            fields[key] = Field(value if valid else None, source, "confirmed" if valid else "conflict")
    if bounds and not conflicts:
        source, limit = min(bounds, key=lambda item: item[1])
        rounds = fields["clean_pt_rounds"]
        waiting = fields["waiting_third"]
        if rounds.value is not None and rounds.value > limit:
            fields["clean_pt_rounds"] = Field(None, rounds.source+", "+source, "conflict", limit)
        elif rounds.reason == "missing":
            fields["clean_pt_rounds"] = Field(None, source, "upper_bound", limit)
        if limit < 2:
            if waiting.value is True:
                fields["waiting_third"] = Field(None, waiting.source+", "+source, "conflict")
            elif waiting.reason == "missing" and fields["clean_pt_rounds"].reason != "conflict":
                fields["waiting_third"] = Field(False, source, "upper_rounds < 2")
    return EvidenceReport(fields, provenance)
