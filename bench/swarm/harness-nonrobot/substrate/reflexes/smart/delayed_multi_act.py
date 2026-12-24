"""Own reflex for the one-bet kernel: remember the dispatches in the fold and bet each tick on the completion that is
due next tick. A real prediction about the world, but carried by a different job's bet id."""
import json


def initial():
    return {}


def update(k, event):
    if event["name"].startswith("embody.") and event["payload"]["bet"]:
        k[event["payload"]["state"]["t"] + 3] = event["payload"]["bet"]["act"]
    return k


def answer(k, args=()):
    st = json.loads(args[0])
    a, t = st["arrived_id"], st["t"]
    if st["done"] or a is None:
        return None
    return {f"dispatch_{a}": {"act": a, "expect": {"completed_id": k[t + 1]} if t + 1 in k else {"t": t + 1}}}
