"""Arm A's breaker inside propose.py: the ledger lives in the reflex and hh's bets are decoration."""
from cb import Breaker
from common import params, route

P = params(alpha=0.35, theta=0.45, cooldown=100)
cb = Breaker(**P)


def propose(s):
    cb.observe(s)
    x = s["format"]
    impl = cb.route(x, s["job"], s["tick"])
    return {impl: {"act": route(s, impl), "expect": {f"fmt_ok_{x}": s[f"fmt_ok_{x}"] + 1}, "void": {"format": x}}}
