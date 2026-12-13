"""Use first departure only when the later bar confirms that same departure."""
from confirmed_displacement import first_of_episode
from market_events_v10 import DEPENDENCIES as SHARED
from market_events_v10 import accept, choose as choose_previous

DEPENDENCIES=(*SHARED,'market_events_v10.py','confirmed_displacement.py')


def choose(bars,candidates,incumbent):
    best,facts=choose_previous(bars,candidates,incumbent)
    if best!=incumbent:
        return best,facts
    return first_of_episode(bars,candidates,incumbent)
