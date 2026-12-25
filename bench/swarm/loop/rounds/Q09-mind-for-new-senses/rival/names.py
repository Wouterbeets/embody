"""What a number's name and place suggest it is. Only a hint for meaning.py, which still checks every number by its values."""
import re

SPEED = {"vel", "velocity", "speed", "spd", "rate", "rates", "dot", "v", "dq", "dps", "vx", "vy", "vz", "qd", "velocities", "speeds"}
GYRO = {"gyro", "omega", "rates", "wx", "wy", "wz", "gyr", "angvel"}
TILT = {"attitude", "rpy", "euler", "roll", "pitch", "yaw", "heading", "bank", "orientation", "tilt", "att", "ypr"}
JOINT = {"joint", "joints", "encoder", "encoders", "leg", "legs", "motor", "motors", "q", "dq", "theta"}
GOAL = {"goal", "waypoint", "target", "wp", "dest", "destination"}
FEET = {"contact", "contacts", "foot", "feet", "sole", "ground", "touch"}
PLACE = {"pos", "position", "p", "v", "odom", "x", "y", "z", "vx", "vy", "vz", "base", "gps", "vel", "velocity"}
AXES, ANGLES = ("x", "y", "z"), ("roll", "pitch", "yaw")


def suggest(path):
    """A key of the body's own state, such as "vx", ("dq", 3) or ("goal", 0), or None."""
    words, index = set(), None
    for k in path:
        if isinstance(k, int):
            index = k
        else:
            words |= set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(k)).lower()))
    side = 0 if words & {"l", "left"} else 1 if words & {"r", "right"} else None
    fast = bool(words & SPEED)
    angle = "yaw" if words & {"yaw", "heading"} else "roll" if words & {"roll", "bank"} else "pitch" if "pitch" in words else None
    part = "knee" if "knee" in words else "hip" if "hip" in words else "ankle" if "ankle" in words else None
    if part:
        at = {("hip", "yaw"): 0, ("hip", "roll"): 1, ("hip", "pitch"): 2, ("ankle", "pitch"): 4, ("ankle", "roll"): 5}.get((part, angle), 3 if part == "knee" else None)
        return None if at is None or side is None else ("dq" if fast else "q", 6 * side + at)
    axis = next((i for i, a in enumerate(AXES) if words & {a, "v" + a, "w" + a}), index)
    if words & GOAL:
        return ("goal", axis) if axis in (0, 1) else None
    if words & FEET:
        return ("contact", side if side is not None else index)
    if words & GYRO:
        return "w" + AXES[ANGLES.index(angle) if angle else axis] if angle or axis in (0, 1, 2) else None
    if words & TILT:
        if angle and "euler" not in words:
            return angle
        order = ANGLES[::-1] if words & {"zyx", "ypr"} else ANGLES
        return angle or (order[index] if index in (0, 1, 2) else None)
    if words & JOINT:
        if index is None or index > (11 if side is None else 5):
            return None
        return ("dq" if fast else "q", index + 6 * (side or 0))
    if words & PLACE:
        return ("v" if fast else "") + AXES[axis] if axis in (0, 1, 2) else None
    return None
