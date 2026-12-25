"""Task rung: SEARCH -> TRIANGULATE -> APPROACH -> ACT -> JUDGE over the skills in skills.json.

Perception goes through ctx.eye. Without it (or before it has seen anything) the anchor comes from the spawn
prior: the robot is laid down facing its fixture, so the fixture is straight ahead of where the feet were, its
front is where the forward ray says, and the height is a guess the hand then corrects by touch or a rescan.
Every skill is a bet, so embody trust ranks strategies; a fall or a jam settles it as a miss at once.

This file only assembles the class `TaskRung` that `motor.py` loads, and keeps every name it had importable.
Contract
  Inputs   ctx (bus.py): eye, obstacles, balance, plant, senses, loop, bus; the state dict once per tick.
  Outputs  navigation goals on ctx.bus; proposals {skill id: bet} or {"withdraw": bet}; derived.task_jam, task_held, task_clear.
  Hooks    observe, propose, on_result, reset, snapshot, restore, hear, pop_events: called by `motor.py`.
Where things are
  phases up to the stance  task_approach.py       which skill               task_choice.py
  anchor from the eye      task_sight.py          anchor without it         task_prior.py
  the attempt itself       task_act.py            watch over it, per tick   task_tick.py
  after a miss             task_verdict.py        state and restarts        task_memory.py
  per kitchen skill        skill_*.py             table of skills, anchors  task_book.py
"""
from __future__ import annotations

from manip import ManipServo
from skill_cabinet import Cabinet, HANDLE, OWN, PAIR, SINGLE, WIDEST
from skill_drawer import BUDGED, CLEAR, Drawer, OUT
from skill_microwave_door import MicrowaveDoor, STANDIN, SWUNG
from skill_sink import DIP, SWEEP, SinkSweep
from task_act import Act, FREEZE, REACHING
from task_approach import Approach, LOOK_TICKS, ROOM, VIEW_SLACK
from task_book import ANCHORS, KEYS, SKILLS, VERBS, check, load
from task_choice import Choice
from task_memory import FAULTS, LIE_BACK, Memory
from task_prior import Prior
from task_shared import FARTHEST, HINGED, HOLD, LEAN_BACK, LOOKS, MAX_DOUBT, NEAREST, OVERHEAD, SETTLE, TIPPING, TURNS, VOID
from task_sight import ASKEW, RIVAL, Sight
from task_tick import SAVED, STALLED, TWIST, Tick
from task_verdict import BESIDE, Verdict


class TaskRung(Memory, Tick, Verdict, Prior, Sight, Approach, Choice, Act, Drawer, Cabinet, MicrowaveDoor, SinkSweep):
    """The rung that `motor.py` runs. Its methods live in the modules named in the bases; all share one `self`."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.pool = load()
        self.servo = ManipServo(ctx.robot)
        self.events = []
        self.born = None                    # {"ep", "task", "spawn"}: where this scene laid us down, kept across installs
        self.out = None                     # how a hand was reaching when the process before this one was replaced
        self.reset("episode")
