"""Champion on harness-variants `pick`, whose `steer` and `min` allow a bet that can really fail: this task is held within 2 minutes.
Install as propose.py."""
from champion_shim import act


def propose(state):
    return {"hold_" + state["task"]["name"]: {"act": act(state), "steer": True, "within": 60000,
                                              "expect": {"held": {"min": state["held"] + 1}}}}
