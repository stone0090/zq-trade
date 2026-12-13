"""Move an unconfirmed impulse to the currently pending test after it retraces."""
from impulse_terminal import detect
from swing_break_retest import break_at
from swing_pending_relative import pending
from swing_reclaim import pending_side
from terminal_launch import launch_at


def choose(bars, incumbent, ballots):
    at,side = incumbent
    end = len(bars)-1
    point = (end,side)
    if at+3>=end or not any(tuple(v)==point for v in ballots.values()):
        return incumbent, {}
    early_view = bars[:at+4]
    release = detect(early_view,at,side)
    if (release is None or detect(bars,at,side) or break_at(early_view,at,side)
            or launch_at(early_view,at,side)):
        return incumbent, {}
    direct = pending(bars,side)
    outer = pending_side(bars,side)
    if not direct or not outer or direct['reclaim']!=at or outer['reclaim_high']!=at:
        return incumbent, {}
    return point,{'failed_release': at, 'pending':direct,'outside':outer}
