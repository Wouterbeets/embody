"""Champion on harness main 73aac72, whose `steer` and `min` allow a bet that can really fail: this task is held within 2 minutes.
Install as propose.py. The bet is named by the count held, not the task: the count moves one tick before the task does, and
the harness sends no action at all while the open bet's name is missing from what propose returns."""
from champion_shim import act


def propose(state):
    n = state["held"] + 1
    return {f"hold_{n}": {"act": act(state), "steer": True, "within": 60000, "expect": {"held": {"min": n}}}}
