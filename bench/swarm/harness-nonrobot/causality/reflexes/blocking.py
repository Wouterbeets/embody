"""One bet per format, held until its receipt: the README's natural reading of expect/until/within.

audit=1 stakes a waiting bet on every fast job; audit=k only on every k-th visit, and the
other fast jobs carry a bet that is voided at the next visit, so they neither block nor teach.
"""
from common import Ids, params, route, safe

P = params(safe=0.6, within=3, audit=1, epoch=0, rearm=0)
ids, visits = Ids(P["epoch"], P["rearm"]), {}


def propose(s):
    x = s["format"]
    visits[x] = visits.get(x, 0) + 1
    fast = {"act": route(s, "fast"), "expect": {f"fast_ok_{x}": s[f"fast_ok_{x}"] + 1}}
    if visits[x] % P["audit"] == 0:
        fast.update(until={f"fast_fail_{x}": s[f"fast_fail_{x}"] + 1}, within=P["within"])
    else:
        fast.update(void={"format": x})
    return {ids(s): fast, "safe": safe(s, P["safe"])}
