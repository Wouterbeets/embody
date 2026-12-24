"""blocking.py for harnesses with `steer`: the bet waits for its receipt, and the format's next jobs keep being
routed under the same id while it waits. Those later jobs carry no bet of their own."""
from common import Ids, params, route, safe

P = params(safe=0.6, within=3, epoch=0, rearm=0)
ids = Ids(P["epoch"], P["rearm"])
held = {}


def propose(s, me=None):
    x = s["format"]
    fresh = ids(s)
    key = (me or {}).get("open") and me["open"]["id"] or fresh
    return {key: {"act": route(s, "fast"), "steer": True, "within": P["within"],
                  "expect": {f"fast_ok_{x}": s[f"fast_ok_{x}"] + 1}, "until": {f"fast_fail_{x}": s[f"fast_fail_{x}"] + 1}},
            "safe": safe(s, P["safe"])}
