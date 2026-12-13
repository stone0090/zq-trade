from pathlib import Path
import runpy

DEPENDENCIES=[Path(__file__).resolve().with_name('行情证据.py')]
evidence=runpy.run_path(str(DEPENDENCIES[0]))['evidence']
INCUMBENT='B'


def nominate(market,prediction,trace):
    return evidence(market['bars'][:prediction['bar']+1],prediction['direction'],trace['observed'])
