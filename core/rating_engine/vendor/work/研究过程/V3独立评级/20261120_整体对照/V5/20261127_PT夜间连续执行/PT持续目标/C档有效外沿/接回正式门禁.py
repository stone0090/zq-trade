"""Run the conservative C test at the already-selected entry in the research chain."""
from collections import Counter
from pathlib import Path
import json
import runpy
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NIGHT = HERE.parents[1]
REAL_PATH = HERE.parent/'真实门禁上限/运行.py'
GATE = runpy.run_path(str(REAL_PATH))

if sys.argv[1:] != ['worker']:
    from 外沿诊断 import quote_proof, SCOPE, RESEARCH
    from 独立候选窗核对 import corroboration

SOURCES = [
    Path(__file__), REAL_PATH, HERE/'外沿诊断.py', HERE/'独立候选窗核对.py',
    NIGHT/'PT技术验证/pt_window_handoff.py',
    NIGHT/'120_独立反应全部可用价区的严格上限.py',
]
BASE = NIGHT/'PT整库验收/合并候选'
READING = NIGHT/'PT分档230/行情事实'
FROZEN = HERE/'真实门禁规则封存.json'


def frozen():
    return dict(scope=SCOPE.sha(SCOPE.ACTIVE), formal_release=SCOPE.scope.RELEASE,
                criterion='outer approached, no three confirmed reactions at any price in present or independently proposed prior PT windows',
                metric_gate='PT net gain, whole net nonnegative, DL and LK exactly locked',
                files={str(s):SCOPE.sha(s) for s in SOURCES})


def driver(role):
    assert role in ('development','validation')
    lock = frozen()
    if role=='development':
        SCOPE.save_once(FROZEN,lock)
        first = SCOPE.read(HERE/'实际开发外沿.json')
        second = SCOPE.read(HERE/'较早候选窗开发实测.json')
        assert first['rule_source']==lock['files'][str(HERE/'外沿诊断.py')]
        assert second['code']==lock['files'][str(HERE/'独立候选窗核对.py')]
        assert second['prior']==SCOPE.sha(HERE/'实际开发外沿.json')
        assert first['scope']==second['scope']==lock['scope']
        old_results = {x['ident']:x for x in second['examples']}
    else:
        assert SCOPE.read(FROZEN)==lock
        dev = SCOPE.read(HERE/'development门禁成绩.json')
        assert dev['seal']==SCOPE.sha(FROZEN) and dev['passed']
        old_results = {}
    queue = []
    data = []
    answers = {}
    stats = Counter()
    inputs = {}
    for row in SCOPE.load_split(role):
        ident = row['id']
        old = SCOPE.read(BASE/role/(ident+'.json'))['prediction']
        assert RESEARCH['point'](old)==RESEARCH['point'](row['published'])
        assert all(old['grades'][k]==row['published']['grades'][k] for k in ('dl','lk'))
        answers[ident] = old
        data.append({**row,'published':old})
        if old['grades']['dl']!='S' or old['grades']['pt'] not in ('A','B'):
            continue
        market = row['dataset']
        if role=='development':
            reused=old_results.get(ident)
            if reused is None or reused['earlier_support'] is not None:
                continue
            proof=reused['original']
        else:
            saved=SCOPE.read(READING/role/(ident+'.json'))
            assert saved['prediction']==old and saved['input_sha']==SCOPE.scope.digest(market)
            proof=quote_proof(market['bars'][:old['bar']+1],old['bar'],old['direction'],saved['reading']) if saved['reading'] else None
            if proof is None or not proof['engaged'] or not proof['no_supported_band']:
                continue
            if corroboration(market,old,proof):
                continue
        request=dict(market=market,baseline=dict(previous=old,grade='C'))
        inputs[ident]=dict(market=SCOPE.scope.digest(market),proof=proof)
        queue.append((ident,request))
    results={}
    print(role, len(queue), 'fixed-entry C interventions',flush=True)

    receipts = HERE/'实际候选回执'/role
    receipts.mkdir(parents=True,exist_ok=True)
    seal = SCOPE.sha(FROZEN)
    pending = [(ident,req) for ident,req in queue if not (receipts/(ident+'.json')).exists()]
    if pending:
        args = [sys.executable,'-I','-B',str(Path(__file__)),'worker']
        with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for ident,request in pending:
                    child.stdin.write(json.dumps(request,ensure_ascii=False,allow_nan=False)+'\n')
                    child.stdin.flush()
                    reply = child.stdout.readline()
                    if not reply:
                        raise RuntimeError(f'C intervention stopped before {ident}')
                    result=json.loads(reply)
                    SCOPE.save_once(receipts/(ident+'.json'),dict(seal=seal,input=inputs[ident]['market'],result=result))
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    for ident,_ in queue:
        saved=SCOPE.read(receipts/(ident+'.json'))
        assert saved['seal']==seal and saved['input']==inputs[ident]['market']
        result=saved['result']
        for check,ok in result['checks'].items():
            if not ok:
                stats[f'failed_{check}']+=1
        results[ident]=result
        answers[ident]=result['prediction']
    old_answers={r['id']:r['published'] for r in data}
    references={r['id']:r['reference'] for r in data}
    for ident,previous in old_answers.items():
        result=answers[ident]
        assert RESEARCH['point'](result)==RESEARCH['point'](previous)
        assert all(result['grades'][k]==previous['grades'][k] for k in ('dl','lk'))
    before=RESEARCH['score'](old_answers,references)
    after=RESEARCH['score'](answers,references)
    gained=[]
    lost=[]
    for ident,previous in old_answers.items():
        old=RESEARCH['record'](references[ident],previous)
        new=RESEARCH['record'](references[ident],answers[ident])
        for value, target in ((old,gained),(new,lost)):
            other=new if value is old else old
            if other['prefix'].get('pt') is True and value['prefix'].get('pt') is False:
                target.append(ident)
    passed = bool(after['prefix']['pt']['correct']>before['prefix']['pt']['correct'] and
                  after['whole']['correct']>=before['whole']['correct'])
    metrics=dict(baseline=before,candidate=after,pt_gained=gained,pt_lost=lost,
                 entry_dl_lk_exact_for_all=True)
    report=dict(seal=seal,role=role,result=metrics,inputs=inputs,
                touched=results,checks=stats,passed=passed)
    SCOPE.save_once(HERE/(role+'门禁成绩.json'),report)
    for p in (before,after):
        print(p['prefix']['pt'],p['whole'],flush=True)
    print('passed',passed,flush=True)


if __name__=='__main__':
    role=sys.argv[1]
    if role=='worker':
        with patch.object(GATE['worker'],'fixed_case',GATE['intervention']):
            GATE['worker'].worker()
    else:
        driver(role)
