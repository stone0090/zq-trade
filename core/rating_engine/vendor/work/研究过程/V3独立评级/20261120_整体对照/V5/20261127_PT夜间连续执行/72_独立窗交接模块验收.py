"""Verify the PT handoff adapter mirrors its frozen study and stays market-only."""
from collections import Counter
from importlib.util import module_from_spec,spec_from_file_location
import json
from math import isclose
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent

def local(name,path):
    spec=spec_from_file_location(name,ROOT/path)
    m=module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

trial=local('nested_study','70_嵌套窗交叉证据.py')
bench=trial.bench
archive=trial.OUT
OUT=bench.FORENSICS
from pt_window_handoff import measure
from pt_module import measure as measure_PT


def audit(event,args):
    if event in ('open','os.system','subprocess.Popen','socket.connect','sqlite3.connect'):
        raise PermissionError('Market-only measurement used an external input: '+event)


def worker():
    q=json.load(sys.stdin)
    sys.addaudithook(audit)
    answer=measure(q)
    print(json.dumps(answer,ensure_ascii=False,allow_nan=False))


def validation(role):
    trial.windows.trial.guard.load_split(role)
    result=bench.read(archive/(role+'-嵌套窗交叉证据.json'))
    evidence=archive/role/'几何候选封存.json'
    sources=bench.read(evidence)
    assert result['objects']==bench.sha(evidence) and result['config']==bench.sha(trial.CONFIG)
    locked={r['id']:r for r in result['cases']}
    rows,_=bench.configure(role)
    tally=Counter()
    mismatches=[]
    capsule=False
    receipts=[]
    for row,r in rows:
        ident=r['id']
        q=archive/role/(ident+'.json')
        assert sources['files'][ident]==bench.sha(q)
        recorded=bench.read(q)
        p=row['published']
        candidate=next((o for o in recorded['options'] if 'official' in o['families']),None)
        supplied=dict(grade=p['grades']['dl'],span=candidate['window'] if candidate else None)
        args=dict(market=row['dataset'],at=p['bar'],direction=p['direction'],dl=supplied)
        isolated=measure_PT(args)
        computed=measure(args)
        assert computed['original_pt']==isolated
        assert computed['entry_sha']==p['entry_sha'] and computed['original_dl']==supplied
        assert computed['direction']==p['direction'] and computed['pt']['input_sha']==p['entry_sha']
        compare=locked[ident]['outcomes']['same_level_plus_active_body']['new']
        new=bool(computed['handoff'])
        expected=bool(compare and not isolated.get('gate'))
        center=computed['pt']['line_candidate']
        matches=((not compare and not bool(computed['pt'].get('gate'))) or bool(
                   compare and computed['pt'].get('gate') and center is not None and
                   isclose(compare['line']['center'],center,rel_tol=1e-12,abs_tol=1e-12)))
        if new!=expected or not matches:
            mismatches.append(dict(n=r['n'],id=ident,new_arm_result=new,expected_arm_result=expected,
                                   observed_price=center,expected_price=compare and compare['line']['center']))
        yes=r['grade']!='C'
        aligned=(p['bar'],p['direction'],p['entry_sha'])==(r['at'],r['side'],r['prefix_sha'])
        previous_good=bool(aligned and isolated.get('gate') and bench.inside({'center':isolated['line_candidate']},r))
        new_good=bool(aligned and computed['pt'].get('gate') and bench.inside({'center':center},r))
        tally.update(n=1,positive=yes,negative=not yes,handoff=new,DL_input_exact=True,
                old_positive=yes and previous_good,new_positive=yes and new_good,
                positive_added=yes and new_good and not previous_good,
                positive_lost=yes and previous_good and not new_good,
                old_false=not yes and aligned and bool(isolated.get('gate')),
                new_false=not yes and aligned and bool(computed['pt'].get('gate')))
        if new:
            assert computed['handoff']['pt_observation_span']!=supplied['span']
            assert bench.digest(bench.Context.freeze(args['market'],args['at'],args['direction'],
                          computed['handoff']['pt_observation_span']).dataset)==p['entry_sha']
            keep=args['market']['bars'][:args['at']+1]
            after=[dict(Open=1.,High=1.1,Low=.9,Close=1.,Volume=0,time='after-cutoff')]*8
            with_post=dict(args,market=dict(args['market'],bars=keep+after))
            assert computed==measure(with_post)
            alias=dict(args,market=dict(args['market'],symbol='REMOVED_LABEL'))
            altered=measure(alias)
            assert altered['handoff']==computed['handoff']
            assert altered['pt']['line_candidate']==center
            if not capsule:
                child=subprocess.run([sys.executable,str(Path(__file__)),'worker'],
                       input=json.dumps(args),capture_output=True,text=True,check=True)
                assert json.loads(child.stdout)==json.loads(json.dumps(computed))
                capsule=True
        receipts.append(dict(id=ident,n=r['n'],direction=r['side'],official_DL=supplied,
                  official_entry_sha=p['entry_sha'],accepted_handoff=computed['handoff'],
                  geometry_matches=bool(new_good),already_measurable=bool(isolated.get('gate'))))
    report=dict(role=role,linked_source=bench.sha(evidence),module=bench.sha(OUT/'pt_window_handoff.py'),
                metrics=tally,exact_study_disagreement=mismatches,measured_handoff_no_file_io=capsule,
                rows=receipts)
    bench.save_once(OUT/(role+'-独立窗交接模块验收.json'),report)
    print(role,dict(tally),'deviations',len(mismatches),'no_file_io_fixture',capsule,flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':
        worker()
    else:
        validation(sys.argv[1])
