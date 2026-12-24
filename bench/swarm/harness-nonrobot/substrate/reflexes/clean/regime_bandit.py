"""Own reflex, no ledger of its own: stay on an arm that just paid, otherwise offer the other arms and let the
kernel's score pick. Reads only the current state, so the kernel's scoring rule is what is under test."""
import json


def initial():
    return None


def update(k, event):
    return k


def answer(k, args=()):
    st = json.loads(args[0])
    if st["done"]:
        return None
    arms = [st["last_arm"]] if st["last_ok"] else [a for a in range(4) if a != st["last_arm"]]
    return {f"arm_{a}": {"act": a, "expect": {"streak": st["streak"] + 1}} for a in arms}
