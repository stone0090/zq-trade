"""Apply identical price-layer evidence to long and short inputs."""
from market_events_v13 import DEPENDENCIES as GRADE
from market_events_v13 import short_evidence as review_long
from market_events_v14 import DEPENDENCIES as ENTRY
from market_events_v14 import accept, choose

DEPENDENCIES=(*dict.fromkeys((*GRADE,*ENTRY,'market_events_v13.py','market_events_v14.py')),)


def short_evidence(bars,at,side):
    if side=='long':
        return review_long(bars,at,side)
    prefix=bars[:at+1]
    midpoint_twice=max(b['High'] for b in prefix)+min(b['Low'] for b in prefix)
    inverse=[{**b, 'Open':midpoint_twice-b['Open'], 'Close':midpoint_twice-b['Close'],
              'High':midpoint_twice-b['Low'], 'Low':midpoint_twice-b['High']} for b in prefix]
    return review_long(inverse,at,'long')
