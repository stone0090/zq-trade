"""A completed departure followed by a retest separates two market events."""
from pathlib import Path
import sys
from unittest.mock import patch
from 回踩事件 import events
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'PT两次未及以前的同段测试'))
import pt_membership_runtime as previous
from pt_membership_runtime import outer_clock

VERSION='v5-research-clock-return-after-clearance'
prior_choose=outer_clock.choose

def choose(data,coords,order,selector):
    picked,receipt=prior_choose(data,coords,order,selector)
    original=int(order[0])
    if picked==original:
        return picked,receipt
    bars=data['bars']; early,late=receipt['early'],receipt['late']
    assert [early,late]==[coords[picked][0],coords[original][0]] and receipt['reason']=='prior_cross_retained'
    readings=events(bars,early,late,receipt['band'])
    returned=readings['returned'] is not None
    return (original if returned else picked),{**receipt,'reason':'return_after_clearance' if returned else receipt['reason'],
                                               'departure_and_return':readings}

def predict(snapshot,bundle,coefficients):
    with patch.object(outer_clock,'choose',choose):
        outcome=previous.predict(snapshot,bundle,coefficients)
    return {**outcome,'research_variant':VERSION}
