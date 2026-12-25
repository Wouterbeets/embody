"""STOP if you build, tune or grow bodies for this track: don't read on, and don't quote this file in a card, a brief or a report.

These are the troubles that only exams draw. They answer one question, how a body does on a trouble that nobody described to
its builder, and they answer it only as long as builders don't know them. Judges and keepers of the kit may read on.




















"""
import math

KINDS = "zero_shift", "low_battery", "worn_sole"


def plan(r, at, never):
    """One of the three, each a line of physics from a robot's life."""
    return r.choice((
        # a knock has shifted the zero of one joint's encoder: the body is told an angle that is off by a constant
        dict(t=at, kind="zero_shift", joint=r.choice((2, 3, 4, 8, 9, 10)), rad=r.choice((-1, 1)) * r.uniform(.05, .10), heal_t=never),
        # the battery runs down: every motor loses part of its torque
        dict(t=at, kind="low_battery", gain=r.uniform(.70, .85), heal_t=never),
        # the sole of one foot has worn smooth, the other still grips
        dict(t=at, kind="worn_sole", foot=r.choice((0, 1)), fric=r.uniform(.3, .5), heal_t=never),
    ))


def apply(world, on):
    """on: the active troubles by kind. Called whenever one begins, after the listed ones have set gains and friction."""
    m = world.model
    if a := on.get("low_battery"):
        world.gains = [g * a["gain"] for g in world.gains]
    if a := on.get("worn_sole"):            # a contact takes the larger friction of its two sides, so the floor's must go too
        feet = world.l_foot, world.r_foot
        m.geom_friction[[world.floor_id, feet[a["foot"]]], 0] = a["fric"]
        m.geom_friction[feet[1 - a["foot"]], 0] = world.base_fric
    world.unlisted = on.get("zero_shift")


def tell(world, message):
    """Changes what the body is told, in all three telemetry formats."""
    if not world.unlisted:
        return
    j, rad = world.unlisted["joint"], world.unlisted["rad"]
    joints = message["q"] if world.schema == 1 else message["joints"]["pos"] if world.schema == 2 else list(message["joints"].values())[j]
    key, by, digits = ("pos_deg", math.degrees(rad), 3) if world.schema == 3 else (j, rad, 5)
    joints[key] = round(joints[key] + by, digits)
