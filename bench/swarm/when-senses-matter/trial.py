"""One visit to a pocket, and one place with a memory of earlier visits."""
import numpy as np

from body import Body
from pocket import D, W, Pocket

LIMIT = 30.                     # seconds; the score is the time, so any shorter limit can be read off afterwards
HALF = np.array([.15, .08])     # half the pocket: how wide the told region is when everything is hidden
ROOM = np.array([.12, .055])    # the part lies within this much of the middle
MID = np.array([0., .085])
HABIT = .012                    # in one place, the part comes back to within about this (sd, each way)


def scene(place, visit):
    """Where the part is, on this visit to this place. The same for every arm."""
    home = MID + np.random.default_rng([place, 7]).uniform(-1, 1, 2) * (ROOM - .01)
    rng = np.random.default_rng([place, 8, visit])
    part = np.clip(home + rng.normal(0, HABIT, 2), MID - ROOM, MID + ROOM)
    return part, rng.uniform(-1, 1, 2)


def visit(place, n, hidden, rough, touch, note=None, trace=False, **kw):
    part, u = scene(place, n)
    told = (*(part + u * hidden * HALF), *(hidden * HALF))
    world = Pocket(part, rough, touch, seed=place * 100 + n)
    body = Body(told, note, "touch" if touch else "joints", rough, **kw)
    life = body.live(rough)
    act = next(life)
    done = None
    while world.t < LIMIT:
        world.step(*act)
        try:
            act = life.send(world.obs())
        except StopIteration:
            done = world.t if world.out() else None
            break
    out = dict(time=done, moves=len([m for m in body.log if m[0] != "held"]), sweeps=sum(m[0] == "sweep" for m in body.log),
               found=[float(v) for v in body.found] if done and body.found else None)
    if trace:
        out.update(log=body.log, part=part.round(3).tolist(), end=world.part().round(3).tolist())
    return out


def write_note(seen):
    """What a body may write down about a place: where its own hand closed on the part."""
    if not seen:
        return None
    seen = np.array(seen)
    spread = max(.018, float(np.sqrt(((seen - seen.mean(0))**2).mean())))
    return float(seen[:, 0].mean()), float(seen[:, 1].mean()), spread * (1 + 1 / len(seen))**.5
