"""Read a frozen DL context and emit PT line and independent reaction evidence."""
import argparse
import json
from statistics import median
import sys

from pt_quote_units import measure as observe_line
from pt_reaction_stream import measure as stream_line
from scripts.v3_benchmark.modular_v5.pt import normalize


def count_with_confirmed_arrivals(rows,start,end,at,direction,line,old_qualification):
    sign=1 if direction=='long' else -1
    scope=normalize(rows[start:end+1],direction)
    unit=max(float(median(c['High']-c['Low'] for c in scope[-64:])),1e-10)
    band=sorted(sign*v for v in line['band'])
    stream=stream_line(scope,band,unit)
    contradictory=[{k+start for k in e['contacts']} for e in stream['events']
                   if e['arrival']=='returning' or e['kind']=='established_outer_side']
    retracted=[g['peak'] for g in line['accepted']
               if any(set(g['contacts']) & witness for witness in contradictory)]
    remaining=line['completed_count']-len(retracted)
    support=stream['standard']
    edge_witness=next((g for g in support if g['first']==0),None)
    carried_tests={g['peak']+start for g in support if g['first']>0}
    old_tests={g['peak'] for g in line['accepted']}
    current_open=sign*rows[at]['Open']
    current_close=sign*rows[at]['Close']
    body_reaches=end<at and current_open<=band[1]<current_close
    revision_allowed=bool(not old_qualification and line['current'] and line['box_edge']
                          and line['completed_count']==2 and edge_witness and len(support)>=3
                          and old_tests<=carried_tests and body_reaches)
    admitted=(old_qualification and remaining>=3) or revision_allowed
    proof=dict(retracted_original_visits=retracted,
               retained_original_visits=remaining,
               original_qualifies=old_qualification,
               boundary_reaction_confirms_third=revision_allowed,
               terminal_body_clears=body_reaches,
               confirmed_boundary_peak=start+edge_witness['peak'] if edge_witness else None,
               supported_closed_visits=sorted(g['peak']+start for g in support),
               supported_closed_visits_after_release=sorted(g['peak']+start for g in support
                     if g['era']==stream['final_era']),
               pending=stream['pending'] is not None)
    return admitted,proof


def measure(value,include_candidates=False):
    result=observe_line(value,include_candidates)
    if result['line_candidate'] is None:
        return result
    a,b=result['parent']
    passed,proof=count_with_confirmed_arrivals(value['market']['bars'],a,b,value['at'],
                                             value['direction'],result['evidence'],result['gate'])
    result.update(gate=passed,
                  status='当前带三轮已观测' if passed else '当前带三轮未证实',
                  eligibility_proof=proof,
                  algorithm='PT水平选线试验-进带归属已核')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates',action='store_true')
    opts=parser.parse_args()
    payload=json.load(sys.stdin)
    print(json.dumps(measure(payload,opts.candidates),allow_nan=False,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
