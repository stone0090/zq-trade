"""Use the frozen independent shoulder rule on the preceding research market runtime."""
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
LIB=HERE.parent
ROOT=LIB.parent
PREVIOUS=LIB/"合并-末根开盘区失守/行情入口.py"
MODEL=HERE/"模型.json"
SHOULDERS=LIB/"双肩区间独立检验/肩部候选.py"
OBSERVATIONS=LIB/"整段真实成交与留源/整段观察.py"
LEVELS=ROOT/"末端逐层推进未回肩/规则.py"
TOUCH=LIB/"PT实访约束的整段/触带后收回.py"
DISPLAY=ROOT.parent/"PT正式接入候选/展示取证.py"


def scores(model,matrix):
    return ((np.asarray(matrix)-model["mean"])/model["scale"]) @ np.asarray(model["coef"]).T + model["intercept"]


def probabilities(model, vector):
    logits=scores(model,vector)
    weight=np.exp(logits-logits.max())
    return dict(zip(model["letters"],map(float,weight/weight.sum()),strict=True))


class Worker:
    def __init__(self):
        self.weights=json.loads(MODEL.read_bytes())
        self.prior=runpy.run_path(str(PREVIOUS))["Worker"]()
        self.deps,self.model=self.prior.deps,self.prior.model
        self.find=runpy.run_path(str(SHOULDERS))["generate"]
        self.baseline=runpy.run_path(str(OBSERVATIONS))["observations"]
        self.partitions=runpy.run_path(str(LEVELS))["segments"]
        self.touch=runpy.run_path(str(TOUCH))["describe"]
        self.evidence=runpy.run_path(str(HERE/"双肩读数.py"))["evidence"]
        self.display=runpy.run_path(str(DISPLAY))
        self.pt=self.model.prior.previous.pt
        self.pt_capture=self.display["observe"](self.pt)
        self.last_pt=None
        previous_rate=self.pt.rate

        def capture_pt(data,baseline=None):
            self.pt_capture.clear()
            answer=previous_rate(data,baseline)
            self.last_pt=answer
            return answer

        self.pt.rate=capture_pt

    def market_readout(self,market,prediction,menu):
        from scripts.v3_benchmark.modular_v5.lk_partial import legacy_cutoff

        engine,bank=self.model.engine,self.model.bank
        at,side,entry=self.model.point(prediction)
        bars=market["bars"][:at+1]
        collected=[]
        base=engine.contours.assess

        def capture(ctx,obs):
            assert self.deps.digest(ctx.dataset)==entry
            collected.append(obs)
            return base(ctx,obs)

        with patch.object(engine.contours,"assess",capture):
            result=self.deps.at(bank,market,menu,(at,side),prediction["grades"]["dl"])
        assert self.model.point(result)==(at,side,entry) and collected
        obs=collected[-1]
        original,spans,_,band=engine.observations(market,at,side)
        assert self.deps.digest(original.dataset)==entry
        agreement=spans["balance_envelope_64"]
        span=obs["span"] if obs else agreement if agreement==spans["balance_envelope_96"] else None
        active=legacy_cutoff(self.deps.Context.freeze(market,at,side,spans["selected_structure"]))
        direct=band.facts.get("selected_band")
        pt_span=active.parent
        if obs and not direct:
            answer=self.last_pt if self.last_pt else self.pt.rate(market)
            assert self.model.point(answer["prediction"])==(at,side,entry)
            mark=self.display["presentation"](answer,self.pt_capture).get("pt_mark")
            if mark:
                pt_span,direct=mark[:2],mark[2:]
        anatomy=None
        intervals={"left":None,"right":None}
        if span and span[-1]<active.launch:
            head=obs.get("head") if obs else None
            if obs and direct and pt_span:
                overlap=max(0,min(span[1],pt_span[1])-max(span[0],pt_span[0])+1)
                if overlap/(max(span[1],pt_span[1])-min(span[0],pt_span[0])+1)>=.5:
                    estimate=self.touch(bars,span,side,direct)
                    if estimate and estimate.get("head") is not None:
                        head=estimate["head"]
            anatomy=dict(span=span,head=head,bars=bars,side=side)
            cuts=self.partitions(bars,span)["segments"]
            candidates=self.find(bars,span,head,side,cuts)
            for role,possible in candidates.items():
                prediction_index=int(np.argmax(scores(self.weights["locator"][role],[x[2] for x in possible])))
                intervals[role]=list(possible[prediction_index][:2])
        observed=self.evidence(anatomy,intervals["left"],intervals["right"])
        previous=self.baseline(bars,span,side)
        probs=None
        if previous:
            features=previous[0]+previous[1]
            probs={name:probabilities(v,features+(observed if name=="independent" else []))
                   for name,v in self.weights["levels"].items()}
        return dict(spans=intervals,probability=probs,
                    propose=bool(probs and observed[0] and all(x["B"]>=self.weights["cut"] for x in probs.values())))

    def rate(self,market,before=None):
        self.last_pt=None
        from_previous=self.prior.rate(market) if before is None else before
        current=from_previous["prediction"]
        assert from_previous["input_sha"]==self.deps.digest(market)
        if (current["grades"]["dl"],current["grades"]["lk"])!=("S","A"):
            return from_previous
        engine,bank=self.model.engine,self.model.bank
        menu=engine.menu(market)
        judgment=self.market_readout(market,current,menu)
        if not judgment["propose"]:
            return dict(from_previous,evidence=judgment)
        regrade=self.deps.with_reference_letters
        letters={d:current["grades"][d] for d in ("pt","lk")}
        control=regrade(bank,market,menu,current,letters)
        if control["result"]!=current:
            return dict(from_previous,evidence=judgment,route="unreproduced_shoulder_control")
        after=regrade(bank,market,menu,current,{**letters,"lk":"B"})
        if not after["effective"] or after["result"]["grades"]["lk"]!="B":
            return dict(from_previous,evidence=judgment,route="ineffective_shoulder_rule")
        prediction=after["result"]
        assert self.model.point(prediction)==self.model.point(current)
        assert all(prediction["grades"][d]==current["grades"][d] for d in ("dl","pt"))
        return dict(from_previous,prediction=prediction,evidence=judgment,route="both_shoulders_support_B",proposal="B")


def main():
    frozen=sys.argv[1:]==["--frozen-lk"]
    assert frozen or not sys.argv[1:]
    sys.argv[1:]=[]
    worker=Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            row=json.loads(line)
            result=worker.rate(row["market"],row["previous"]) if frozen else worker.rate(row)
            print(json.dumps(result,allow_nan=False,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
