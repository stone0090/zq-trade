"""Read-only presentation of an accepted rating and its bound market input."""
import hashlib
import json
from math import isfinite

from web.services.gt_rule_versions import DIMS

PASSING = {'B', 'A', 'S'}
NAMES = {'dl': '整理独立性', 'pt': '平台测试', 'lk': '轮廓', 'sf': '释放阶段',
         'ty': '调整尾部', 'dn': '动能'}


def market_digest(dataset):
    encoded = json.dumps(dataset, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def entry(ds, pred):
    at = pred['bar']
    bars = ds['bars']
    if type(at) is not int or not 0 <= at < len(bars) or pred['direction'] not in ('long', 'short'):
        raise ValueError('系统评级入口与冻结行情不一致')
    bar = bars[at]
    prefix = {**ds, 'bars': bars[:at+1], 'cutoff': bar['time']}
    if market_digest(prefix) != pred['entry_sha']:
        raise ValueError('系统评级前缀与冻结行情不一致')
    return bar


def entry_context(snapshot, prediction):
    bar = entry(snapshot['dataset'], prediction)
    return {
        'input_sha': snapshot['sha256'],
        'entry_sha': prediction['entry_sha'],
        'bar_number': prediction['bar'] + 1,
        'time': bar['time'],
        'direction': prediction['direction'],
    }


def approved_dl_basis(snapshot, prediction, adjudication):
    entry(snapshot['dataset'], prediction)
    start, end = adjudication['span']
    if (adjudication['input_sha'] != snapshot['sha256'] or
            adjudication['entry_sha'] != prediction['entry_sha'] or
            type(start) is not int or type(end) is not int or
            not 0 <= start <= end < prediction['bar'] or end - start + 1 >= 90 or
            prediction['grades']['dl'] != 'C' or not adjudication.get('source')):
        raise ValueError('已复核整理段与本次冻结评级不一致')
    line = f'已核整理段 K{start+1}–K{end+1}，共 {end-start+1} 根。{adjudication["reason"]}'
    return {'lines': {'dl': line}, 'marks': {'dl_review': [start, end]}}


def dl_release_basis(dataset, prediction, proof):
    """Validate and show the current DL bound after an adverse release."""
    from web.services.dl_failed_departure import release_without_rebuilt_balance

    entry(dataset, prediction)
    grades = prediction['grades']
    at = prediction['bar']
    direction = prediction['direction']
    if (grades['dl'] != 'C' or any(grades[key] != '不适用' for key in DIMS if key != 'dl')
            or release_without_rebuilt_balance(dataset['bars'], at, direction) != proof):
        raise ValueError('DL 反向释放复核与原收线不一致')
    start, end = proof['start'], proof['end']
    left, right = proof['previous_balance']
    peak, confirmed = proof['departure_peak'], proof['confirmed_at']
    count = len(proof['outside_closes'])
    outer = '上沿' if direction == 'short' else '下沿'
    line = (f'此前整理 K{left+1}–K{right+1}，随后有 {count} 根收在该段{outer}之外，'
            f'K{peak+1} 拐点在 K{confirmed+1} 确认。当前复核段 K{start+1}–K{end+1} '
            f'最多 {end-start+1} 根，尚未形成足长的独立整理。')
    return {'marks': {'dl_review': [start, end]}, 'lines': {'dl': line}}


def joint_platform_basis(dataset, prediction, proof):
    """Project a verified common consolidation and its completed PT rounds."""
    entry(dataset, prediction)
    grades = prediction['grades']
    start, end = proof['span']
    low, high = proof['band']
    alt_low, alt_high = proof['comparison_band']
    rounds = proof['rounds']
    if (grades['dl'] != 'S' or grades['pt'] != 'C' or type(start) is not int
            or type(end) is not int or not 0 <= start <= end < prediction['bar']
            or end-start+1 < 90 or not all(isfinite(x) for x in (low, high, alt_low, alt_high))
            or not (0 < low <= high and 0 < alt_low <= alt_high)
            or max(low, alt_low) > min(high, alt_high) or len(rounds) != 2):
        raise ValueError('共同整理段与平台试价证据不一致')

    candle = dataset['bars']
    earlier = start - 1
    details = []
    for first, last, retreat in rounds:
        if (any(type(x) is not int for x in (first, last, retreat))
                or not earlier < first <= last < retreat <= end
                or not all(candle[i]['Low'] <= edge_hi and candle[i]['High'] >= edge_lo
                           for i in (first, last) for edge_lo, edge_hi in ((low, high), (alt_low, alt_high)))):
            raise ValueError('平台试价坐标与冻结行情不一致')
        away = candle[retreat]
        moved_away = (away['High'] < min(low, alt_low) if prediction['direction'] == 'long'
                      else away['Low'] > max(high, alt_high))
        if not moved_away:
            raise ValueError('平台试价尚未从两个候选价带退离')
        touched = f'K{first+1}' if first == last else f'K{first+1}–K{last+1}'
        details.append(f'{touched} 触价，K{retreat+1} 退离。')
        earlier = retreat
    span = f'K{start+1}–K{end+1}'
    return {
        'marks': {'dl': [start, end], 'pt': [start, end, low, high], 'lk': [start, end]},
        'lines': {'dl': f'DL、PT 和 LK 在同一整理段 {span} 复核，共 {end-start+1} 根。',
                  'pt': f'原价带 {low:.6g}–{high:.6g} 与比较价带 {alt_low:.6g}–{alt_high:.6g} '
                        '均只完成两轮独立试价。' + ''.join(details),
                  'lk': f'按同段 {span} 复算轮廓，LK 为 {grades["lk"]}。'},
    }


def reentered_parent_basis(dataset, prediction, proof):
    from web.services.gt_rating_qualification import PASSING, balance_after_deep_return

    entry(dataset, prediction)
    at = prediction['bar']
    original = proof['original']
    start, end = proof['proposed']
    low, high = proof['price_band']
    grades = prediction['grades']
    if (not 0 <= original[0] < start < end == original[1] < at
            or grades['dl'] != 'S' or grades['pt'] not in PASSING
            or balance_after_deep_return(dataset['bars'], original, (low, high), prediction['direction']) != proof):
        raise ValueError('同价带再整理的复核段与真实行情不一致')
    span = f'K{start+1}–K{end+1}'
    rounds = '、'.join(f'K{group[0][0]+1}' for group in proof['newer_rounds'])
    return {'marks': {'dl': [start, end], 'pt': [start, end, low, high]},
            'lines': {'dl': f'旧区间破位后，DL、PT 与 LK 在 {span} 共 {end-start+1} 根上复核。',
                      'pt': f'在原价带 {low:.6g}–{high:.6g} 的本段内，独立试价分别自 {rounds} 开始。',
                      'lk': f'在同一整理段 {span} 复核轮廓，LK 为 {grades["lk"]}。'}}


def reselected_platform_basis(dataset, prediction, proof):
    from core.gt_platform_evidence import waiting_platform_replacement

    entry(dataset, prediction)
    start, end = proof['span']
    low, high = proof['band']
    grades = prediction['grades']
    recomputed = waiting_platform_replacement(dataset['bars'], prediction['bar'], prediction['direction'],
                                              dataset['market'], [start, end, *proof['original_band']])
    if (grades['dl'] != 'S' or grades['pt'] != 'B' or grades['lk'] not in PASSING
            or grades['ty'] in PASSING or grades['dn'] != '不适用'
            or json.loads(json.dumps(recomputed, allow_nan=False)) != proof):
        raise ValueError('重选价带的独立试价与冻结评级不一致')
    rounds = '、'.join(f'K{group[0][0]+1}' for group in proof['rounds'])
    span = f'K{start+1}–K{end+1}'
    line = f'同一整理段的价带 {low:.6g}–{high:.6g} 在 {rounds} 开始三轮独立试价。'
    for separator in proof['separators']:
        if opening := separator.get('opening_evidence'):
            clock = max(separator['confirmed_by_scale'].values())
            line += f'K{clock+1} 开盘 {opening["opening"]:.6g} 已确认此前退离，随后才触价。'
    return {'marks': {'dl': [start, end], 'pt': [start, end, low, high], 'lk': [start, end]},
            'lines': {'dl': f'整理段 {span} 共 {end-start+1} 根。', 'pt': line,
                      'lk': f'使用 {span} 和同一价带复核轮廓，LK 为 {grades["lk"]}。'}}


def platform_recovery_basis(dataset, prediction, proof):
    """Bind the recovered PT contacts to the same frozen price bands and cutoff."""
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_platform import group_retests
    from core.teacher_v3_release import confirmation_clock
    from web.services.gt_rating_qualification import contacts_start_in_adjustment, settled_platform_traversal

    entry(dataset, prediction)
    bars = dataset['bars']
    side, at = prediction['direction'], prediction['bar']
    start, end = proof['span']
    original, comparison = proof['evaluated'], proof['comparison']
    if (any(type(x) is not int for x in (start, end)) or not 0 <= start <= end < at
            or end-start+1 < 90 or prediction['grades']['dl'] != 'S'
            or prediction['grades']['pt'] != 'C'):
        raise ValueError('平台恢复区间与当前评级不一致')

    for fact in (original, comparison):
        band = fact['band']
        if confirmation_clock(bars, band, [end + 1, at], side)['bars'][-1]['phase'] != 'first_outside_close':
            raise ValueError('平台恢复证据的收线与本次启动不一致')
        reset, visits = active_phase(contact_roles(bars, band, start, end, side))
        contacts = [visit['span'] for visit in visits]
        if (not settled_platform_traversal(reset) or reset['span'] != fact['reset']
                or contacts != fact['contacts']):
            raise ValueError('实体穿越或后续触价与冻结行情不符')
        groups, _ = group_retests(bars, contacts, end, side) if contacts else ([], [])
        if groups is None or len(groups) >= 2:
            raise ValueError('平台恢复轮次与评级不一致')
        retreats = {visit['span'][0]: visit['next_bar'] for visit in visits}
        rounds = [[group[0][0], group[-1][1], retreats[group[-1][0]]] for group in groups]
        if rounds != fact['rounds']:
            raise ValueError('平台恢复轮次的坐标与冻结行情不符')

    low, high = original['band']
    alt_low, alt_high = comparison['band']
    a, b = original['reset']
    c, d = comparison['reset']
    if max(low, alt_low) > min(high, alt_high) or max(a, c) > min(b, d):
        raise ValueError('两条价带未见同一次实体穿越')

    adjustment = proof.get('adjustment')
    if adjustment is not None:
        first, last = adjustment
        launch = proof.get('launch')
        if (any(type(x) is not int for x in (first, last, launch)) or first != end + 1
                or not first + 3 <= last < launch <= at
                or not contacts_start_in_adjustment(bars, (low, high), start, first, launch, side)):
            raise ValueError('平台试价截止与同一次启动前的调整区间不一致')

    contacts = '、'.join(f'K{first+1}' if first == last else f'K{first+1}–K{last+1}'
                        for first, last in original['contacts'])
    line = (f'原价带 {low:.6g}–{high:.6g} 在 K{a+1}–K{b+1} 实体穿越。'
            f'其后完成 {len(original["rounds"])} 轮独立回试。')
    if contacts:
        line += f'回试触价在 {contacts}。'
    line += f'比较价带 {alt_low:.6g}–{alt_high:.6g} 同样未达到两轮恢复要求。'
    if adjustment is not None:
        line += f'K{first+1}–K{last+1} 属本次启动前的调整，期间触价未计作独立试价。'
    return {'marks': {'pt': [start, end, low, high]}, 'lines': {'pt': line}}


def platform_prelaunch_basis(dataset, prediction, proof):
    """Reproduce independent trials on the frozen prefix before the launch."""
    from core.gt_platform_evidence import group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_release import confirmation_clock
    from core.types import AnalyzerConfig
    from web.services.gt_rating_qualification import settled_platform_traversal

    entry(dataset, prediction)
    at = prediction['bar']
    start, end = proof['span']
    launch = proof['launch']
    controls = proof['controls']
    alternatives = proof['alternatives']
    grades = prediction['grades']
    if (any(type(v) is not int for v in (start, end, launch)) or not 0 <= start < end < launch < at
            or end + 1 != launch or end - start < AnalyzerConfig().dl_min_klines
            or grades['dl'] != 'S' or grades['pt'] != 'C'
            or any(grades[key] != '不适用' for key in ('sf', 'ty', 'dn'))
            or len(controls) != 2 or controls[0]['groups'] != controls[1]['groups'] or not alternatives):
        raise ValueError('启动前平台复核区间与冻结评级不符')

    bars, side = dataset['bars'], prediction['direction']
    for left, fact in [(start, controls[0]), (start + 1, controls[1]),
                       *((start, fact) for fact in alternatives)]:
        band = fact['band']
        if len(band) != 2 or not all(isfinite(price) for price in band) or not 0 < band[0] <= band[1]:
            raise ValueError('启动前复核价带有误')
        clock = confirmation_clock(bars, band, [launch, at], side)['bars']
        departure = next((row['id'] for row in clock if row['phase'] == 'first_outside_close'), None)
        reset, visits = active_phase(contact_roles(bars, band, left, end, side))
        required = 2 if reset else 3
        groups, _ = group_retests(bars, [visit['span'] for visit in visits], end, side, band=band)
        if (departure is None or departure != clock[-1]['known_departure_bar']
                or reset and not settled_platform_traversal(reset)
                or groups != fact['groups'] or groups is None or len(groups) >= required
                or required != fact['required']):
            raise ValueError('启动前独立试价与冻结行情不符')
    if any(fact['required'] != 3 or len(fact['groups']) != 2 for fact in controls):
        raise ValueError('两个整理起点的试价回执不符')

    low, high = controls[0]['band']
    ranges = ['、'.join(f'K{a+1}' if a == b else f'K{a+1}–K{b+1}' for a, b in group)
              for group in controls[0]['groups']]
    line = (f'在 K{start+1}–K{end+1} 复核共同整理段，{low:.6g}–{high:.6g} 的价带有两轮试价，'
            f'触价分别为 {ranges[0]} 和 {ranges[1]}。K{launch+1} 起的连续推进不补第三轮。')
    return {'marks': {'pt': [start, end, low, high]}, 'lines': {'pt': line}}


def platform_short_window_basis(dataset, prediction, proof):
    entry(dataset, prediction)
    grades = prediction['grades']
    start, end, low, high = proof['mark']
    launch = proof['launch']
    if (grades['dl'] != 'S' or grades['pt'] != 'C'
            or any(grades[dim] != '不适用' for dim in ('sf', 'ty', 'dn'))
            or not 0 <= start <= end <= prediction['bar']
            or not start < launch <= prediction['bar']
            or not all(isfinite(value) for value in (low, high)) or not 0 < low <= high):
        raise ValueError('短平台复核与评估收线不一致')

    stop = min(end, launch - 1)
    parents = proof['parents']
    evaluations = []
    for parent in parents:
        left, right = parent['span']
        if not 0 <= left < start <= right == stop or right - left + 1 < 90 or not parent['comparisons']:
            raise ValueError('短平台缺少同段比较范围')
        original = parent['original']
        if original['band'] != [low, high]:
            raise ValueError('短平台复核价带与原获档价带不一致')
        for item in (original, *parent['comparisons']):
            lower, upper = item['band']
            count, required = item['upper_rounds'], item['required']
            reset = item['reset']
            spans = [*item['touches'], *([reset] if reset else [])]
            if (not all(isfinite(value) for value in (lower, upper)) or not 0 < lower <= upper
                    or max(lower, low) > min(upper, high)
                    or type(count) is not int or not 0 <= count < required
                    or required != (2 if reset else 3)
                    or any(not left <= first <= last <= right for first, last in spans)):
                raise ValueError('短平台试价复核证据不一致')
        count = original['upper_rounds']
        required = original['required']
        reset = original['reset']
        reset_text = ''
        if reset:
            first, last = (index + 1 for index in reset)
            candle = f'K{first}' if first == last else f'K{first}–K{last}'
            reset_text = f'在 {candle} 实体穿越后，'
        evaluations.append(f'K{left+1}–K{right+1} {reset_text}最多核到 {count} 轮，需 {required} 轮')
    if not evaluations:
        raise ValueError('短平台复核没有可用的整理范围')
    line = (f'原价带 {low:.6g}–{high:.6g}，获档窗口 K{start+1}–K{end+1}。'
            + '。'.join(evaluations) + '。同段重叠备选价带均未满足各自需要的试价轮数。')
    return {'marks': {'pt': [start, end, low, high]}, 'lines': {'pt': line}}


def sf_prelaunch_rebounds_basis(dataset, prediction, observation, proof):
    entry(dataset, prediction)
    left, right, low, high = proof['platform']
    launch = proof['launch']
    runs = proof['prelaunch_range_rebounds']
    if (prediction['grades']['sf'] != '1st' or prediction['grades']['dn'] != 'C'
            or any(observation[key] != prediction[key] for key in ('bar', 'direction', 'entry_sha'))
            or observation['sf'] != '1st' or not observation.get('reason')
            or not 0 <= left < right < launch <= prediction['bar']
            or not all(isfinite(value) for value in (low, high)) or not 0 < low <= high
            or not runs or any(not left < start <= end < launch for start, end in runs)):
        raise ValueError('在先回升的复核证据与评估收线不一致')
    return {'marks': {}, 'lines': {'sf': observation['reason']}}


def ty_tail(ds, observed):
    bar = entry(ds, observed)
    if observed['ty'] not in ('A', 'B', 'C', 'S', '未形成', '待定', '不适用'):
        raise ValueError('TY 独立档位无效')
    span = observed['span']
    launch = observed['launch']
    if launch is None:
        if span is not None:
            raise ValueError('TY 区间缺少对应启动')
    elif (type(launch) is not int or not 0 <= launch <= observed['bar']
          or span is None or len(span) != 2 or any(type(i) is not int for i in span)
          or not 0 <= span[0] <= span[1] < launch):
        raise ValueError('TY 区间与冻结观察收线不一致')
    return bar


def ty_span_line(observed):
    start, end = observed['span']
    launch = observed['launch'] + 1
    if observed.get('launch_confirmed') is False:
        return f"尾部候选 K{start+1}–K{end+1}，K{launch} 为拟启动点，评估收线尚未确认穿越平台。"
    return f"尾部 K{start+1}–K{end+1}，启动 K{launch}。"


DN_REASONS = {
    'weak_beyond_three': '前三根推进不足，该次启动到评估收线已超过三根。',
    'third_close_in_band': '启动至第三根收线仍未站出 PT 价带。',
    'gap_and_giveback': '顺向跳空大于实际实体，且收线回吐了至少半个实体。',
    'soft_two_bar_clearance': '两根实体偏弱，收盘留在 PT 价带外的距离小于回吐。',
    'ordinary_single_body': '单根顺向实体未达到近期常见 K 线波幅中位数的三倍。',
    'strong_completed_pair': '两根顺向实体持续推进，收盘在 PT 价带外保留的距离大于回吐。',
}


def dn_evidence(pred, ty, reason):
    if (reason not in DN_REASONS or pred['grades']['dn'] not in ('S','A','B','C')
            or ty is None or ty.get('launch') is None
            or any(pred[k] != ty[k] for k in ('bar','direction','entry_sha'))):
        raise ValueError('DN 依据与冻结观察收线不一致')
    first, last = ty['launch'], pred['bar']
    line = f"启动 K{first+1}，评估 K{last+1}。{DN_REASONS[reason]}"
    return [first, last], line


def describe(ds, pred, sf_observation=None, ty_observation=None, ty_reason=None, dn_reason=None):
    bar = entry(ds, pred)
    at, grades = pred['bar'], pred['grades']
    side = '做多' if pred['direction'] == 'long' else '做空'
    result = {}
    for dim in DIMS:
        grade = grades[dim]
        if dim == 'dl':
            direction = 1 if pred['direction'] == 'long' else -1
            result[dim] = [
                f"系统评估收线为 K{at+1}（{bar['time']}，{side}）。"
                f"开 {bar['Open']:g}，高 {bar['High']:g}，低 {bar['Low']:g}，收 {bar['Close']:g}。",
                f"评估根实体按所选方向变动 {direction*(bar['Close']-bar['Open']):+.6g}。"
                + ('DL 达到 S，平台和轮廓进入评级。' if grade == 'S' else 'DL 未达 S，后续五项止步。'),
            ]
        elif grade == '不适用':
            if grades['dl'] != 'S':
                reason = f"DL 为 {grades['dl']}，未达 S。"
            elif dim in ('sf', 'ty', 'dn') and any(grades[k] not in PASSING for k in ('pt', 'lk')):
                reason = f"PT 为 {grades['pt']}，LK 为 {grades['lk']}。释放评级要求两项均达 B。"
            elif dim in ('ty', 'dn') and grades['sf'] not in ('1st', '2nd'):
                reason = f"SF 为 {grades['sf']}，未进入 1st 或 2nd 释放阶段。"
            elif dim == 'dn' and grades['ty'] not in PASSING:
                reason = f"TY 为 {grades['ty']}，未达 B。"
            else:
                reason = '本次资格核验在此处止步。'
            result[dim] = [reason]
        elif dim in ('pt', 'lk'):
            result[dim] = [f"{NAMES[dim]}判为 {grade}，"
                           + ('达到 B 门槛。' if grade in PASSING else '未达到 B 门槛。')]
        elif dim == 'sf':
            result[dim] = [f"释放阶段判为 {grade}，"
                           + ('可继续评价 TY。' if grade in ('1st', '2nd') else 'TY 和 DN 在此止步。')]
        elif dim == 'ty':
            result[dim] = [f"调整尾部判为 {grade}，"
                           + ('达到 DN 的 B 门槛。' if grade in PASSING else 'DN 在此止步。')]
        else:
            result[dim] = [f"所选冻结收线的动能判为 {grade}。"]
    if sf_observation and (sf_observation.get('reason') or sf_observation['bar'] != at
                           or sf_observation['sf'] != grades['sf']):
        sf_bar = entry(ds, sf_observation)
        sf_at = sf_observation['bar'] + 1
        stage = sf_observation['sf']
        result['sf'] = [f"SF 独立观察 K{sf_at}（{sf_bar['time']}），释放阶段 {stage}。"]
        if sf_observation.get('reason'):
            result['sf'].append(sf_observation['reason'])
        result['sf'].append(f"TY 和 DN 采用主入口 K{at+1} 的释放判定。")
    if ty_observation:
        ty_at = ty_tail(ds, ty_observation)
        stage = ty_observation['ty']
        span = ty_observation['span']
        differs = (ty_observation['bar'] != at or stage != grades['ty'])
        if span is not None or ty_reason or differs:
            if not differs:
                result['ty'].clear()
            result['ty'].append(f"TY 独立观察 K{ty_observation['bar']+1}（{ty_at['time']}），判为 {stage}。")
            if span is not None:
                result['ty'].append(ty_span_line(ty_observation))
            if ty_reason:
                result['ty'].append(ty_reason)
            if differs:
                result['ty'].append(f"DN 采用主入口 K{at+1} 的尾部判定。")
    if dn_reason:
        _, line = dn_evidence(pred, ty_observation, dn_reason)
        result['dn'].append(line)
    return result
