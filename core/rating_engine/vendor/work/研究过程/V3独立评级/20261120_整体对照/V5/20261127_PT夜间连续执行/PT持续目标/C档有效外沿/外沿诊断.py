"""Assess missing PT reactions near the outer price encountered by the real launch."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE = Path(__file__).resolve().parent
NIGHT = HERE.parents[1]
ORACLE = runpy.run_path(str(NIGHT/'120_独立反应全部可用价区的严格上限.py'))
RESEARCH = runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
SCOPE = RESEARCH['scope']
BASE = NIGHT/'PT整库验收/合并候选/development'
READINGS = NIGHT/'PT分档230/行情事实/development'


def quote_proof(bars, at, side, reading):
    start, end = reading['prelaunch']
    if not start <= end < at:
        raise ValueError('Expected PT observation ending before the fixed evaluation bar')
    observations = ORACLE['normalize'](bars[start:end+1], side)
    evaluation = ORACLE['normalize'](bars[end+1:at+1], side)
    unit = median(b['High']-b['Low'] for b in observations[-64:])
    if unit <= 0:
        return None
    cap = max(b['High'] for b in observations)
    floor = cap - .5*unit
    # A boundary outside the area the current launch actually reaches can
    # belong to a different key level. Insufficient evidence means abstain.
    engaged = max(b['High'] for b in evaluation) >= floor
    if not engaged or evaluation[0]['Open'] > cap+.5*unit:
        return dict(engaged=False)
    critical, eps = ORACLE['critical_prices'](observations, unit)
    levels = sorted({*critical, floor, cap})
    probes = sorted(set(levels)|{a+(b-a)/2 for a,b in zip(levels,levels[1:])}, reverse=True)
    highest_supported = None
    for center in probes:
        if ORACLE['certificate'](observations, center, unit, eps):
            highest_supported = center
            break
    sign = 1 if side=='long' else -1
    return dict(engaged=True, outer_quote=cap*sign, inner_limit=floor*sign,
                highest_supported=highest_supported*sign if highest_supported is not None else None,
                no_supported_outer=highest_supported is None or highest_supported<floor,
                no_supported_band=highest_supported is None,
                selected_count=len(reading['counted_peaks']), observation=[start,end], unit=unit)


def run():
    counts = Counter()
    results = []
    for row in SCOPE.load_split('development'):
        ident = row['id']
        market = row['dataset']
        old = SCOPE.read(BASE/(ident+'.json'))['prediction']
        if old['grades']['dl']!='S' or old['grades']['pt'] not in ('A','B'):
            continue
        source = SCOPE.read(READINGS/(ident+'.json'))
        assert source['prediction']==old and source['input_sha']==SCOPE.scope.digest(market)
        expected = next((c for c in row['reference']['cells'] if c['dim']=='pt'),None)
        grade = (expected['reference'] if expected and
                 (expected['at'],expected['side'],expected['input_sha'])==RESEARCH['point'](old) and
                 RESEARCH['record'](row['reference'],old)['prefix']['dl'] else None)
        facts = quote_proof(market['bars'][:old['bar']+1],old['bar'],old['direction'],source['reading']) if source['reading'] else None
        counts[f'grade/{grade}'] += 1
        if not facts or not facts['engaged']:
            counts[f'unknown/{grade}'] += 1
        change = {}
        if facts and facts['engaged']:
            change = dict(
                no_band=facts['no_supported_band'],
                no_outer=facts['no_supported_outer'],
                both_weak=facts['no_supported_outer'] and facts['selected_count']<3,
            )
            for proposal, triggered in change.items():
                if triggered:
                    counts[f'{proposal}/{grade}'] += 1
        results.append(dict(ident=ident, target=grade, expected=old['grades']['pt'],
                            evidence=facts, proposal=change))
    print(dict(sorted(counts.items())), flush=True)
    # A result is not eligible for downstream replay if it downgrades any
    # currently correct and independently scored A/B.
    accepted = []
    for method in ('no_band','no_outer','both_weak'):
        correct_harmed = sum(1 for r in results if r['target']==r['expected'] and r['proposal'].get(method))
        unscored_changed = counts[f'{method}/None']
        print(method,'correct harmed',correct_harmed,'unscored',unscored_changed,flush=True)
        if counts[f'{method}/C'] and not correct_harmed and not unscored_changed:
            accepted.append(method)
    SCOPE.save_once(HERE/'实际开发外沿.json',dict(
        role='development', rule_source=SCOPE.sha(Path(__file__)), oracle_source=SCOPE.sha(
            NIGHT/'120_独立反应全部可用价区的严格上限.py'),
        scope=SCOPE.sha(SCOPE.ACTIVE), counts=dict(counts), rows=results, admitted=accepted))


if __name__=='__main__':
    run()
