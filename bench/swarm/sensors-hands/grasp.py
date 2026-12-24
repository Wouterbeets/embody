"""Pick and place with a real grasp, for the K54 body: close until the cells feel the thing, hold it with bounded force, notice when it
slips or the hand is empty, lift it over the rim, let go in the basin.

    import grasp; grasp.install(self)          # in tasks.TaskRung.__init__, before reset(): the servo learns new verbs, the pool new skills
    s = (grasp if "grasp" in s else pickplace).fit(...)              # in tasks._ground, where the skill is sized for this counter

Mode (argument or $GRASP): "touch" (default) offers the grasp only while state["senses"]["tactile"] arrives; without that key the pool, and so
the body, is the champion's. "blind" offers the same motion and never reads a cell: fingers close with a fixed effort after a planned stroke
and only their joint angles say whether they hold something. "off" adds nothing.
"""
from __future__ import annotations

import math
import os

import manip
from manip import HAND, SIGN, ManipServo, mirrored
from robot_core import DT, clamp

# order of the 33 cells: thumb pad 4, tip 3, middle pad 4, tip 3, index pad 4, tip 3, palm 12
CELLS = {"thumb": range(0, 7), "middle": range(7, 14), "index": range(14, 21), "palm": range(21, 33)}
#               thumb0 thumb1 thumb2  mid0  mid1  idx0  idx1        closing angles of the left hand, the right one is the negative
WIDE = (0.0, -0.55, 0.0, 0.0, -0.10, 0.0, -0.10)
FIST = (0.0, 0.95, 1.45, -1.35, -1.6, -1.35, -1.6)
FINGER = {"thumb": (0, 1, 2), "middle": (3, 4), "index": (5, 6)}
KP, KD = 6.0, 0.25
CUP = (0.118, -0.050, 0.0)      # middle of what the closed hand holds, wrist frame of the left hand
EDGE_UP = 0.058                 # that point above the worktop when the hand's lower edge rests on it
LOW = {"apple", "sponge", "potato", "banana", "lemon", "lime", "orange", "peach", "tomato", "egg", "avocado", "kiwi", "onion", "garlic", "bread", "bagel", "croissant", "donut",
       "cheese", "steak", "fish", "chicken", "carrot", "cucumber", "eggplant", "corn", "squash", "mango", "pear", "bar", "chocolate"}      # taken from above

EFFORT = dict(start=0.25, blind=0.50, top=1.2)      # N m at a finger's first joint
PAST, TIE = 0.40, 2.0           # rad a finger may go on from where it met the thing; N m per rad that keep the two fingers side by side
CURL = 0.55                     # share of it at the second joint: the pad then pushes straight across
WANT, FIRM, MOST = 4.0, 9.0, 14.0   # N a finger should feel: at first, at most after slips, and what makes every finger ease off
ASIDE, GROPES = 0.050, 2        # m the hand moves over after closing on nothing, and how often
DEEPER, FURTHER = 2, 0.03       # how often, and by how much (m), the hand reaches further in when the palm did not feel the thing
TRIES = 2                       # grasps before the sweeps take over
NEAR, STAND = 0.38, 0.17        # m from the pelvis: the thing at least, the counter front at least. A curled hand reaches 8 cm less far than a flat one
RUN = 0.08                      # m/s the pads close at, picking from above
FEEL = 0.6                      # N on all cells together: something is there
manip.TOOLS["cup"] = CUP

# Picking from above: the hand dips by DIP, so that thumb and fingers stand equally high over the worktop, and both tips run along it.
DIP = 0.37                      # rad
THUMB, FINGERS, L1, L2 = (0.0645, 0.016), (0.119, -0.005), 0.046, 0.052        # joints in the plane they close in: (toward the tips, out of the palm); links, the second up to the pad
MID, DEEP = 0.084, 0.122        # where the tips meet: along the worktop from the wrist, and below it
APART, THROUGH = 0.072, -0.03   # each tip from there: open, and where it is sent when closed
manip.TOOLS["tips"] = (MID * math.cos(DIP) + DEEP * math.sin(DIP), MID * math.sin(DIP) - DEEP * math.cos(DIP), 0.0)


def _bend(base, x):
    """Angles of a two-link finger whose pad should be at `x` along the worktop: (first link from the hand's axis toward the palm's outside, inner bend, lead)."""
    c, s = math.cos(DIP), math.sin(DIP)
    a, n = x * c + DEEP * s - base[0], -x * s + DEEP * c - base[1]
    b = math.acos(clamp((a * a + n * n - L1 * L1 - L2 * L2) / (2 * L1 * L2), -1.0, 1.0))
    return math.atan2(n, a), b, math.atan2(L2 * math.sin(b), L1 + L2 * math.cos(b))


def pinch(w, thumb=None):
    """Closing angles (left hand) with every pad `w` metres from the middle; the thumb's may differ."""
    th, b, lead = _bend(THUMB, MID - (w if thumb is None else thumb))
    tf, d, lag = _bend(FINGERS, MID + w)
    f0, f1 = clamp(lag - tf, -1.5, 0.0), -d
    return (0.0, clamp(math.pi / 2 - th - lead, -0.70, 1.0), b, f0, f1, f0, f1)


# ------------------------------------------------------------------ the skills, right hand; frame: origin at the thing, on the worktop
def _skills():
    side = {"id": "grasp_side", "side": "r", "grasp": "side", "anchor": "object", "stance": [0, -0.42, 0], "want": 1.0, "h": 0.75, "steps": [
        {"park": "lift", "t": 0.9, "hand": "tucked"},
        {"to": [0.10, -0.06, 0.22], "o": [0.0, 0.0, 0.0], "t": 1.5, "tool": "cup", "need": 0.03, "waist": 0.06, "wide": 1},
        {"to": [0.10, 0.0, 0.12], "above": 1, "t": 1.0, "need": 0.02, "wait": 1.0},
        {"probe": [0, 0, -0.18], "v": 0.07, "f": 6.0, "lag": 0.05, "press": 0.0, "at": [0, 0, EDGE_UP]},
        {"by": [0, 0, 0.008], "t": 0.2, "wait": 0.1},
        {"by": [-0.18, 0, 0], "v": 0.10, "feel": FEEL, "plan": 0.115},
        {"grip": 1.2, "creep": [-0.02, 0, 0]},
        {"by": [0, 0, 0.13], "t": 0.9, "carry": 1},
        {"sweep": 1, "carry": 1, "need": 0.04},
        {"by": [0, 0, -0.06], "t": 0.4, "carry": 1, "wait": 0.2, "over": 1},
        {"hold": 0.35, "wide": 1},
        {"by": [0, 0, 0.20], "t": 0.7}, {"by": [0, -0.28, 0.06], "t": 0.9}, {"hold": 1.5, "wait": 8.0}]}
    top = {**side, "id": "grasp_top", "grasp": "top", "steps": [
        {"park": "lift", "t": 0.9, "hand": "tucked"},
        {"to": [0, -0.06, 0.20], "o": [0.0, DIP, -1.57], "t": 1.5, "tool": "tips", "need": 0.03, "waist": 0.06, "pinch": APART},
        {"to": [0, 0.0, 0.10], "above": 1, "t": 1.0, "need": 0.015, "wait": 1.0},
        {"by": [0, 0, -0.20], "v": 0.08, "feel": 99.0, "f": 5.0},
        {"grip": 1.6, "creep": [0, 0, -0.012], "pinch": THROUGH}] + side["steps"][7:]}
    return [side, mirrored(side), top, mirrored(top)]


def fit(skill, scene, lang=""):
    s = 1 if skill["side"] == "r" else -1
    far = max(0.05, abs(scene["gap"]) - 0.12)
    deep = 0.33 - scene["edge"]
    out = dict(skill, stance=[round(s * (0.02 - 0.5 * far), 3), round(-max(NEAR, scene["edge"] + STAND), 3), 0.0], steps=[])
    for step in skill["steps"]:
        if "sweep" in step:
            step = {k: v for k, v in step.items() if k != "sweep"}
            step.update(by=[round(-s * far, 3), round(deep, 3), 0], t=round(0.4 + math.hypot(far, deep) / 0.30, 2))
        if "waist" in step and scene["edge"] > 0.28:            # deep in: the weight goes forward and the wrist may turn. The trunk only a little: bent, it lays the upper arm on the worktop
            step = dict(step, waist=0.15, lean=[0, 0.035], w=[1, 1, 1, 0.08, 0.08, 0.08])
        out["steps"].append(step)
    return out


# ------------------------------------------------------------------ the servo
class TouchServo(ManipServo):
    """ManipServo plus: `feel` (N; a `by` stroke at `v` that ends when the cells feel that much, blind: after `plan` metres), `grip` (close
    for at most so many s while the hand goes on by `creep`), `carry` (give up when the thing is lost), `wide` (open, thumb out of the way)."""
    mode, cells = "touch", None

    def start(self, skill, frame, state, kin=None):
        self.closing, self.wide, self.from_above = False, False, skill.get("grasp") == "top"
        self.stop, self.near, self.groped, self.want, self.aside, self.deeper = None, 0, 0, WANT, 0.0, 0
        self.effort, self.felt, self.lost, self.peak, self.slips, self.age = {}, {}, 0, 0.0, 0, 0
        super().start(skill, frame, state, kin)

    # -- the cells
    def _sense(self, state):
        t = ((state.get("senses") or {}).get("tactile") or {}) if self.mode == "touch" else {}
        self.cells = t.get(self.side)
        if self.cells:
            new = {k: sum(self.cells[i] for i in r) for k, r in CELLS.items()}
            self.felt = {k: v + 0.2 * (new[k] - v) for k, v in self.felt.items()} or new        # 10 ms

    def total(self):
        return sum(self.felt.values())

    def step(self, state, kin=None):
        self._sense(state)
        return super().step(state, kin)

    def _empty(self, state):
        """Do the fingers hold nothing? By touch if there is any, else by how far they have shut."""
        if self.cells:
            return self.total() < FEEL
        q, s = state["motors"]["q"], SIGN[self.side]
        if self.from_above:
            shut = pinch(0.004)
            return all(s * q[HAND[self.side][j]] < shut[j] for j in (3, 5)) and (self.stop is not None or max(self.w_tip) <= THROUGH)
        shut = [abs(s * q[HAND[self.side][j]] - FIST[j]) < 0.12 for j in (3, 4, 5, 6)]
        return all(shut)

    # -- the new verbs
    def _next(self, state):
        super()._next(state)
        if self.done:
            return
        s = self.seg
        self.count = 0
        if s.get("wide") or s.get("pinch", 0.0) > 0.0:
            self.closing, self.wide = False, True
            self.goal = WIDE if not self.from_above else pinch(APART)
        if "grip" in s:
            self.wide, self.closing, self.w_tip, self.want, self.stop = False, True, [APART, APART], WANT, None
            self.met = {"thumb": 0.0, "others": 0.0}
            self.effort = {f: EFFORT["start"] if self.cells else EFFORT["blind"] for f in FINGER}
            self.lost = 0
        if s.get("hand"):
            self.wide = self.closing = False

    def _advance(self, state, meas):
        s = self.seg
        if "feel" in s:
            self.t += DT
            far = math.sqrt(sum(c * c for c in s["by"]))
            stop = far if self.cells else min(far, s.get("plan", far))
            push = -sum(self.force[i] * s["by"][i] for i in (0, 1, 2)) / far > s.get("f", 99.0) and self.t > 0.3
            gone = min(stop, s["v"] * self.t)
            self.p_ref = [self.p0[i] + s["by"][i] / far * gone for i in (0, 1, 2)]
            self.count = self.count + 1 if self.cells and self.total() - self.felt["thumb"] > s["feel"] else 0     # the thumb may well brush along it
            if self.count >= 5 or gone >= stop or push:
                if push:
                    self.p_ref = [meas[i] - self.offset[i] for i in (0, 1, 2)]
                if self.cells and not self.from_above and self.felt["palm"] < 0.3 and self.deeper < DEEPER:       # only the fingers have it, or nothing: it stands further in
                    self.deeper += 1
                    out = 1 if self.side == "r" else -1
                    more = [{"by": [out * 0.06, 0, 0], "t": 0.4, "wait": 0.3}, {"by": [0, FURTHER, 0], "t": 0.4, "waist": 0.15, "need": 0.012}, s]
                    self.skill = dict(self.skill, steps=self.skill["steps"][:self.i + 1] + more + self.skill["steps"][self.i + 1:])
                self.log.append(("felt" if self.count >= 5 else "pushed" if push else "stroke", self.i, round(gone, 3), {k: round(v, 1) for k, v in self.felt.items()}))
                self._next(state)
            return
        if "grip" in s:
            self.t += DT
            k = min(1.0, self.t / s["grip"])
            self.p_ref = [self.p0[i] + s["creep"][i] * k for i in (0, 1, 2)]
            sure = self.cells and self.felt["thumb"] > 0.7 * WANT and max(self.felt["index"], self.felt["middle"]) > 0.7 * WANT
            self.count = self.count + 1 if sure else 0
            if self.t >= s["grip"] or self.count > 100:
                self.empty = self._empty(state) or self.from_above and self.stop is None
                self.peak = self.total()
                self.log.append(("empty" if self.empty else "grip", self.i, round(self.t, 2), {k: round(v, 1) for k, v in self.felt.items()}))
                if self.empty and self.groped < GROPES:
                    self._grope()
                else:
                    self.jam = self.jam or self.empty
                self._next(state)
            return
        if s.get("carry") and self.closing and not self.jam:
            self.lost = self.lost + 1 if self._empty(state) else 0
            if self.lost > 75:
                self.log.append(("lost", self.i, round(self.t, 2)))
                steps, self.lost = self.skill["steps"], 0
                if "over" in s or "over" in steps[self.i + 1] and self.t > 0.8 * s["t"]:       # over the basin: that is where it belongs
                    self.i += "over" not in s
                    self._next(state)
                elif "over" not in steps[self.i + 1] and self.groped < GROPES:                  # it fell back while being lifted: once more
                    self._grope(lifted=True)
                    self._next(state)
                else:
                    self.empty = self.jam = True
                return
        super()._advance(state, meas)

    def _grope(self, lifted=False):
        """Closed on nothing: up, over, down, again. The thumb alone felt it: it lies further in, the fingers alone: nearer. Without cells: in, then out.
        lifted: it slipped out on the way up, so it lies about where it was."""
        self.groped += 1
        steps, i = self.skill["steps"], self.i
        first = next(k for k, s in enumerate(steps) if "above" in s)                    # the step that ends above the thing, or beside it
        last = i - 1 if lifted else i                                                   # the grip
        down = last - next(k for k, s in enumerate(reversed(steps[:last + 1])) if "feel" in s)
        a, b = self.met["thumb"], self.met["others"]
        way = 0 if lifted or not self.from_above else (1 if a >= b else -1) if a + b > 0 else (1 if self.groped == 1 else -2)
        open_ = {"pinch": APART} if self.from_above else {"wide": 1}
        if self.from_above:
            self.aside += way * ASIDE
            back = [{"by": [0, 0, 0.0 if lifted else 0.06], "t": 0.4, **open_},
                    {"to": [0, self.aside, 0.08], "t": 0.6, "wait": 1.2, "need": 0.012, "waist": 0.4}]
        else:
            back = [{"by": [0.08 * (1 if self.side == "r" else -1), 0, 0.03], "t": 0.6, **open_}, dict(steps[first], t=0.8)] + steps[first + 1:down]
        self.skill = dict(self.skill, steps=steps[:i + 1] + back + steps[down:last + 1] + steps[i if lifted else i + 1:])
        self.log.append(("again" if lifted else "grope", way, {k: round(v, 2) for k, v in self.met.items()}))

    # -- the fingers
    def _touching(self, q):
        """Is the thing between thumb and fingers? Felt, or by both sides falling behind where they were sent."""
        if self.cells:
            a, b = self.felt["thumb"], max(self.felt["index"], self.felt["middle"])
            self.met["thumb"] += DT * a
            self.met["others"] += DT * b
            return a > 0.4 and b > 0.4
        s = SIGN[self.side]
        late = [max(abs(s * self.goal[j] - q[HAND[self.side][j]]) for j in FINGER[f]) > 0.15 for f in ("thumb", "middle", "index")]
        return late[0] and (late[1] or late[2])

    def _efforts(self):
        if not self.cells:
            return
        total = self.total()
        if "carry" in self.seg and total < 0.7 * self.peak and total > FEEL:        # it slips
            self.slips += 1
            self.peak = total
            self.log.append(("slip", self.i, round(self.t, 2), round(total, 1)))
            self.want = min(FIRM, 1.4 * self.want)
            for f in self.effort:
                self.effort[f] = min(EFFORT["top"], 1.3 * self.effort[f])
        self.peak = max(self.peak * (1 - 0.2 * DT), total)
        hard = max(self.felt[f] for f in FINGER) > MOST                 # what one finger feels the others push
        for f in self.effort:
            v = self.felt[f]
            rate = -0.5 if v > MOST else 0.0 if hard else 0.8 if v < self.want else -0.2 if v > 2.0 * self.want else 0.0
            self.effort[f] = clamp(self.effort[f] + rate * DT, 0.10, EFFORT["top"])

    def _command(self, q):
        out = super()._command(q)
        if not (self.wide or self.closing) or self.frozen:
            return out
        s = SIGN[self.side]
        if self.closing:
            self._efforts()
            if self.from_above:
                if self.stop is None:
                    for k, on in enumerate((self.felt["thumb"], max(self.felt["index"], self.felt["middle"])) if self.cells else (0.0, 0.0)):
                        if on < 0.4:                    # the side that feels the thing waits for the other one
                            self.w_tip[k] = max(THROUGH, self.w_tip[k] - RUN * DT)
                    self.near = self.near + 1 if self._touching(q) else 0
                    if self.near >= 10:
                        self.stop = {j: q[HAND[self.side][j]] for f in FINGER for j in FINGER[f]}
                        self.log.append(("between", self.i, round(self.t, 2), [round(v, 3) for v in self.w_tip]))
                elif all(s * (q[HAND[self.side][j]] - self.stop[j]) < 0.05 - PAST for j in (3, 5)):
                    self.stop, self.near = None, 0      # it turned or slid away under the push: close on
                self.goal = pinch(self.w_tip[1], self.w_tip[0])
            else:
                self.goal = FIST
        for f, joints in FINGER.items():
            for n, j in enumerate(joints):
                i = HAND[self.side][j]
                err, leash = s * self.goal[j] - q[i], 0.35
                if self.closing and j:
                    leash = self.effort[f] / KP
                    if self.stop and f == "thumb":      # the thumb is the anvil: it stays where it met the thing
                        err, leash = self.stop[j] - q[i], EFFORT["top"] / KP
                    elif self.stop:                     # and the fingers push against it
                        twin = HAND[self.side][j + (2 if f == "middle" else -2)]
                        push = min(self.effort[f] * (1.0, CURL)[n] / KP, max(0.0, s * (q[i] - self.stop[j]) + PAST))
                        err, leash = -s * push + TIE / KP * (q[twin] - q[i]), EFFORT["top"] / KP
                out["q"][i], out["kp"][i], out["kd"][i] = q[i] + clamp(err, -leash, leash), KP, KD
        return out


def install(rung, mode=None):
    """Give a TaskRung the grasp."""
    mode = mode or os.environ.get("GRASP", "touch")
    if mode == "off":
        return
    task = "PickPlaceCounterToSink"
    plain, mine = rung.pool[task], _skills()
    rung.servo = TouchServo(rung.ctx.robot)
    rung.servo.mode = mode
    see = rung.observe

    def observe(state):
        got = mode == "blind" or bool((state.get("senses") or {}).get("tactile"))
        low = LOW & set((state.get("task") or {}).get("lang", "").lower().split("from the")[0].split())
        kind = "top" if low or rung.tried == 1 else "side"         # after a miss a tall thing most likely lies on its side
        pool = [k for k in mine if k["grasp"] == kind] + plain if got and rung.tried < TRIES else plain
        if rung.acting is None and [k["id"] for k in pool] != [k["id"] for k in rung.pool[task]]:       # never under a hand at work: cells that die then leave it a blind grasp
            rung.pool[task] = pool
            if rung.choice and rung.choice["id"] not in [k["id"] for k in pool]:
                rung.choice = None
        see(state)
    rung.observe = observe
    judge = rung.on_result

    def on_result(r):
        judge(r)
        if r["id"].startswith("grasp") and not r["kept"]:
            rung.last = None                                    # nothing was swept to the rim, so there is nothing to fetch there
    rung.on_result = on_result
