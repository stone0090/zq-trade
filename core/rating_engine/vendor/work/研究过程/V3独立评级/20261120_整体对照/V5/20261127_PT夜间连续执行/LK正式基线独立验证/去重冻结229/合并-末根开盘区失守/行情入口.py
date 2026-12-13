"""Apply the observed session retreat to the preceding LK research runtime."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "合并-末段前史确认/行情入口.py"
RULE = HERE / "判据.py"


class Worker:
    def __init__(self):
        self.prior = runpy.run_path(str(BASE))["Worker"]()
        self.deps = self.prior.deps
        self.model = self.prior.model
        self.observe = runpy.run_path(str(RULE))["observe"]

    def rate(self, market, previous=None):
        current = self.prior.rate(market) if previous is None else previous
        old = current["prediction"]
        grades = old["grades"]
        assert current["input_sha"] == self.deps.digest(market)
        if grades["dl"] != "S" or grades["lk"] != "B":
            return current

        engine, bank = self.model.engine, self.model.bank
        at, side, entry = self.model.point(old)
        observations = []
        assess = engine.contours.assess

        def capture(context, observation):
            assert self.deps.digest(context.dataset) == entry
            observations.append(observation)
            return assess(context, observation)

        menu = engine.menu(market)
        with patch.object(engine.contours, "assess", capture):
            raw = self.deps.at(bank, market, menu, (at, side), grades["dl"])
        assert self.model.point(raw) == (at, side, entry) and observations
        if observations[-1]:
            parent = observations[-1]["span"]
        else:
            native, windows, _, _ = engine.observations(market, at, side)
            assert self.deps.digest(native.dataset) == entry
            short, long = (windows[f"balance_envelope_{n}"] for n in (64,96))
            parent = short if short == long else None
        assert not parent or parent[1] <= at
        observed = self.observe(market["bars"][:at+1], parent, side)
        if not observed["proposal"]:
            return current

        letters = {k: grades[k] for k in ("pt", "lk")}
        gate = self.deps.with_reference_letters
        before = gate(bank, market, menu, old, letters)
        if before["result"] != old:
            return {**current, "route": "opening_range_control_mismatch"}
        amended = gate(bank, market, menu, old, {**letters, "lk": "C"})
        prediction = amended["result"]
        assert self.model.point(prediction) == (at, side, entry)
        assert all(prediction["grades"][d] == grades[d] for d in ("dl", "pt"))
        if not amended["effective"]:
            return {**current, "route": "opening_range_gate_rejected"}
        assert prediction["grades"]["lk"] == "C"
        return {**current, "prediction": prediction, "route": "opening_range_supports_C",
                "proposal": "C", "evidence": observed}


def main():
    fixed = sys.argv[1:] == ["--frozen-lk"]
    assert fixed or not sys.argv[1:]
    sys.argv[1:] = []
    worker = Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            req = json.loads(line)
            result = worker.rate(req["market"], req["previous"]) if fixed else worker.rate(req)
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
