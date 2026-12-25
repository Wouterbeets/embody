"""Counter -> sink, the looking half: where the sink and the counter front are, and which object is the target.

Contract
  Inputs   eye.find for "sink", "spout", "faucet", "object" (`eye_answers.py`); eye.front.fit (`eye_front.py`); spawn (x, y, heading); yaw we look along; tried: strokes
           so far; home: +1 right, -1 left, the side the target was laid down on; lang: the task's text.
  Outputs  seen, again, dip: (Frame at the target facing the counter, doubt in m, scene) or None. guess: the same without eyes, as offsets and scene.
           scene: gap (m, object minus sink centre, + right), edge (m behind the counter front), seen, and `dip` or `drag` for those strokes.
           hand(scene): "r" or "l", the object's side.
  When     On every tick of grounding, through `skill_sink.py`; guess through `task_prior.py`.
  Failure  None when no sink, no counter front or no object is seen.
  Used by  `pickplace_stroke.fit` takes the scene; `task_choice.py` takes hand(scene).
  Numbers  all in m unless noted; depths count from the counter front, sides from the sink centre.
"""
import math
import statistics

from robot_core import Frame

BESIDE = (0.20, 1.05)       # metres from the sink centre, along the counter
WORKTOP = (0.80, 1.20)      # heights an object standing on a worktop is seen at
SINK_DEEP = 0.34            # sink centre behind the counter front, when the front itself was not measured
SPAWN = 0.46                # counter front ahead of the standing spawn, when that faces the sink
USUAL, DEEP = 0.22, (0.06, 0.38)    # object behind the counter front: usual, possible
DECOY = 0.39                # the target stands within 0.4 of the counter front, the decoy behind that
STRIP = 0.62                # far end of the strip beside the sink that a target can stand on
BACK, WALL = 0.43, 0.56     # where to aim for things at the back of the worktop: at least, at most
FAR_BACK = 0.20             # after misses, a thing seen deeper than this may stand at the back: far things read up to 20 cm short
ALIKE = 0.06                # depths this close (m) count as the same: one eye cannot tell them apart
RIM = 0.08                  # what stands on the worktop is seen no further than this below the sink rim: deeper down it lies in the basin
TALL = 0.03                 # centre of an object above the sink rim, at most
TOP = 0.94                  # where fingertips meet a usual worktop, when no sweep has felt it yet
NOOK = (0.34, 0.30)         # beside the sink centre and behind the counter front: beyond a long thing that tipped over the rim. It leans on the basin wall, its top 5 cm above the worktop and its middle short of where it counts
LEFT_AT, ROAMS = 0.55, 0.80  # a thing the last stroke pushed along but not in stands this close to the sink centre; an open vessel, hooked from inside, may have gone further
OPEN = {"pan", "pot", "saucepan", "bowl", "wok", "skillet"}      # named so in the task's text


def middle(eye, yaw, near):
    """The sink centre (right, ahead, rim height): depth from the sink itself, side from the vote-weighted median of sink, spout and faucet."""
    ux, uy = math.cos(yaw), math.sin(yaw)
    parts = [t for c in ("sink", "spout", "faucet") for t in eye.find(c, votes=2.0) if math.dist((t["x"], t["y"]), near) < 1.6]
    if not parts:
        return None
    parts.sort(key=lambda t: t["x"] * uy - t["y"] * ux)
    half, run = sum(t["votes"] for t in parts) / 2, 0.0
    for t in parts:
        run += t["votes"]
        if run >= half:
            break
    basin = max((p for p in parts if p["cls"] == "sink"), key=lambda p: p["votes"], default=None)
    side = t["x"] * uy - t["y"] * ux
    return (side, None, WORKTOP[1]) if basin is None else (side, basin["x"] * ux + basin["y"] * uy, basin["z"])


def counter(eye, spawn, yaw):
    """-> (ux, uy: the way we look when facing the counter, sink (right, ahead, rim height), counter front ahead) or None."""
    sx, sy, facing = spawn
    wet = [t for c in ("sink", "faucet") for t in eye.find(c, votes=2.0) if math.dist((t["x"], t["y"]), (sx, sy)) < 1.6]
    nx, ny = (sum(t["votes"] * t[k] for t in wet) for k in ("nx", "ny"))
    if math.hypot(nx, ny) > 1.5:                            # they all look out over the counter front
        yaw = round(math.atan2(-ny, -nx) / (math.pi / 2)) * (math.pi / 2)
    ux, uy = math.cos(yaw), math.sin(yaw)
    sink = middle(eye, yaw, (sx, sy))
    if sink is None:
        return None
    fronts = []
    if sink[1] is not None:
        fronts.append(sink[1] - SINK_DEEP)
    if math.cos(yaw - facing) > 0.9:
        fronts.append(sx * ux + sy * uy + SPAWN)
    if fronts and getattr(eye, "front", None):
        d = fronts[-1]
        ring = eye.front.fit(ux, uy, near=(sink[0] * uy + d * ux, d * uy - sink[0] * ux), width=0.9)
        if ring and abs(ring[0] - d) < 0.2:                 # another wall of the room is not this counter
            fronts.append(ring[0])
    if not fronts:
        return None
    front = statistics.median(fronts)                       # each of the three is sometimes 15 cm wrong, rarely two
    return ux, uy, sink, front


def dip(eye, spawn, yaw, side, top=None):
    """After a sweep toward the sink from `side` (+1 right): the rim of the basin on that side -> like `seen`. The eye rarely makes out what leans there, so the hand goes by touch.
    top: worktop height the last sweep felt; the eye reads the rim up to 14 cm too high."""
    at = counter(eye, spawn, yaw)
    if at is None:
        return None
    ux, uy, sink, front = at
    r, d = sink[0] + side * NOOK[0], front + NOOK[1]
    return Frame.facing(r * uy + d * ux, d * uy - r * ux, top or min(sink[2], TOP), ux, uy), 0.02, {"gap": side * NOOK[0], "edge": NOOK[1], "seen": False, "dip": True}


def seen(eye, spawn, yaw, tried=0, side=0, near=LEFT_AT):
    """-> (Frame at the object facing the counter, doubt, scene) or None. scene: signed metres to the sink, counter front.
    side (+1 right, -1 left): only what stands close to the rim there, where the last stroke left it.
    After a miss the hand also goes to the back of the worktop, where a sweep that slipped past may have pushed the thing."""
    at = counter(eye, spawn, yaw)
    if at is None:
        return None
    ux, uy, sink, front = at
    best, deep = None, []
    for t in eye.find("object", votes=2.0):
        gap, edge = t["x"] * uy - t["y"] * ux - sink[0], t["x"] * ux + t["y"] * uy - front
        if not BESIDE[0] < abs(gap) < BESIDE[1] or not max(WORKTOP[0], sink[2] - RIM) < t["z"] < WORKTOP[1] or not -0.05 < edge < 0.65:
            continue
        if side and not 0.0 < side * gap < near:
            continue
        cost = 2.0 * max(0.0, edge - 0.25) + 0.5 * abs(abs(gap) - 0.6) + min(t["doubt"], 0.2)
        if edge > DECOY:
            aim = DEEP[1] if edge < BACK and tried % 2 else min(max(edge, BACK), WALL)      # just past the limit: the plain stroke still gets behind it, the long one passes over flat things
            deep.append((gap, t["z"], t["doubt"], aim, edge))
        elif best is None or cost < best[0]:
            best = cost, gap, edge, t
    if best:
        _, gap, edge, t = best
        z, doubt = t["z"], t["doubt"]
        if tried and tried % 2 == 0 and edge > FAR_BACK:    # every other retry: where it was seen comes first, a sweep may just have slipped over it
            edge = BACK
        else:
            edge = min(max(edge if tried else 0.8 * edge + 0.2 * USUAL, DEEP[0]), DEEP[1])     # one eye judges depth poorly at first; by a retry it has seen the thing from several sides
    elif deep and tried % 6:                                # the target is laid down nearer the front than the decoy: the shallowest first; at like depth the outermost, it may take the others along
        shallow = min(t[4] for t in deep) + ALIKE
        gap, z, doubt, edge, _ = sorted(deep, key=lambda t: (max(t[4], shallow), -abs(t[0])))[(tried - tried // 6 - 1) % len(deep)]
    elif deep:                                              # what we want is small and unseen: clear the strip in front
        gap, edge, z, doubt = math.copysign(STRIP, deep[0][0]), USUAL, deep[0][1], 0.2
    else:
        return None
    z = min(z, sink[2] + TALL)                              # the hand must reach the worktop, whatever the object seems to be
    r, d = sink[0] + gap, front + edge
    return Frame.facing(r * uy + d * ux, d * uy - r * ux, z, ux, uy), doubt, {"gap": round(gap, 3), "edge": round(edge, 3), "seen": bool(best)}


def vessel(lang):
    """Does the task's own text name something open and wide enough for fingertips to go down into?"""
    words = lang.lower().replace(".", " ").replace(",", " ").split("from the")[0].split()
    return bool(OPEN & set(words)) and "lid" not in words


def again(eye, spawn, yaw, tried, home, lang):
    """Where to go after a stroke that did not do it -> like `seen`, or None: no opinion. home (+1 right, -1 left): the side the target was laid down on.
    A thing pushed along but not in still stands on that side, near the rim; an open vessel is then dragged from the inside, for
    no hand gets behind it at the wall. Unseen, it is worth a look from there before anything on the other side is."""
    got = seen(eye, spawn, yaw, tried, home, ROAMS if vessel(lang) else LEFT_AT)
    if not vessel(lang):
        return got
    if got is None and tried % 3:
        at = counter(eye, spawn, yaw)
        if at is None:
            return None
        ux, uy, sink, front = at
        r, d = sink[0] + home * NOOK[0], front + BACK
        got = Frame.facing(r * uy + d * ux, d * uy - r * ux, sink[2], ux, uy), 0.2, {"gap": home * NOOK[0], "edge": BACK, "seen": False}
    return got and (*got[:2], {**got[2], "drag": True})


def guess(front, tries):
    """Nothing seen: the usual place, right and left of the sink in turn. Frame offsets (right, deep) and scene."""
    gap = STRIP if tries % 2 == 0 else -STRIP
    return (gap, USUAL), {"gap": gap, "edge": USUAL, "seen": False}


def hand(scene):
    """The hand must push toward the sink, so its side is the object's side."""
    return "r" if scene["gap"] > 0 else "l"
