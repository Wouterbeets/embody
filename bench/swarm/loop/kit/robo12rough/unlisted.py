"""STOP if you build, tune or grow bodies for this track: don't read on, and don't quote this file in a card, a brief or a report.

These are the troubles that only exams draw. They answer one question, how a body does on a trouble that nobody described to
its builder, and they answer it only as long as builders don't know them. Judges and keepers of the kit may read on.




















"""
import math

WIND = 25., 45.             # N
CABLE = 10., 20.            # Nm
TOE = .07, .11              # m of the sole's 0.23
KINDS = "wind", "caught_cable", "broken_toe"      # redrawn once: the first three had been described, repaired and published in the project


def plan(r, at, never):
    """One of the three, each a line of physics from a robot's life."""
    return r.choice((
        # a steady wind from one side of the world, whichever way the robot walks
        dict(t=at, kind="wind", n=r.uniform(*WIND), angle=r.uniform(-math.pi, math.pi), heal_t=never),
        # a cable is caught in one hip or knee and pulls on it all the time
        dict(t=at, kind="caught_cable", joint=r.choice((2, 3, 8, 9)), nm=r.choice((-1, 1)) * r.uniform(*CABLE), heal_t=never),
        # the front of one sole has broken off: that foot carries only up to here
        dict(t=at, kind="broken_toe", foot=r.choice((0, 1)), lost=r.uniform(*TOE), heal_t=never),
    ))


def apply(world, on):
    """on: the active troubles by kind. Called whenever one begins, after the listed ones, and again after each fall."""
    force = world.data.qfrc_applied             # standing up again clears it
    if a := on.get("wind"):
        force[0], force[1] = a["n"] * math.cos(a["angle"]), a["n"] * math.sin(a["angle"])
    if a := on.get("caught_cable"):
        force[6 + a["joint"]] = a["nm"]
    if (a := on.get("broken_toe")) and not world.unlisted:
        world.unlisted, foot = True, (world.l_foot, world.r_foot)[a["foot"]]        # once: the model remembers it
        world.model.geom_size[foot, 0] -= a["lost"] / 2
        world.model.geom_pos[foot, 0] -= a["lost"] / 2


def tell(world, message):
    """None of the three touches what the body is told."""
