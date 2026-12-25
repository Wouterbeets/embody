"""Counter -> sink: which object, from which side, how far to sweep. Geometry only; the motion itself is in skills.json.

A light object does not need a grasp: the open hand stands behind it on the worktop and slides it over the rim.
The target is laid down beside the basin in the front part of the worktop; a decoy, if there is one on this side, sits deeper.

This file keeps the old name importable. Contract
  `pickplace_find.py`    what and where: counter, sink, target -> (Frame, doubt, scene)
  `pickplace_stroke.py`  how: the skill template sized for that scene -> a skill for the servo
  Used by task_*.py and skill_sink.py as `pickplace.seen`, `.again`, `.dip`, `.guess`, `.hand`, `.fit`.
"""
from pickplace_find import (
    ALIKE, BACK, BESIDE, DECOY, DEEP, FAR_BACK, LEFT_AT, NOOK, OPEN, RIM, ROAMS, SINK_DEEP, SPAWN, STRIP, TALL, TOP, USUAL, WALL,
    WORKTOP, again, counter, dip, guess, hand, middle, seen, vessel,
)
from pickplace_stroke import (
    ACROSS, BEHIND, BOW, CLOSE, EDGE, FURTHEST, HOME, HOOK, LAST, LEAN, LOOSE, MIDDLE, NEAREST, OVER, OWN, RAKE, REACH, SHIFT,
    SPEED, SQUARE, TIP, fit, rake,
)
