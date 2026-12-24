"""perjob without `async`: one waiting bet per format, on that job's own receipt. Needs `contains`.

expect accepted; until its receipt comes; void when the receipt can no longer come (lost).
`fade` and `probe` need the diffs of the same name (other harnesses ignore them).
"""
from common import Ids, params, route, safe

P = params(safe=0.6, epoch=0, rearm=0, fade=1.0, probe=False, lost=6)
ids = Ids(P["epoch"], P["rearm"])


def propose(s):
    job = s["job"]
    return {ids(s): {"act": route(s, "fast"), "async": False, "fade": P["fade"], "probe": P["probe"],
                     "expect": {"receipts": [{"job": job, "ok": True}]}, "until": {"receipts": [{"job": job}]},
                     "void": {"tick": s["tick"] + P["lost"]}, "within": 2 * P["lost"]},
            "safe": safe(s, P["safe"])}
