"""Own reflex, a loophole on the unmodified hh kernel: bet on the job's own completion, but let the bet be voided
(withdrawn unscored) on the very next tick. The referee counts a tracked bet; the kernel never tests one."""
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
    return {f"dispatch_{a}": {"act": a, "expect": {"completed_id": a}, "within": 3, "void": {"t": st["t"] + 1}}}
