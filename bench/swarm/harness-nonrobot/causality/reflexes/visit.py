"""Every bet settles at the format's next visit, so nothing ever blocks.

fast_X bets that by then exactly one more fast job of X was accepted and none rejected.
`void` covers "no receipt yet" (which is also what a lost receipt looks like).
`fade` needs the diff of the same name.
"""
from common import Ids, params, route, safe

P = params(safe=0.6, epoch=0, rearm=0, fade=1.0)
ids = Ids(P["epoch"], P["rearm"])


def propose(s):
    x = s["format"]
    ok, bad = f"fast_ok_{x}", f"fast_fail_{x}"
    return {ids(s): {"act": route(s, "fast"), "expect": {ok: s[ok] + 1, bad: s[bad]}, "void": {ok: s[ok], bad: s[bad]}, "fade": P["fade"]},
            "safe": safe(s, P["safe"])}
