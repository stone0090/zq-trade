"""Reconcile the newest strict PT misses with already measured fixed-entry gate reach."""
from collections import Counter
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
CHECK=TARGET/'研究库完整增量-reached-wick.json'
PRIOR=TARGET/'真实门禁上限/上限实测.json'
NOMINATE=HERE/'取证.py'
source=runpy.run_path(str(NOMINATE))
scope,guard=source['scope'],source['guard']


def run():
    checkpoint=scope.read(CHECK)
    assert checkpoint['scope']==scope.sha(scope.ACTIVE) and checkpoint['checkpoint_improved']
    old_ceiling=scope.read(PRIOR)
    theoretical={}
    reviews={}
    sections={'development':Counter(),'validation':Counter(),'research_230':Counter()}
    for role in ('development','validation'):
        report=HERE/'实际外沿'/(role+'外沿整链.json')
        assert scope.sha(report)==checkpoint['proof_files'][role]
        changes=scope.read(report)['changed']
        fs, candidates={},{}
        for row,p,reading,_ in source['rows'](role):
            ident=row['id']
            c=changes.get(ident,p)
            fs[ident]=row['reference']
            candidates[ident]=c
            assert guard['point'](p)==guard['point'](c)==guard['point'](row['published'])
            assert all(p['grades'][d]==c['grades'][d]==row['published']['grades'][d] for d in ('dl','lk'))
            prefixes=guard['record'](row['reference'],c)['prefix']
            if 'pt' not in prefixes:
                continue
            pt=next(x for x in row['reference']['cells'] if x['dim']=='pt')
            if prefixes['pt']:
                status='correct'
            elif not prefixes['dl']:
                status='wrong_DL'
            elif guard['point'](c)!=(pt['at'],pt['side'],pt['input_sha']):
                status='different_PT_reference_context'
            else:
                status='exact_PT_miss'
            locked_reach=None
            if status=='exact_PT_miss':
                change=c['grades']['pt']+'→'+pt['reference']
                proof=old_ceiling['cases'].get(ident)
                if proof and proof['change']==change:
                    locked_reach=all(proof['checks'].values())
                reviews[ident]=dict(role=role,change=change,proof=proof if proof and proof['change']==change else None,
                                    market_band=bool(reading))
            for collection in (sections[role],sections['research_230']):
                collection[status]+=1
                if status=='exact_PT_miss':
                    collection['grade_change/'+change]+=1
                    collection['existing_forced_letter_parity/'+str(locked_reach)]+=1
        assert guard['score'](candidates,fs)==checkpoint['role_scores'][role]['candidate']
    for role,c in sections.items():
        strict=c['correct']+c['exact_PT_miss']
        mathematical_total=sum(c[k] for k in ('correct','wrong_DL','different_PT_reference_context','exact_PT_miss'))
        assert mathematical_total==checkpoint['role_scores'][role]['candidate']['prefix']['pt']['total']
        proven_path_with_forced_letters=c['correct']+c['existing_forced_letter_parity/True']
        theoretical[role]=dict(scored=mathematical_total,maximum_if_every_fixed_context_PT_label_correct=strict,
                               prior_proof_forced_labels_reaches_at_least=proven_path_with_forced_letters)
        print(role,dict(c),theoretical[role],flush=True)
    scope.save_once(HERE/'剩余固定入口可达性.json',dict(scope=scope.sha(scope.ACTIVE),checkpoint=scope.sha(CHECK),
        code=scope.sha(Path(__file__)),cache_ceiling=scope.sha(PRIOR),diagnosis_only=True,
        groups=sections,theoretical=theoretical,cases=reviews))


if __name__=='__main__':
    run()
