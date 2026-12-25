"""The director: turns a list of steps into one job at a time for the rungs below, and does the handing over between them.

A plan arrives as an event, {"name": "story.plan", "payload": {"steps": [{"do": "OpenDrawer", "at": [x, y, yaw]}, {"do": "Shoot", "n": 5, ...}]}}.
What happened to each step goes back as events, which is all the planner ever sees.

Each kitchen skill was learned in a kitchen that was loaded for it, with the robot already lying in front of the right fixture. The lessons
below are what it takes to use it in a house instead. Each can be switched off (lessons.json) to measure what it is worth.
  go        walk to where the job is done first, and tell the skill where it stands
  withdraw  when a job is done, take the hand back the way it came before leaving
  back      step straight back from the furniture, arms in, before turning to go anywhere: turning against a counter hooks an arm on it
  remember  the drawer it has just pulled open is where the hand let go of it: no need to look for it among the others,
            and after a push that fell short it is where the hand got to
  map       keep the map of what is in the way from one job to the next
  later     a step that will not work is left for the end, then tried once more
"""
import json
import math
from pathlib import Path

from bus import NavGoal

LESSONS = Path(__file__).with_name("lessons.json")
HOLD = 501                      # valid true ticks in a row that count as done, one more than the referee asks for
BUDGET = 45000                  # ticks a step may take (90 s): rather move on and come back than be stuck on one job
STUCK = 3                       # blocked walks to one place before starting the job from wherever we are
ROOM, LEAVE = .45, 3000         # m to step back from where a job is done, and ticks to try
PULL = (.25, .36)               # m an open drawer's handle stands out, at least and at most
AWAY = .15                      # m further back from the fixture after each blocked walk


class Director:
    def __init__(self, ctx):
        self.ctx = ctx
        self.on = json.loads(LESSONS.read_text()) if LESSONS.exists() else {}
        self.steps, self.step, self.mode, self.turn = [], None, "idle", 0
        self.t = self.held = self.stuck = 0
        self.hand, self.pulled = False, None        # a hand is out; the drawer we pulled last
        self.pushed = 0.                            # m the hand has pushed the drawer in, this try
        self.events, self.tick = [], 0
        self.last = self.out = None                 # the job whose furniture we may still be standing against
        self.said = []                              # the same, spoken aloud: goes out with the next command
        self.goal_id, self.over = None, False       # over: a story was told and nothing of it is left to do

    def lesson(self, name):
        return bool(self.on.get(name))

    def hear(self, event):
        if event["name"] == "story.plan":
            self.steps = [dict(s) for s in event["payload"]["steps"]]
            self.over = False
            if event["payload"].get("now") or self.step is None:
                self._next(None)

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def _say(self, name, **k):
        self.events.append({"name": name, "payload": {"tick": self.tick, **k}})
        self.said.append({"what": name, "tick": self.tick, **k})

    def _mode(self, mode):
        self.mode, self.turn, self.held, self.hand = mode, self.turn + 1, 0, False

    def _next(self, outcome):
        s = self.step
        if s and outcome:
            again = outcome == "failed" and self.lesson("later") and not s.get("again") and bool(self.steps)
            self._say("story.step", do=s["do"], outcome="later" if again else outcome, took_s=round(self.t * .002, 1))
            if again:
                self.steps.append({**s, "again": True})
        self.last = s if s and s.get("at") and s["do"] != "Shoot" else self.last if not outcome else None
        self.step, self.t, self.stuck = self.steps.pop(0) if self.steps else None, 0, 0
        if self.step is None:
            if s:
                self._say("story.end")
                self.over = True
            return self._mode("idle")
        self._mode("leave" if self.last and self.lesson("back") else self._way())
        self._say("story.start", do=self.step["do"])

    def _way(self):
        return "go" if self.lesson("go") and self.step.get("at") and self.step["do"] != "Shoot" else "do"

    def lead(self, state):
        """Before anything else in the tick: move the story on, and write the job of the moment into the state."""
        self.tick, s = state.get("tick", 0), self.step
        valid = bool(state["body"].get("valid", True))
        if s is not None:
            self.t += 1
            made = state.get("ball", {}).get("made", 0)
            if s["do"] == "Shoot":
                s.setdefault("base", made)
                true = made - s["base"] >= s.get("n", 1)
                self.held = HOLD if true else 0
            elif s["do"] == "Wait":                     # stand still until that second on the story's clock
                self.held = HOLD if self.mode == "do" and self.tick >= s.get("until", 0) * 500 else 0
            else:
                true = bool(state.get("jobs", {}).get(s["do"])) and valid
                self.held = self.held + 1 if true and self.mode == "do" else 0
            task = self.ctx.task
            if task.acting:
                if s["do"] == "OpenDrawer":             # the handle now: where it was, moved out as far as the hand has pulled it
                    f = task.frame
                    self.pulled = f.turn_out(0., max(-PULL[1], min(-PULL[0], task.servo.meas[1]))), f
                if s["do"] == "CloseDrawer":
                    self.pushed = max(self.pushed, task.servo.meas[1])
                self.hand = True                        # a hand is out there, also after the skill has called it done
            elif task.leaving or state["body"]["fallen"]:
                self.hand = False
            if self.pushed and not task.acting:         # a push that fell short left the drawer where the hand got to: push on from there
                if s["do"] == "CloseDrawer" and task.fixed and self.lesson("remember"):
                    f = task.fixed
                    dx, dy = f.turn_out(0., self.pushed)
                    task.fixed = type(f)(f.x + dx, f.y + dy, f.z, f.yaw)
                    task.born["fixed"] = [f.x + dx, f.y + dy, f.z, f.yaw]
                self.pushed = 0.
            if self.mode == "clear":
                if task.leaving is None or state["body"]["fallen"]:
                    self._next("done")
            elif self.held >= HOLD:
                if self.lesson("withdraw") and self.hand and not state["body"]["fallen"]:
                    task.leaving, task.toppling, self.mode, self.hand = "due", False, "clear", False
                else:
                    self._next("done")
            elif s["do"] != "Wait" and (self.t > BUDGET and not task.acting or self.t > 1.5 * BUDGET):      # not in the middle of a try
                self._next("failed")
            elif self.mode == "leave":
                if self._backed(state) or self.t > LEAVE:
                    self.last = None
                    self._mode(self._way())
            elif self.mode == "go" and self.ctx.bus.aligned and self.goal_id == getattr(self.ctx.bus.goal, "goal_id", None):
                self._mode("do")
        s = self.step
        ep = 1000 + self.turn
        name = "Wait" if s is None else "Go" if self.mode in ("go", "leave") else s["do"]
        state["ep"] = ep
        state["task"] = {"name": name, "idx": 0, "lang": (s or {}).get("lang", ""), "done": [], "score": 0, "total": 1,
                         "success": self.mode == "do" and bool(state.get("jobs", {}).get(name))}
        if self.mode == "do" and self.lesson("go") and s.get("at") and name != "Shoot" and (self.ctx.task.born or {}).get("ep") != ep:
            self.ctx.task.born = {"ep": ep, "task": name, "spawn": list(s["at"])}      # as if laid down here: what the skill knows about its place
            if name == "CloseDrawer" and self.pulled and self.lesson("remember"):
                (dx, dy), f = self.pulled
                self.ctx.task.born.update(fixed=[f.x + dx, f.y + dy, f.z, f.yaw], tried=0)

    def _backed(self, state):
        """How far behind the place of the last job are we? Far enough to turn round, or arrived there."""
        x, y, yaw = self.last["at"]
        px, py = state["body"]["pelvis_pos"][:2]
        c, s = math.cos(yaw), math.sin(yaw)
        deep = (px - x) * c + (py - y) * s
        if self.goal_id != f"leave/{self.turn}":        # straight back from wherever along the counter we are
            self.goal_id, side = f"leave/{self.turn}", (py - y) * c - (px - x) * s
            self.out = NavGoal(self.goal_id, round(x - ROOM * c - side * s, 3), round(y - ROOM * s + side * c, 3), yaw, .10, .20, "stance")
        return deep < .15 - ROOM

    def observe(self, state):
        if self.mode == "leave" and self.goal_id == f"leave/{self.turn}":
            return self.ctx.bus.publish(self.out)
        if self.mode != "go":
            return
        bus = self.ctx.bus
        x, y, yaw = self.step["at"]
        if bus.blocked:
            self.stuck += 1
            self._say("story.blocked", do=self.step["do"], times=self.stuck)
            if self.stuck >= STUCK:
                return self._mode("do")
        back = AWAY * self.stuck
        self.goal_id = f"go/{self.turn}/{self.stuck}"
        bus.publish(NavGoal(self.goal_id, round(x - back * math.cos(yaw), 3), round(y - back * math.sin(yaw), 3), yaw, .10, .12, "look"))
