"""Before a PT veto, check whether earlier market-only windows supply three reactions."""
from collections import Counter
from pathlib import Path
import sys
from 外沿诊断 import ORACLE, RESEARCH, SCOPE
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'PT技术验证'))
from pt_window_handoff import candidate_windows
from pt_check import Context, digest

HERE = Path(__file__).resolve().parent
INITIAL = HERE/'实际开发外沿.json'


def corroboration(market, prior, fact):
    at, side = prior['bar'], prior['direction']
    context = Context.freeze(market,at,side)
    assert digest(context.dataset)==prior['entry_sha']
    begin, end = fact['observation']
    floor = max(0,end-89)
    proposed = {a for a,_ in candidate_windows(context,[begin,end])}
    if floor<begin:
        proposed.add(floor)
    for a in sorted(proposed,reverse=True):
        events = ORACLE['normalize'](context.dataset['bars'][a:end+1],side)
        critical, eps = ORACLE['critical_prices'](events,fact['unit'])
        for lo, hi in zip(critical, critical[1:]):
            for level in (lo,lo+(hi-lo)/2,hi):
                proof = ORACLE['certificate'](events,level,fact['unit'],eps)
                if proof:
                    return dict(observation=[a,end],
                                price=level*(1 if side=='long' else -1),
                                reaction_indices=[i+a for i,_,_ in proof])
    return None


def run():
    data = {r['id']:r for r in SCOPE.load_split('development')}
    counts = Counter()
    results = []
    stage= SCOPE.read(INITIAL)
    assert stage['scope']==SCOPE.sha(SCOPE.ACTIVE)
    for x in stage['rows']:
        if not x['proposal'].get('no_band'):
            continue
        row = data[x['ident']]
        proof = corroboration(row['dataset'],row['published'],x['evidence'])
        label = x['target']
        counts[f'eligible_prior/{label}'] += 1
        if proof:
            counts[f'earlier_evidence/{label}'] += 1
        else:
            counts[f'negative_persists/{label}'] += 1
            if label==x['expected']:
                counts['intact_AB_would_be_lost'] += 1
        results.append(dict(ident=x['ident'],target=label,prior_grade=x['expected'],
                            original=x['evidence'],earlier_support=proof))
    admitted = bool(counts['negative_persists/C'] and not counts['intact_AB_would_be_lost']
                    and not counts['negative_persists/None'])
    SCOPE.save_once(HERE/'较早候选窗开发实测.json',dict(role='development',code=SCOPE.sha(Path(__file__)),
        prior=SCOPE.sha(INITIAL),scope=SCOPE.sha(SCOPE.ACTIVE),counts=dict(counts),admitted=admitted,
        examples=results))
    print(dict(sorted(counts.items())), 'admitted', admitted, flush=True)


if __name__=='__main__':
    run()
