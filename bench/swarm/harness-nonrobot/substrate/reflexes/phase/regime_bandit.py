"""Own reflex, no ledger: the bet id names the phase, so lifetime Laplace scores start fresh at each announced change.
Uses the change times 60 and 120 from the task description, as both published reflexes do (they are not in the state)."""
import json


def initial():
    return None


def update(k, event):
    return k


def answer(k, args=()):
    st = json.loads(args[0])
    if st["done"]:
        return None
    phase = (st["t"] >= 60) + (st["t"] >= 120)
    stale = st["last_arm"] if st["t"] in (60, 120) else None
    return {f"p{phase}_arm_{a}": {"act": a, "expect": {"streak": st["streak"] + 1}} for a in range(4) if a != stale}
