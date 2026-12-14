"""Run application suites in separate processes and temporary data directories, offline."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SUITES=('test_attention_v5.py','test_gt_evaluation.py','test_workflow_fixes.py','test_foundation.py','test_api.py','test_enhancements.py','test_fresh_db.py','test_migration.py','test_frontend.py','test_scanner.py','test_detail_actions.py','test_gt_input_preparation.py','test_decision_contract.py','test_standard_required_conditions.py','test_release_evidence.py','test_release_review_workflow.py','test_holding_research.py','test_plan_research.py','test_plan_p02.py','test_hk_provider_buckets.py','test_runtime_ops.py','test_gt_rating_basis_registry.py','test_rating_parity.py','test_rating_engine.py','test_gt_doubtful_brief.py',
        'test_gt_workbench.py','test_gt_workbench_pages.py')

def main():
    for suite in SUITES:
        with tempfile.TemporaryDirectory(prefix='zq-test-') as temporary:
            env=dict(os.environ)
            # Explicit paths override inherited production config as well as derived defaults.
            env.update(ZQ_DATA_DIR=temporary,ZQ_DB_PATH=str(Path(temporary)/'zqtrade.db'),
                       ZQ_CHARTS_DIR=str(Path(temporary)/'charts'),ZQ_LABELS_CSV=str(Path(temporary)/'labeled_cases.csv'),
                       ZQ_LOG_DIR=str(Path(temporary)/'logs'),ZQ_KLINE_DATA_DIR=str(Path(temporary)/'cache'),
                       ZQ_SCHEDULER_ENABLED='0',ZQ_IMPORT_LABELED_CASES='0',ZQ_PLAN_RESEARCH_ENABLED='0',ZQ_HOLDING_RESEARCH_ENABLED='0')
            bootstrap="""
import runpy,sys
from unittest.mock import patch
import socket
# A successful application suite must never rely on public network access.
original_connect=socket.socket.connect
original_connect_ex=socket.socket.connect_ex
def offline(*args,**kwargs): raise AssertionError('External network access is disabled in application tests')
socket.socket.connect=offline
socket.socket.connect_ex=offline
# This legacy suite checks add responses; real providers are tested separately.
if sys.argv[1].endswith('test_enhancements.py'):
    with patch('web.routes.universe._trigger_background_analysis'):
        path=sys.argv[1];sys.argv=[path];runpy.run_path(path,run_name='__main__')
else:
    path=sys.argv[1];sys.argv=[path];runpy.run_path(path,run_name='__main__')
"""
            print(f'\nRunning {suite} (isolated, offline)',flush=True)
            result=subprocess.run([sys.executable,'-c',bootstrap,str(ROOT/'tests'/suite)],cwd=ROOT,env=env,timeout=120)
            if result.returncode:return result.returncode
    print('\nAll application suites passed; production data was not used.')
    return 0

if __name__=='__main__':raise SystemExit(main())
