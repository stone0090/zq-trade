"""Isolated PT release entry. A request contains only frozen hourly market data."""
from core.rating_engine.paths import REPO_ROOT
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Callable
from unittest.mock import patch
import json
import os
import runpy
import sys

HERE = Path(__file__).resolve().parent
NIGHT = HERE.parent
STUDY = NIGHT / 'PT持续目标'
REPO = REPO_ROOT
sys.path.insert(0, str(REPO))
from core.rating_engine.legacy_releases import RELEASE_173_SHA
from core.rating_engine.manifest import read_nested_release

BASE_WORKER = NIGHT / 'PT整库验收/固定入口试验.py'
EXTRACTOR = NIGHT / 'PT分档230/取证.py'
RANGE_MODEL = STUDY / '同段归属/补证规则封存.json'
RUN_PATH = runpy.run_path


@lru_cache(maxsize=None)
def import_study(path):
    parent = str(Path(path).parent)
    sys.path.insert(0, parent)
    try:
        return RUN_PATH(path)
    finally:
        sys.path.remove(parent)


def cached_path(path, init_globals=None, run_name=None):
    if init_globals is None and run_name is None:
        return import_study(str(Path(path).resolve()))
    return RUN_PATH(path, init_globals, run_name)


@lru_cache(maxsize=None)
def source(path):
    return runpy.run_path(str(STUDY / path))


@dataclass(frozen=True)
class Rule:
    name: str
    from_grades: str
    to_grade: str | Callable
    check: Callable
    requires_reading: bool = True


def direct(path, method):
    return source(path)[method]


def rules(model):
    helper = runpy.run_path(str(HERE / '窗口接入.py'))['make_routes'](source, model)

    def window(name, grades):
        check, apply = helper[name]
        return Rule(name, grades, apply, check)

    gap = source('缺口外沿独立试价/当前段实际门禁.py')

    def old_rt(data, p, reading):
        native = direct('C档有效外沿/接回正式门禁.py', 'quote_proof')
        corroboration = direct('C档有效外沿/接回正式门禁.py', 'corroboration')
        result = native(data['bars'][:p['bar'] + 1], p['bar'], p['direction'], reading)
        return result if (result and result['engaged'] and result['no_supported_band']
                          and not corroboration(data, p, result)) else None

    def pending(data, p, reading):
        result = direct('C档待确认试价/开发核对.py', 'evidence')(data, p, reading, model)
        if result and result['marks'] and result['old_band'][0] <= result['entry_price'][1] <= result['old_band'][1]:
            if all(w['outcome'] == 'existing_third_remained_pending' and len(w['now_qualifying']) < 3
                   for w in result['marks']):
                return result

    def exact_s(data, p, reading):
        observed = direct('S档强反应/退回整理核心/开发核验.py', 'study')(data, p, reading)
        return next((q for q in observed or [] if q['exact'] and all(q['full_bodies_beyond_core'][:2])
                     and q['cross'] and q['terminal_holds']), None)

    def nested_c(data, p, reading):
        result, reason = direct('C档两轮新位/开发核验.py', 'scan_history')(data, p, reading)
        return result

    def launch_failure(data, p, reading):
        module = source('三轮共价与实体/价位与启动整链.py')
        proof = module['proof']
        geometry = (proof['resolve'](data, p, reading['prelaunch'], reading['band'], reading['launch'])
                    if reading else proof['fallback'](data, p))
        if geometry:
            extreme = module['extremes']['evidence'](data, p, geometry)
            verdict = module['classify'](data, p, geometry, extreme)
            return verdict if any(verdict['flags'].values()) else None

    def final_gap(data, p, reading):
        value = gap['facts']['proposal'](data, p, reading, model)
        return gap['selected'](value) if value else None

    def historical(data, p, reading):
        value = direct('历史平台与未试价/共同试价区间.py', 'market_proof')(data, p, reading)
        return value if value and value['grade_historical'] else None

    def rebuild(data, p, reading):
        value = direct('S档分时与重建/开市与重建退离.py', 'observed')(data, p, reading)
        return value if value and any(value['branches'].values()) else None

    def two_retests(data, p, reading):
        value = direct('两轮价带与启动/开发试价归属.py', 'facts')(data, p, reading)
        return value if value and any(value['branches'].values()) else None

    def same_old_edge(data, p, reading):
        value = direct('带内旧位真实穿越/开发对照.py', 'examine')(data, p, reading)
        return value if value and value['full_outer_failed'] else None

    def last_touch(data, p, reading):
        value = direct('末轮实际触及/逐轮证据.py', 'evidence')(data, p, reading)
        return value if value and value['last_is_wholly_inside_earlier'] else None

    def retained_same_price(data, p, reading):
        rule = source('实证价带分档消融/同价跨窗实际门禁.py')
        offer = rule['model']['nominate'](data, p, reading, model)
        return offer if offer and rule['witness'](data, p, offer) else None

    def short_window(data, p, reading):
        rule = source('短窗同段共价/市场同价补窗.py')
        tested = rule['observed'](data, p, reading, model)
        if tested:
            offer = tested['offer']
            left, right = offer['span']
            rows = rule['phase']['normalize'](data['bars'][left:right + 1], p['direction'])
            unit = median(q['High'] - q['Low'] for q in rows[-64:])
            if unit <= 0:
                return None
            offer['weakest_retreat'] = min((rows[e['peak']]['High'] - rows[e['away']]['Close']) / unit
                                          for e in offer['events'])
            return tested

    repair = source('实体穿回再验/实际门禁.py')
    return [
        Rule('outer_without_confirmation', 'AB', 'C', old_rt),
        window('earlier_handoff', 'B'),
        Rule('earlier_cross_without_recovery', 'A', 'B', helper['failed_recovery']),
        window('add_inward_touch', 'AB'),
        window('reaction_centers', 'AB'),
        window('reaction_trade_range', 'AB'),
        window('earlier_trials', 'B'),
        window('crossed_quote', 'B'),
        Rule('body_returns_through_three_tests', 'A', 'B',
             lambda m,p,r: (f if (f := repair['check']['evidence'](m,p,r)) and repair['propose'](f) else None)),
        Rule('third_touch_fails_to_reclaim_gap', 'A', 'B', direct('第三轮越价再退/收线未回缺口.py', 'gate')),
        Rule('last_test_misses_actual_shared_range', 'A', 'B', last_touch),
        Rule('failed_old_level_inside_band', 'A', 'B', same_old_edge),
        Rule('starts_beyond_old_level', 'AB', 'C',
             lambda m,p,r: direct('C档启动从旧位外侧/开发检验.py', 'facts')(m,p,r)[0]),
        Rule('new_level_crossed_on_final_bar', 'AB', 'C',
             lambda m,p,r: direct('C档末根新外沿/三轮检验.py', 'evidence')(m,p,r)[0]),
        Rule('unconfirmed_third_episode', 'AB', 'C', pending),
        Rule('two_confirmed_at_new_outer', 'AB', 'C', nested_c, False),
        Rule('three_same_quote_deep_retreats', 'A', 'S', exact_s),
        window('smaller_inner_touch', 'B'),
        window('earlier_cross', 'B'),
        window('retain_original_range', 'B'),
        Rule('retained_same_quote_across_window', 'B', helper['retained_same_quote_across_window'], retained_same_price),
        Rule('launch_stops_before_true_levels','A','B',launch_failure, False),
        Rule('weaker_of_three_levels_cleared_earlier','A','B',
             direct('三轮共价与实体/较弱试价实体复核.py','market_evidence')),
        Rule('two_confirmed_prices_at_launch','A','B',two_retests),
        Rule('outer_wick_did_not_form_three','A','B',
             direct('两轮价带与启动/外沿重复内侧往返.py','get')),
        Rule('open_retests_or_rebuilt_level','A','S',rebuild),
        Rule('historical_anchor_still_waiting','B','A',historical),
        Rule('short_window_membership','B',helper['short_window_membership'],short_window),
        Rule('untraded_outer_gap_only_two','AB','C',final_gap),
        Rule('outside_peaks_not_settled','A','B',direct('外沿收线确认/高位未收实际整链.py','evidence')),
        Rule('inner_level_three_deep_retests','A','S',
             direct('较近平台三轮退离/内部重选实际门禁.py','evidence')),
    ]


def point(prediction):
    return tuple(prediction[k] for k in ('bar','direction','entry_sha'))


class Worker:
    def __init__(self):
        core = runpy.run_path(str(BASE_WORKER))
        self.deps = core['load']('sealed_pt_release', core['HIST'] / '正式入口无改动核验.py')
        manifest = self.deps.WORKER / '发布封存.json'
        release = read_nested_release(manifest)
        paths = release['files']
        self.allowed = frozenset((*paths, RANGE_MODEL.resolve()))
        sys.addaudithook(self.check_resource)
        model = json.loads(RANGE_MODEL.read_bytes())['full']
        with patch.object(runpy, 'run_path', cached_path):
            self.rules = rules(model)
            self.extract = runpy.run_path(str(EXTRACTOR))['extract']
            self.gate = source('真实门禁上限/运行.py')['intervention']
        self.release = self.deps.MarketRuntime(release['banks'])
        self.bank = self.release.engine

    def check_resource(self, event, args):
        if event in ('socket.connect','subprocess.Popen','os.system','sqlite3.connect'):
            raise PermissionError('Isolated rating accepts market data from stdin only')
        if event == 'open' and isinstance(args[0], (str,bytes,os.PathLike)):
            path = Path(os.fsdecode(args[0]))
            if path.suffix in {'.json','.jsonl','.csv','.tsv','.db','.sqlite','.sqlite3','.joblib','.pkl','.npy','.npz','.parquet'}:
                if path.resolve() not in self.allowed:
                    raise PermissionError('Undeclared PT release resource: ' + path.name)

    def rate(self, data, baseline=None):
        if baseline is None:
            baseline, ballots = self.release.rate(data)
        else:
            ballots = None
        at, side, digest = point(baseline)
        assert self.deps.digest(self.deps.Context.freeze(data, at, side).dataset) == digest
        native = self.extract(dict(market=data,baseline=baseline),self.deps,self.bank)
        p, reading = (native[k] for k in ('prediction','reading'))
        route = 'published' if p == baseline else 'native_representative_or_short'
        failed = []
        if p['grades']['dl'] == 'S':
            for rule in self.rules:
                if p['grades']['pt'] not in rule.from_grades or rule.requires_reading and reading is None:
                    continue
                with patch.object(runpy, 'run_path', cached_path):
                    proof = rule.check(data,p,reading)
                if not proof:
                    continue
                if callable(rule.to_grade):
                    with patch.object(runpy, 'run_path', cached_path):
                        q = rule.to_grade(data,baseline,p,reading,proof,self.deps,self.bank)
                    verified = True
                else:
                    result = self.gate(dict(market=data,baseline=dict(previous=p,grade=rule.to_grade)),self.deps,self.bank)
                    verified = all(result['checks'].values())
                    q = result['prediction']
                if not verified:
                    failed.append(rule.name)
                if verified and q != p:
                    p, route, reading = q, rule.name, None
                    break
        assert point(baseline) == point(p)
        assert all(baseline['grades'][d] == p['grades'][d] for d in ('dl','lk'))
        return dict(input_sha=self.deps.digest(data),base_release=RELEASE_173_SHA,
                    prediction=p,ballots=ballots,rule=route,unaccepted=failed)


def main():
    shadow = sys.argv[1:] == ['--fixed-baseline-for-benchmark']
    assert shadow or not sys.argv[1:]
    worker = Worker()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            value = json.loads(line)
            if shadow:
                assert set(value) == {'market','baseline'}
                result = worker.rate(value['market'],value['baseline'])
            else:
                assert value['period']=='1h' and len(value['bars'])>=97
                result = worker.rate(value)
            print(json.dumps(result,ensure_ascii=False,allow_nan=False),flush=True)


if __name__ == '__main__':
    main()

