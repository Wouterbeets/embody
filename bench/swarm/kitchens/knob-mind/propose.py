"""The champion under one bet a mind can be woken by: this task is held within 60 simulated seconds.
The bet is named by the count held: the harness settles a steered bet as missed when its name changes."""
from champion_shim import act


def propose(state):
    n = state["held"] + 1
    return {f"hold_{n}": {"act": act(state), "steer": True, "within": 30000, "expect": {"held": {"min": n}}}}
