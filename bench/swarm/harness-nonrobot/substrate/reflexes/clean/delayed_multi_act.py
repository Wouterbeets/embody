"""Own reflex: every dispatch bets on its own completion. "parallel" asks a multi-bet kernel not to block on it;
the unmodified kernel ignores the key."""
import json


def initial():
    return None


def update(k, event):
    return k


def answer(k, args=()):
    st = json.loads(args[0])
    a = st["arrived_id"]
    if st["done"] or a is None:
        return None
    return {f"dispatch_{a}": {"act": a, "expect": {"completed_id": a}, "within": 3, "parallel": True}}
