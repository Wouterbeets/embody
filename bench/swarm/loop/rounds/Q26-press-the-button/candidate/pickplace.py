"""Counter -> sink: which object, from which side, how far to sweep. Geometry only; the motion itself is in skills.json.

A light object does not need a grasp: the open hand stands behind it on the worktop and slides it over the rim.
The target is laid down beside the basin in the front part of the worktop; a decoy, if there is one on this side, sits deeper.
"""
import math
import statistics

from robot_core import Frame

BESIDE = (0.20, 1.05)       # metres from the sink centre, along the counter
WORKTOP = (0.80, 1.20)      # heights an object standing on a worktop is seen at
OVER = 0.13                 # the hand stops this far from the sink centre: past the rim of any basin
BEHIND = 0.10               # the hand comes down this far on the far side of the object
SPEED = 0.22                # m/s along the worktop
EDGE, REACH = 0.24, 0.42    # pelvis to counter front, pelvis to object
FURTHEST = 0.82             # pelvis to where the fingertips are sent, at most
BOW = 0.12                  # trunk pitch at the hips (rad): the waist alone ends 7 cm short
LAST = 0.47                 # deeper than this the hand gets there only with a tilted trunk and
LOOSE = (1, 1, 1, .04, .04, .04)    # a free wrist: its place matters, its angle hardly
CLOSE, LEAN = 0.17, 0.035   # the same for things at the back, and how far the weight shifts forward (m)
NEAREST = 0.13              # pelvis to counter front for the longest reach there is
RAKE = 0.52                 # deeper still it is against the wall and no hand gets behind it, but the fingertips can press on it and drag it nearer
USUAL, DEEP = 0.22, (0.06, 0.38)    # object behind the counter front: usual, possible
ALIKE = 0.06                # depths this close (m) count as the same: one eye cannot tell them apart
DECOY = 0.39                # the target stands within 0.4 of the counter front, the decoy behind that
STRIP = 0.62                # far end of the strip beside the sink that a target can stand on
SPAWN = 0.46                # counter front ahead of the standing spawn, when that faces the sink
MIDDLE = 0.32               # how far behind the counter front the object should be when it reaches the basin
TALL = 0.03                 # centre of an object above the sink rim, at most
TIP = 0.12                  # with things at the back the fingertips are sent this far past the middle: a stretched arm ends 5 to 7 cm short
BACK, WALL = 0.43, 0.56     # where to aim for things at the back of the worktop: at least, at most
RIM = 0.08                  # what stands on the worktop is seen no further than this below the sink rim: deeper down it lies in the basin
SHIFT = -0.02               # the pelvis stands this far toward the sink from the middle of the stroke. Further that way the elbow lies down on the worktop and the hand lands on the thing
FAR_BACK = 0.20             # after misses, a thing seen deeper than this may stand at the back: far things read up to 20 cm short
OWN, ACROSS = 0.10, 0.20    # the hook stroke for things at the back starts before the hand's own shoulder, where it reaches furthest, and ends across the body
HOOK, HOME = 0.5, 0.2       # its fingers lead by this angle (rad), else things slip off the tips toward the wall; it comes this much to the front per metre
SQUARE = 1.0                # share of the stroke's slant the hand turns with, so that its flat faces the way it goes: else round things roll back along it to the wrist, which rides over them
NOOK = (0.34, 0.30)         # beside the sink centre and behind the counter front: beyond a long thing that tipped over the rim. It leans on the basin wall, its top 5 cm above the worktop and its middle short of where it counts
TOP = 0.94                  # where fingertips meet a usual worktop, when no sweep has felt it yet
OPEN = {"pan", "pot", "saucepan", "bowl", "wok", "skillet"}      # named so in the task's text
LEFT_AT, ROAMS = 0.55, 0.80  # a thing the last stroke pushed along but not in stands this close to the sink centre; an open vessel, hooked from inside, may have gone further
SINK_DEEP = 0.34            # sink centre behind the counter front, when the front itself was not measured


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


def rake(skill, scene, s):
    """Fingertips down on a thing against the wall, just behind its top, then straight back under pressure: it rolls 3 to 5 cm off the wall,
    and from there the next stroke gets behind it. All the reach there is: knees straight, trunk turned, not bent so far that the shoulder
    lies down on the worktop. While dragging the trunk keeps its posture, for a trunk on its way back lifts the hand."""
    return dict(skill, stance=[-s * 0.06, round(-scene["edge"] - NEAREST, 3), 0.0], steps=[
        {"park": "lift", "hand": "flat", "bow": 0.3, "tall": 0.4, "tilt": 0.2, "twist": 1.35, "elbow": 1.4, "t": 2.0},   # posture first, the arm goes out over a trunk at rest
        {"to": [0, -0.12, 0.2], "o": [0, 0.4, 0], "t": 1.8, "tool": "middle", "need": 0.03, "waist": 0.5, "w": LOOSE},
        {"to": [0, 0.115, 0.1], "t": 1.2, "need": 0.02, "wait": 1.0, "lean": [0, 0.045]},
        {"probe": [0, 0, -0.16], "v": 0.08, "f": 9.0, "press": 0.10},
        {"by": [0, -0.16, 0], "t": 2.0, "wait": 0.3, "need": 0.04, "stay": 1},
        {"by": [0, 0, 0.16], "t": 0.7}, {"by": [0, -0.15, 0.08], "t": 0.9}, {"hold": 0.3}])


def fit(skill, scene):
    """The template with its stance and its `sweep` steps sized for this counter."""
    s = 1 if skill["side"] == "r" else -1
    if scene.get("dip"):
        return skill
    if scene["edge"] > RAKE:
        return rake(skill, scene, s)
    back = skill.get("behind", BEHIND)
    far = max(0.10, abs(scene["gap"]) - OVER)                   # hand travel beyond the object
    mid = (back - far) / 2
    x, travel = mid - SHIFT, back + far
    stand = EDGE
    if scene["edge"] > DEEP[1]:                                 # at arm's length the hand covers less: push it part of the way, the next try goes on from there
        stand, near = CLOSE, min(back, BEHIND)                  # every centimetre counts: closer to the counter, down right behind the object, the torso helps
        steps, tip = [], min(TIP, FURTHEST - stand - scene["edge"])
        for step in skill["steps"]:
            if "to" in step:                                    # first high in front of the place, then down past it
                step = dict(step, to=[s * near, step["to"][1] if step["to"][1] < 0 else tip, step["to"][2]])
            if "o" in step:
                step = dict(step, o=[s * HOOK, *step["o"][1:]], waist=0.5, lean=[0, LEAN])
                if scene["edge"] > LAST:
                    step.update(w=LOOSE, bow=BOW)
            steps.append(step)
        skill = dict(skill, steps=steps)
        x, travel = near - OWN, min(near + far, OWN + ACROSS)
    slant = math.atan2(max(0.0, MIDDLE - scene["edge"]), travel) * SQUARE if scene["edge"] <= DEEP[1] else 0.0
    out = dict(skill, stance=[round(s * x, 3), round(min(-REACH, -scene["edge"] - stand), 3), 0.0], steps=[])
    for step in skill["steps"]:
        if "o" in step and slant:
            step = dict(step, o=[round(step["o"][0] - s * slant, 3), *step["o"][1:]])
        if "sweep" in step:
            step = {k: v for k, v in step.items() if k != "sweep"}
            length = travel
            inward = -HOME * length if scene["edge"] > DEEP[1] else max(0.0, MIDDLE - scene["edge"])       # a strip of worktop runs in front of the basin: slanting misses it
            step.update(by=[-s * round(length, 3), round(inward, 3), 0], t=round(length / SPEED, 2))
        out["steps"].append(step)
    return out
