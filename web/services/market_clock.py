"""Compatibility import for the exchange clock."""
import sys

from core.data import market_clock

# Share the calendar cache and keep patches to the old path effective inside
# clock helpers, which call one another through their module globals.
sys.modules[__name__] = market_clock
