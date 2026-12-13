"""Apply the frozen LK rule on the approved PT and automatic-entry path."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BASE = ROOT / "合并-新肩收复核验/行情入口.py"
RULE = HERE / "判据.py"


class Worker:
    def __init__(self):
        self.prior = runpy.run_path(str(BASE))["Worker"]()
        self.deps = self.prior.deps
        self.model = self.prior.model
        self.evidence = runpy.run_path(str(RULE))["evidence"]

    def rate(self, market, previous=None):
        current = self.prior.rate(market) if previous is None else previous
        assert current["input_sha"] == self.deps.digest(market)
        old = current["prediction"]
        grades = old["grades"]
        if grades["dl"] != "S" or grades["lk"] != "B":
            return current
        engine, bank = self.model.engine, self.model.bank
        at, side, entry = self.model.point(old)
        observed, readings = [], []
        natural = engine.natural
        assess = engine.contours.assess

        def capture_vote(data, menu):
            result = natural(data, menu)
            trace = result["LK_whole_contour"]
            assert trace["sha"] == entry
            readings.append(trace["arms"])
            return result

        def capture_span(context, observation):
            assert self.deps.digest(context.dataset) == entry
            observed.append(observation)
            return assess(context, observation)

        menu = engine.menu(market)
        with patch.object(engine, "natural", capture_vote), patch.object(engine.contours, "assess", capture_span):
            raw = self.deps.at(bank, market, menu, (at, side), grades["dl"])
        assert self.model.point(raw) == (at, side, entry) and len(observed) == len(readings) > 0
        parent = observed[-1]["span"] if observed[-1] else None
        assert not parent or parent[1] <= at
        witness = self.evidence(market["bars"][:at+1], parent, side, readings[-1])
        if not witness["proposed"]:
            return current

        letters = {k: grades[k] for k in ("pt", "lk")}
        gate = self.deps.with_reference_letters
        repeat = gate(bank, market, menu, old, letters)
        if repeat["result"] != old:
            return {**current, "route": "gap_reentry_control_mismatch"}
        amended = gate(bank, market, menu, old, {**letters, "lk": "C"})
        output = amended["result"]
        assert self.model.point(output) == (at, side, entry)
        assert all(output["grades"][dim] == grades[dim] for dim in ("dl", "pt"))
        if not amended["effective"]:
            return {**current, "route": "gap_reentry_gate_rejected"}
        assert output["grades"]["lk"] == "C"
        return {**current, "prediction": output, "route": "gap_reentry_after_relocation",
                "proposal": "C", "evidence": witness}


def main():
    fixed = sys.argv[1:] == ["--frozen-lk"]
    assert fixed or not sys.argv[1:]
    sys.argv[1:] = []
    worker = Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            request = json.loads(line)
            result = worker.rate(request["market"], request["previous"]) if fixed else worker.rate(request)
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
