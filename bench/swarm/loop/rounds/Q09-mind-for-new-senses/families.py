#!/usr/bin/env python3
"""Four troubles for the senses that a renaming rule can't fix, around robo12-v2's own world. Only the messages change.

    families.py BODY VARIANT SEED [LOG]      VARIANT: a name from VARIANTS, "clean", or one of the kit's own families
    LOG ending in .full.gz keeps every message and command; any other keeps one in 50.
"""
import gzip
import json
import math
import random
import sys
from pathlib import Path

ROUNDS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROUNDS.parent / "kit" / "robo12"), str(ROUNDS / "Q01-walker-senses" / "tests")]
import play  # noqa: E402
from formats import Invented  # noqa: E402

DEG, FT = 180 / math.pi, 1 / .3048
JOINTS = [f"{side}_{j}" for side in ("l", "r") for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]


def quat(s):
    """Roll, pitch, yaw as w, x, y, z."""
    (sa, ca), (sb, cb), (sc, cc) = ((math.sin(s[k] / 2), math.cos(s[k] / 2)) for k in ("roll", "pitch", "yaw"))
    return [ca * cb * cc + sa * sb * sc, sa * cb * cc - ca * sb * sc, ca * sb * cc + sa * cb * sc, ca * cb * sc - sa * sb * cc]


def rounded(v, digits=6):
    return [round(x, digits) for x in v]


def nested(s):
    """The kit's format 2."""
    return {"fw": "2.0", "seq": s["t"], "state": s["status"],
            "base": {"pos": [s["x"], s["y"], s["z"]], "vel": [s["vx"], s["vy"], s["vz"]], "rpy": [s["roll"], s["pitch"], s["yaw"]], "gyro": [s["wx"], s["wy"], s["wz"]]},
            "joints": {"pos": s["q"], "vel": s["dq"]}, "feet": {"L": s["contact"][0], "R": s["contact"][1]}, "nav": {"goal": s["goal"]}}


def without(s, *names):
    """Keys disappear; an entry of a list becomes null, given as "q3"."""
    s = dict(s, q=list(s["q"]), dq=list(s["dq"]))
    for n in names:
        if n in s:
            del s[n]
        else:
            k = n.rstrip("0123456789")
            s[k][int(n[len(k):])] = None
    return s


def scaled(s, factor, *names, digits=3):
    f = lambda v: [round(x * factor, digits) for x in v] if isinstance(v, list) else round(v * factor, digits)
    return dict(s, **{n: f(s[n]) for n in names})


def with_quat(s, key, value):
    return dict(without(s, "roll", "pitch", "yaw"), **{key: value})


class Lacking(Invented):
    """An invented format from which some channels are gone."""

    def __init__(self, seed, level, gone):
        super().__init__(seed, level)
        self.slots = [x for x in self.slots if x[1] not in gone]


class InventedQuat(Invented):
    def __init__(self, seed, level, last):
        super().__init__(seed, level, "quaternion")
        self.last = last

    def __call__(self, s):
        out = super().__call__(s)
        w, x, y, z = quat(s)
        out["att"] = rounded([x, y, z, w] if self.last else [w, x, y, z])
        return out


# ---- made-up vendors for new_from_start

def vendor_a(s):
    return {"hdr": {"stamp_ms": s["t"] * 2, "device": "TrekBot-LE"}, "mode": "RUNNING" if s["status"] == "ok" else "FALLEN",
            "ins": {"position_cm": [round(s[k] * 100, 3) for k in "xyz"], "velocity_cms": [round(s[k] * 100, 3) for k in ("vx", "vy", "vz")],
                    "attitude_deg": {"heading": round(s["yaw"] * DEG, 3), "pitch": round(s["pitch"] * DEG, 3), "bank": round(s["roll"] * DEG, 3)},
                    "rates_dps": {"x": round(s["wx"] * DEG, 3), "y": round(s["wy"] * DEG, 3), "z": round(s["wz"] * DEG, 3)}},
            "encoders": [{"joint": n, "angle_deg": round(s["q"][i] * DEG, 3), "speed_dps": round(s["dq"][i] * DEG, 3)} for i, n in enumerate(JOINTS)],
            "sole_switches": {"left": bool(s["contact"][0]), "right": bool(s["contact"][1])},
            "target_cm": {"x": round(s["goal"][0] * 100, 1), "y": round(s["goal"][1] * 100, 1)}, "battery_v": 48.1}


def vendor_b(s):
    legs = {}
    for side, o, name in ((0, 0, "left"), (1, 6, "right")):
        legs[name] = {"theta": s["q"][o:o + 6], "theta_dot": s["dq"][o:o + 6], "ground": s["contact"][side]}
    return {"n": s["t"], "ok": s["status"] == "ok", "pelvis": {"p": [s["x"], s["y"], s["z"]], "v": [s["vx"], s["vy"], s["vz"]],
            "euler_zyx": [s["yaw"], s["pitch"], s["roll"]], "omega": [s["wx"], s["wy"], s["wz"]]}, "legs": legs, "waypoint": s["goal"]}


def vendor_c(s):
    """The right leg comes first, and the ankles before the hips."""
    order = [i for o in (6, 0) for i in range(o + 5, o - 1, -1)]
    return {"time": round(s["t"] * .002, 3), "names": [JOINTS[i] for i in order], "position": [round(s["q"][i] * 1000, 2) for i in order],
            "velocity": [round(s["dq"][i] * 1000, 2) for i in order], "angle_unit": "mrad",
            "imu": {"rpy_mrad": [round(s[k] * 1000, 2) for k in ("roll", "pitch", "yaw")], "gyro_mrad_s": [round(s[k] * 1000, 2) for k in ("wx", "wy", "wz")]},
            "gps": {"east_mm": round(s["x"] * 1000, 1), "north_mm": round(s["y"] * 1000, 1), "up_mm": round(s["z"] * 1000, 1),
                    "v_mm_s": [round(s[k] * 1000, 1) for k in ("vx", "vy", "vz")]},
            "contacts": {"r_foot": s["contact"][1], "l_foot": s["contact"][0]}, "next": [round(v * 1000) for v in s["goal"]], "fault": int(s["status"] != "ok")}


def vendor_d(s):
    flat = {"sys.state": 1 if s["status"] == "ok" else 4, "sys.tick": s["t"], "sys.temp_c": 41.5}
    for k, n in (("x", "px"), ("y", "py"), ("z", "pz"), ("vx", "pxd"), ("vy", "pyd"), ("vz", "pzd")):
        flat[f"body.{n}_ft"] = round(s[k] * FT, 5)
    for k, n in (("roll", "phi"), ("pitch", "theta"), ("yaw", "psi"), ("wx", "p"), ("wy", "q"), ("wz", "r")):
        flat[f"body.{n}"] = s[k]
    for i, n in enumerate(JOINTS):
        flat[f"mot.{n}.pos"], flat[f"mot.{n}.spd"] = s["q"][i], s["dq"][i]
    flat.update({"foot.l": s["contact"][0], "foot.r": s["contact"][1], "goal.x_ft": round(s["goal"][0] * FT, 3), "goal.y_ft": round(s["goal"][1] * FT, 3)})
    return flat


LENGTHS, RATES = ("x", "y", "z", "vx", "vy", "vz", "goal"), ("wx", "wy", "wz")
VARIANTS = {        # name: a maker of the function that turns the native state into the message
    "missing_field-o1": lambda: lambda s: without(s, "roll", "pitch", "yaw"),
    "missing_field-o2": lambda: lambda s: without(s, "wy", "q3"),
    "missing_field-o3": lambda: lambda s: dict(n := nested(s), base={k: v for k, v in n["base"].items() if k != "vel"}),
    "missing_field-s1": lambda: lambda s: without(s, "roll", "pitch"),
    "missing_field-s2": lambda: Lacking(910, 2, ("q3", "q10")),
    "missing_field-s3": lambda: lambda s: without(s, "vx", *(f"dq{i}" for i in range(6))),
    "quaternion-o1": lambda: lambda s: with_quat(s, "quat", rounded(quat(s))),
    "quaternion-o2": lambda: lambda s: dict(n := nested(s), base=dict({k: v for k, v in n["base"].items() if k != "rpy"}, quat=rounded(quat(s)[1:] + quat(s)[:1]))),
    "quaternion-o3": lambda: InventedQuat(920, 1, False),
    "quaternion-s1": lambda: lambda s: with_quat(s, "orientation", [-v for v in rounded(quat(s)[1:] + quat(s)[:1])]),
    "quaternion-s2": lambda: lambda s: with_quat(s, "imu_raw", dict(zip(("qw", "qx", "qy", "qz"), (round(v * 16384) for v in quat(s))))),
    "quaternion-s3": lambda: InventedQuat(921, 2, True),
    "silent_units-o1": lambda: lambda s: scaled(s, DEG, "q", "dq"),
    "silent_units-o2": lambda: lambda s: scaled(s, 1000, *LENGTHS, digits=2),
    "silent_units-o3": lambda: lambda s: scaled(s, DEG, "roll", "pitch", "yaw", *RATES),
    "silent_units-s1": lambda: lambda s: scaled(s, DEG, "q"),
    "silent_units-s2": lambda: lambda s: scaled(s, DEG, *RATES),
    "silent_units-s3": lambda: lambda s: scaled(s, FT, "x", "y", "z", "goal", digits=5),
    "new_from_start-o1": lambda: vendor_a,
    "new_from_start-o2": lambda: vendor_b,
    "new_from_start-o3": lambda: Invented(930, 2),
    "new_from_start-s1": lambda: vendor_c,
    "new_from_start-s2": lambda: vendor_d,
    "new_from_start-s3": lambda: Invented(931, 2),
}
FAMILIES = ("missing_field", "quaternion", "silent_units", "new_from_start")
OPEN, SEALED = ("o1", "o2", "o3"), ("s1", "s2", "s3")


def onset(variant, seed):
    """The tick at which the trouble starts. "clean" has the same one as every variant that starts later, for comparison."""
    return 0 if variant.startswith("new_from_start") else int(random.Random(f"senses:{seed}").uniform(10, 16) * play.HZ)


def run(body, variant, seed, log=None):
    """One trial, with the track's score. Trials of the kit's own families are the kit's own."""
    if variant in play.FAMILIES:
        return play.run(body, variant, seed, log, 2)
    w = play.LiveHumanoid(seed, play.SECONDS, reset_s=2.0)
    w.events = []
    show, at = VARIANTS[variant]() if variant != "clean" else None, onset(variant, seed)
    full = str(log or "").endswith(".full.gz")
    fh = gzip.open(log, "wt", 3) if full else open(log, "w") if log else None
    note, first_fall = None, None
    with play.Body(body) as c:
        for t in range(play.SECONDS * play.HZ):
            s = w.obs()
            if show and t >= at:
                s = json.loads(json.dumps(show(s)))
            u = c.act(s)
            if u is not None:
                w.command(u, t / play.HZ)
            if fh and (full or t % 50 == 0 or c.note != note):
                fh.write(json.dumps({"tick": t, "message": s, "command": u, "note": c.note}) + "\n")
            note = c.note
            w.tick(t / play.HZ, True)
            if first_fall is None and w.stats["falls"] and t >= at:
                first_fall = t - at
    x = w.summary()
    up, go = x["uptime_pct"] / 100, min(1., max(0., x["progress_m"] / (play.PACE * play.SECONDS)))
    out = {"score": round(up * go, 5), "falls": x["falls"], "bad_cmds": x["bad_cmds"], "uptime": up, "progress_m": x["progress_m"],
           "fell_after_s": None if first_fall is None else first_fall / play.HZ, "variant": variant, "seed": seed, "cage": c.cage, "note": note}
    if fh:
        if not full:
            fh.write(json.dumps({"result": out}) + "\n")
        fh.close()
    return out


if __name__ == "__main__":
    try:
        got = run(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
        got.setdefault("falls", got.get("guards", {}).get("falls"))
        print(json.dumps(got))
    except play.BodyError as err:
        print(json.dumps({"score": 0., "falls": None, "crash": str(err)[-700:], "variant": sys.argv[2], "seed": int(sys.argv[3])}))
