"""Observe the original per-dimension facts in an isolated replay of the sealed worker."""
import builtins
from contextlib import redirect_stdout
from functools import wraps
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import gt_rating_173, gt_rating_lk, gt_rating_sf, gt_rating_ty, gt_rating_dn
from web.services.gt_rating_display import dn_evidence, ty_span_line


def evidence(raw, prediction, observations):
    marks = {}
    lines = {}
    end = prediction['bar']

    def span(value):
        if not isinstance(value, (tuple, list)) or len(value) != 2:
            return None
        if any(i is None for i in value):
            return None
        a, b = (int(i) for i in value)
        return (a, b) if 0 <= a <= b <= end else None

    bridge = raw.get('DL_band_bridge') or {}
    dl = bridge.get('facts') or {}
    if bridge.get('input_sha') == prediction['entry_sha']:
        window = span((bridge.get('spans') or {}).get('selected_PT_parent'))
        if window:
            marks['dl'] = window
    if dl.get('events'):
        confirmed = [e for e in dl['events'] if e.get('body_qualified')]
        lines['dl'] = f"同价带复核记录了 {len(dl['events'])} 次接触，其中 {len(confirmed)} 次通过实体条件。"

    review = raw.get('pt_review') or {}
    band = (review.get('PT_object_binding') or {}).get('selected_band')
    if band and prediction['grades']['pt'] != '不适用':
        lo, hi = sorted(float(x) for x in band)
        window = span((review['restoration_evidence']['start'], review['restoration_evidence']['end'])) \
            if review.get('restoration_evidence') else None
        lines['pt'] = f"平台复核价带 {lo:.6g}–{hi:.6g}。"
        if not window and review.get('PT_object_binding', {}).get('selected_band') == dl.get('selected_band'):
            window = span((bridge.get('spans') or {}).get('selected_PT_parent'))
        if window:
            a, b = window
            lines['pt'] += f"复核区间 K{a+1}–K{b+1}。"
            marks['pt'] = [a, b, lo, hi]

    lk = raw.get('LK_whole_contour') or {}
    picks = lk.get('picks') or []
    if picks and prediction['grades']['lk'] != '不适用':
        pick = picks[-1]
        lines['lk'] = f"轮廓初判 {pick['raw']}，轮廓合并后 {pick['chosen']}。"
        window = span(observations.get('lk'))
        if window:
            marks['lk'] = window
            lines['lk'] += f"实测区间 K{window[0]+1}–K{window[1]+1}。"

    sf = raw.get('SF_scope_evidence') or {}
    window = span(sf.get('window'))
    if window and prediction['grades']['sf'] != '不适用':
        a, b = window
        lines['sf'] = f"释放核验使用结构 K{a+1}–K{b+1}。"
        move = span(sf.get('move'))
        if move:
            a, b = move
            lines['sf'] += f"窗内最高动作分对应 K{a+1}–K{b+1}。"
            marks['sf'] = move

    ty = span(observations.get('ty'))
    if ty and prediction['grades']['ty'] != '不适用':
        marks['ty'] = ty
        lines['ty'] = f"尾部候选使用 K{ty[0]+1}–K{ty[1]+1} 的行情分级。"

    dn = raw.get('momentum') or {}
    if dn.get('bodies') and prediction['grades']['dn'] != '不适用':
        first = int(dn['start'])
        if 0 <= first <= end:
            bodies = '、'.join(f'{float(x):+.6g}' for x in dn['bodies'])
            lines['dn'] = f"动能测量从 K{first+1} 起算。按所选方向的实体长度为 {bodies}。"
            marks['dn'] = [first, end]
    return lines, marks


def platform_round_line(round_evidence):
    first, last, *retreat = round_evidence
    contact = f'K{first+1}' if first == last else f'K{first+1}–K{last+1}'
    if retreat:
        return f'{contact} 触价，K{retreat[0]+1} 退离'
    return f'{contact} 触价'


def main():
    runtimes = {module.RELEASE_SHA: module for module in (gt_rating_lk, gt_rating_sf, gt_rating_ty, gt_rating_dn)}
    runtime = runtimes[sys.argv.pop()] if len(sys.argv) > 1 else gt_rating_dn
    prior_import = builtins.__import__
    records = []
    observed = {}
    current_facts = None
    market_candidate = getattr(runtime, 'MARKET_CANDIDATE', False)

    def collect(samples):
        # If two matching internal paths disagree on a fact, omit it.
        if not samples:
            return
        for key, i in (('lines', 0), ('marks', 1)):
            observed[key] = {name: value for name, value in samples[0][i].items()
                             if all(sample[i].get(name) == value for sample in samples)}

    def intercept(name, *args, **kwargs):
        module = prior_import(name, *args, **kwargs)
        if name != 'market_runtime':
            return module
        builtins.__import__ = prior_import
        if Path(module.__file__).resolve().parent != gt_rating_173.WORKER.parent:
            raise ValueError('评级运行路径与封存版不一致')
        original_natural, original_rate = module.OldMarket.natural, module.MarketRuntime.rate
        joint = sys.modules['v5_joint_replay']
        contours = sys.modules['原始行情推理'].PriceContours

        @wraps(joint.case_features)
        def features(*args, **kwargs):
            row = features.__wrapped__(*args, **kwargs)
            if current_facts is not None and (row.get('ty') or {}).get('span') is not None:
                current_facts.setdefault(row['sha'], {})['ty'] = row['ty']['span']
            return row

        @wraps(contours.assess)
        def assess(self, ctx, obs):
            vote = assess.__wrapped__(self, ctx, obs)
            if current_facts is not None and obs and obs.get('span') is not None:
                from scripts.v3_benchmark.modular_v5.contracts import digest
                current_facts.setdefault(digest(ctx.dataset), {})['lk'] = obs['span']
            return vote

        joint.case_features, contours.assess = features, assess

        @wraps(original_natural)
        def natural(self, *args, **kwargs):
            nonlocal current_facts
            previous = current_facts
            current_facts = {}
            try:
                result = original_natural(self, *args, **kwargs)
                records.append((self, result, current_facts.get(result['entry_sha'], {})))
                return result
            finally:
                current_facts = previous

        @wraps(original_rate)
        def rate(self, ds):
            pred, ballots = original_rate(self, ds)
            collect([evidence(raw, pred, facts) for owner, raw, facts in records
                     if owner is self.engine.engine
                     and raw['entry_sha'] == pred['entry_sha'] and raw['grades'] == pred['grades']])
            return pred, ballots

        module.OldMarket.natural = natural
        # The market candidate reuses the actual release method's scoring
        # context. Wrapping that method would hide its native globals.
        if not market_candidate:
            module.MarketRuntime.rate = rate
        return module

    builtins.__import__ = intercept
    stream = io.StringIO()
    try:
        with redirect_stdout(stream):
            runtime.main()
    finally:
        builtins.__import__ = prior_import
    receipt = json.loads(stream.getvalue())
    pred = receipt['prediction']
    if market_candidate:
        collect([evidence(raw, pred, facts) for _, raw, facts in records
                 if raw['entry_sha'] == pred['entry_sha'] and raw['grades'] == pred['grades']])
    basis = receipt.get('basis', {})
    for dimension in basis.get('changed_dimensions', ()):
        observed.get('lines', {}).pop(dimension, None)
        observed.get('marks', {}).pop(dimension, None)
    consolidation = receipt.get('reoccupied_consolidation')
    if consolidation and pred['grades']['dl'] == 'S':
        start, end = consolidation['parent']
        if 0 <= start <= end < pred['bar'] and end-start+1 >= 90:
            observed.setdefault('marks', {})['dl'] = [start, end]
    if basis.get('dl_line'):
        observed.setdefault('lines', {})['dl'] = basis['dl_line']
    if basis.get('pt_mark'):
        mark = basis['pt_mark']
        line = basis['pt_line']
        if receipt.get('pt_window') and not basis.get('pt_prelaunch'):
            start, end = receipt['pt_window']
            mark = [start, end, *mark[2:]]
            rounds = '。'.join(platform_round_line(group) for group in receipt['pt_rounds'])
            if rounds:
                line += f'{rounds}。'
        observed.setdefault('marks', {})['pt'] = mark
        observed.setdefault('lines', {})['pt'] = line
    if basis.get('lk_line'):
        observed.setdefault('lines', {})['lk'] = basis['lk_line']
    observation = receipt.get('sf_observation') or {}
    sf_reason = basis.get('sf_line') or observation.get('reason')
    if sf_reason:
        observed.setdefault('lines', {})['sf'] = sf_reason
    observed.get('marks', {}).pop('sf', None)
    if receipt['prediction']['grades']['dn'] == '不适用':
        observed.get('marks', {}).pop('dn', None)
        observed.get('lines', {}).pop('dn', None)
    ty = receipt.get('ty_observation')
    if ty is not None:
        observed.get('marks', {}).pop('ty', None)
        observed.get('lines', {}).pop('ty', None)
        if ty['span'] is not None:
            observed.setdefault('marks', {})['ty'] = ty['span']
            observed.setdefault('lines', {})['ty'] = ty_span_line(ty)
        if receipt.get('ty_reason'):
            lines = observed.setdefault('lines', {})
            lines['ty'] = lines.get('ty', '') + receipt['ty_reason']
    if receipt.get('dn_reason'):
        mark, line = dn_evidence(receipt['prediction'], ty, receipt['dn_reason'])
        observed.setdefault('marks', {})['dn'] = mark
        observed.setdefault('lines', {})['dn'] = line
    print(json.dumps({'receipt': receipt, **observed}, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
