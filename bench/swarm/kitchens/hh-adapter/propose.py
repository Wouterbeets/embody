"""Champion on the unmodified harness (33fc508).

The champion's own bets last thousands of ticks, stream a new action every tick and test nested values with >=, <= and deltas.
The base Loop can do none of the three, so it only gets one bet per tick, "the next tick arrives". That bet cannot fail for a
robot reason, so the harness never wakes a mind, whatever the robot does."""
from champion_shim import act


def propose(state):
    return {"champion": {"act": act(state), "expect": {"tick": state["tick"] + 1}}}
