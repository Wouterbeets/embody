"""Counter -> sink, the moving half: a skill template sized for the scene.

Contract
  Inputs   skill: a template of "PickPlaceCounterToSink" in skills.json; scene from `pickplace_find.py`.
  Outputs  fit(skill, scene): a copy with its stance (m, m, rad) and its `sweep` step turned into a `by` step (m, s). Templates with scene `dip` are returned
           as they are. An object deeper than DEEP[1] gets a longer reach, one deeper than RAKE the skill made by rake().
  When     On every tick of APPROACH (`task_approach.py`).
  Failure  none: it always returns a skill.
  Used by  `task_approach.py`; the result goes to the servo (`manip.py`) as any other skill.
  Numbers  m; BOW, HOOK rad; SPEED m/s; LOOSE six weights (position, rotation); HOME, SQUARE shares.
"""
import math

from pickplace_find import DEEP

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
MIDDLE = 0.32               # how far behind the counter front the object should be when it reaches the basin
TIP = 0.12                  # with things at the back the fingertips are sent this far past the middle: a stretched arm ends 5 to 7 cm short
SHIFT = -0.02               # the pelvis stands this far toward the sink from the middle of the stroke. Further that way the elbow lies down on the worktop and the hand lands on the thing
OWN, ACROSS = 0.10, 0.20    # the hook stroke for things at the back starts before the hand's own shoulder, where it reaches furthest, and ends across the body
HOOK, HOME = 0.5, 0.2       # its fingers lead by this angle (rad), else things slip off the tips toward the wall; it comes this much to the front per metre
SQUARE = 1.0                # share of the stroke's slant the hand turns with, so that its flat faces the way it goes: else round things roll back along it to the wrist, which rides over them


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
