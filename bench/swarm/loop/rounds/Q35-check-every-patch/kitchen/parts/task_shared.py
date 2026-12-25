"""Numbers that more than one part of the task rung reads.

Contract
  Inputs   none.   Outputs  constants only; nothing here changes while running.
  Units    m, rad and ticks (1 tick = 2 ms), as noted beside each number. Numbers that a single part reads live in that part.
  Used by  task_*.py and skill_*.py. LOOKS are poses (x right, y, yaw) in the fixture frame, y < 0 being before the front.
"""
from __future__ import annotations

import math

MAX_DOUBT = 0.045           # metres of position uncertainty we are willing to reach with
OVERHEAD = 1.25             # above this the head camera cannot see the anchor from the stance
LEAN_BACK = 1.10            # above this it sits at the top edge of the picture from a look's distance: lean back to see it
HOLD = 495                  # valid true ticks in a row before letting go (the world advances at 500)
SETTLE = 150                # ticks of quiet standing before a hand moves
TIPPING = (-0.04, 15)       # capture point this far (m) outside the feet for so many ticks: planted legs cannot save it, stepping can
NEAREST, FARTHEST = 0.2, 1.5  # furniture this far from the spawn is what the task is about; beyond is open floor
VOID = 0.2                  # sightings this close (m) to where the probes searched in vain go with it
HINGED = ("OpenMicrowave", "OpenCabinet")   # the first touch carries the handle away: the anchor from before it is kept, across installs too
LOOKS = ((0.0, -1.00, 0.0), (0.30, -0.98, 0.29), (-0.30, -0.98, -0.29))  # viewpoints relative to the anchor
TURNS = (0.0, math.pi / 2, -math.pi / 2, math.pi)     # some kitchens lay the robot down turned away from its fixture
