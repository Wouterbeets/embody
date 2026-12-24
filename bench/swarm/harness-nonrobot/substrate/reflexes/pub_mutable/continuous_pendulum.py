import json
import math

DT = 0.02
G = 9.81
MAX_ACT = 5.0
K_SPRING = 25.0
K_DAMP = 10.0
_sin = math.sin


def _clamp(x, lo=-MAX_ACT, hi=MAX_ACT):
    return lo if x < lo else (hi if x > hi else x)


def initial():
    return {
        "prev_t": None,
        "prev_angle": None,
        "prev_speed": None,
        "prev_act": None,
        "eff_gain": 1.0,
        "known": False,
        "flipped": False,
        "flip_suspected": False,
    }


def update(knowledge, event):
    if type(event) is not dict:
        return knowledge
    name = event.get("name")
    if name != "embody.step" and name != "embody.wake":
        return knowledge
    payload = event.get("payload")
    if type(payload) is not dict:
        return knowledge
    state = payload.get("state")
    if type(state) is not dict or "angle" not in state or "speed" not in state:
        return knowledge

    t = state.get("t")
    angle = state["angle"]
    speed = state["speed"]
    bet = payload.get("bet")
    raw_act = bet.get("act") if type(bet) is dict else None
    new_act = _clamp(raw_act) if raw_act is not None else None

    eff_gain = knowledge["eff_gain"]
    known = knowledge["known"]
    flipped = knowledge["flipped"]
    flip_suspected = knowledge["flip_suspected"]

    prev_t = knowledge["prev_t"]
    prev_angle = knowledge["prev_angle"]
    prev_speed = knowledge["prev_speed"]
    prev_act = knowledge["prev_act"]

    if (
        prev_angle is not None
        and prev_speed is not None
        and prev_act is not None
        and (t is None or prev_t is None or t == prev_t + 1)
    ):
        dv_ctrl = (speed - prev_speed) / DT - G * _sin(prev_angle)
        abs_act = abs(prev_act)

        if not known:
            if abs_act >= 0.05:
                eff = dv_ctrl / prev_act
                if 0.5 <= abs(eff) <= 1.5:
                    eff_gain = eff
                    known = True
        else:
            pred_dv = eff_gain * prev_act
            res = abs(dv_ctrl - pred_dv)
            if res < 0.2:
                if abs_act >= 0.05:
                    eff = dv_ctrl / prev_act
                    if 0.5 <= abs(eff) <= 1.5:
                        eff_gain = eff
                        flip_suspected = False
            else:
                eff = (dv_ctrl / prev_act) if abs_act >= 0.1 else None
                if eff is not None and 0.7 <= abs(eff) <= 1.3 and (eff * eff_gain < 0.0 or flip_suspected):
                    eff_gain = eff
                    flipped = True
                    flip_suspected = False
                elif not flipped and not flip_suspected:
                    eff_gain = -eff_gain
                    flipped = True
                    flip_suspected = True

    return {
        "prev_t": t,
        "prev_angle": angle,
        "prev_speed": speed,
        "prev_act": new_act,
        "eff_gain": eff_gain,
        "known": known,
        "flipped": flipped,
        "flip_suspected": flip_suspected,
    }


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None

    angle = state["angle"]
    speed = state["speed"]
    eff_gain = knowledge["eff_gain"]
    if abs(eff_gain) < 0.1:
        eff_gain = 1.0 if eff_gain >= 0.0 else -1.0

    desired_accel = -G * _sin(angle) - K_SPRING * angle - K_DAMP * speed
    act = _clamp(desired_accel / eff_gain)

    if not knowledge["known"] and abs(act) < 0.5:
        act = 1.0 if act >= 0.0 else -1.0

    return {
        "pd": {
            "act": act,
            "expect": {"t": state["t"] + 1},
            "within": 1,
            "want": 1.0,
        }
    }
