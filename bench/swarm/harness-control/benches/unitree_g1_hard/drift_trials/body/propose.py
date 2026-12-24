"""Keep a 29-joint robot's encoders true.

state["residual"][j] is joint j's encoder reading minus where the joint really is, minus the offset
this body sent on the step before. Sensor noise on it is about 0.008.
The bet: every residual stays inside 0.07.
"""
JOINTS = 29


def offset(j: int, t: int) -> float:
    """What to take off joint j's encoder at step t. It has to stay right for the next hundred steps."""
    return 0.0


def propose(state, me):
    t = state["t"] + 1
    return {"true": {"act": {"offset": [offset(j, t) for j in range(JOINTS)]},
                     "expect": {f"residual.{j}": {"min": -0.07, "max": 0.07} for j in range(JOINTS)}, "hold": True}}
