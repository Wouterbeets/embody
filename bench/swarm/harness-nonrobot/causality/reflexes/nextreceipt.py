"""As perjob, but on counters only: "the format's next fast receipt is an acceptance". Needs `async`, not `contains`."""
from common import Ids, params, route, safe

P = params(safe=0.6, epoch=0, rearm=0, fade=1.0, probe=False, lost=6)
ids = Ids(P["epoch"], P["rearm"])


def propose(s):
    x = s["format"]
    ok, bad = f"fast_ok_{x}", f"fast_fail_{x}"
    return {ids(s): {"act": route(s, "fast"), "async": True, "fade": P["fade"], "probe": P["probe"],
                     "expect": {ok: s[ok] + 1}, "until": {bad: s[bad] + 1},
                     "void": {"tick": s["tick"] + P["lost"]}, "within": 2 * P["lost"]},
            "safe": safe(s, P["safe"])}
