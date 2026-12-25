"""Eyes: head-camera keypoints -> persistent 3D world tracks. Pure stdlib + libeye_net.so (own thread, never blocks).

Frames are paired with poses by the retina sequence number: the wire state that first carries a new
`retina.seq` was sampled on the very tick that frame was rendered, so its pose IS the capture pose.
No clock estimate, no latency calibration, and pipeline delay of any length is harmless.

    eye = Eye(ctx); eye.observe(state)      -> state["derived"]["tracks"]
    eye.find("drawer", near=(x, y, z))      -> tracks, nearest (or most trusted) first
    eye.front.fit(fx, fy, near=(x, y))      -> (offset along (fx, fy), sigma) | None

Contract
  Inputs   state: retina.seq and path, body pose, motors.q, spatial.clearance_8. ctx for the waist gaze. RETINA_PATH overrides the path.
  Outputs  derived.tracks: list of {id, cls, x, y, z (m), nx, ny, votes, doubt (m), score, age (ticks)}; derived.gaze_home; proposal "gaze" (`eye_gaze.py`).
  When     observe on every valid tick; new detections when the net has finished a frame. Empty at every new scene.
  Failure  Frames without a sure pose are dropped (self.lost counts those). A net that failed to load is tried again every 1000 ticks (net.error).
  Used by  `motor.py` as ctx.eye; `task_*.py`, `skill_*.py`, `pickplace_find.py` ask it.
  Parts    eye_detector (net) -> eye_camera (pixel to ray) -> eye_sightings (frame to tracks) -> eye_track, eye_tap, eye_things (what is kept) -> eye_answers
           (what is published); eye_front (counter front), eye_gaze (waist). Every old name stays importable from here.
  Numbers  TWINS (m between look-alike parts); in _capture 0.80 upright and 0.50 m pelvis height for a sure pose; 0.35 m, 4 px in _one_each.
"""
import math
import os
from collections import deque

from robot_core import Kin
from eye_answers import Answers
from eye_camera import CAM_POS, CAM_QUAT, CAM_ROT, CX, CY, Camera, FOCAL, H, W
from eye_detector import CLASSES, HERE, MAXK, Net, REC
from eye_front import FrontRange
from eye_gaze import Gaze, ease
from eye_sightings import Sightings
from eye_tap import Tap
from eye_things import Things
from eye_track import Track, noise_along, solve_sym


class Eye(Sightings, Answers):
    """The rung that `motor.py` runs as `ctx.eye`. The rest of its methods live in the modules named in the bases; all share one `self`."""
    SOLO = {"faucet", "spout"}
    TWINS = {"door": (0.04, 0.16), "coffee": (0.04, 0.10)}      # classes whose parts come side by side and look alike: how far apart (m)

    def __init__(self, ctx=None, retina=None):
        self.gaze = Gaze(ctx) if ctx else None
        self.path = retina or os.environ.get("RETINA_PATH")
        self.net = Net(self.path) if self.path else None
        self.front, self.ring = FrontRange(), deque(maxlen=32)    # (seq, tick, Camera | None)
        self.seq = self.done = 0
        self.tick, self.wait = None, 0
        self.frames = self.lost = 0
        self.own = bytes(4800)
        self.reset()

    def reset(self, reason="episode"):
        """a new scene empties the map; a telemetry fault does not (frames without a sure pose are dropped anyway)"""
        if reason == "episode":
            self.tracks, self.next_id, self.out, self.taps, self.things = [], 1, [], [], Things()
            self.front.hits.clear()
            self.ring.clear()
            self.glimpses = deque(maxlen=64)                    # (camera, pixels of cabinet handles, own body) of the latest frames
        if self.gaze:
            self.gaze.reset()

    def propose(self, state):
        return self.gaze.propose(state) if self.gaze else None

    def look(self, high=False):
        """Ask for a waist gaze this tick; True once it has shown everything it can from here."""
        return self.gaze.ask(high) if self.gaze else True

    def observe(self, state):
        tick, ret = state.get("tick", 0), state.get("retina") or {}
        if self.net is None or (self.net.error and tick >= self.wait):
            self.wait = tick + 1000
            if self.path or ret.get("path"):
                self.net = Net(self.path or ret["path"])
        seq = ret.get("seq", 0)
        if seq != self.seq:
            self._capture(state, tick, seq)
        self.tick = tick
        got = self.net.get(self.done) if self.net else None
        if got:
            self.done = got[0]
            shot = next((c for s, _, c in self.ring if s == got[0]), None)
            if shot is None:
                self.lost += 1
            else:
                self.frames += 1
                self.own = got[2]
                self.see(got[1], shot, tick)
            self.out = self.view(tick)
        elif self.taps:
            self.taps[tick % len(self.taps)].think()
        if not got:
            self.things.think()
        d = state.setdefault("derived", {})
        d["tracks"] = self.out
        if self.gaze:
            d["gaze_home"], self.gaze.home = self.gaze.home, False      # true for the one tick after the waist is back

    def _capture(self, state, tick, seq):
        whole = self.tick is not None and tick == self.tick + 1 and seq == self.seq + 1
        self.seq = seq
        b, m, sp = state["body"], state["motors"], state.get("spatial") or {}
        p, q = b["pelvis_pos"], b["pelvis_quat"]
        steady = b.get("upright", 0) > 0.80 and p[2] > 0.50 and b.get("valid", True)
        # a skipped state line means the pose may be a few ticks newer than the frame: do not use it
        self.ring.append((seq, tick, Camera(Kin(m["q"], q, p)) if whole and steady else None))
        if whole and steady and b.get("upright", 0) > 0.95 and sp.get("clearance_8"):
            self.front.add(p[0], p[1], sp["clearance_8"])

    @staticmethod
    def _sides(obs):
        """-1 / +1 for the left / right one of two twins side by side (a cabinet's handles, a coffee machine's start buttons), else 0.
        Seen from two places, the left one and the right one cross in a point in front of both that nothing else disproves."""
        out = [0] * len(obs)
        for i, a in enumerate(obs):
            near, far = Eye.TWINS.get(a[0], (0, 0))
            for b in obs[i + 1:] if far else ():
                k = 0.5 * (a[4] + b[4]) / FOCAL
                if b[0] == a[0] and near < abs(a[6] - b[6]) * k < far and abs(a[7] - b[7]) < 0.5 * abs(a[6] - b[6]):
                    j = obs.index(b, i + 1)
                    out[i], out[j] = (-1, 1) if a[6] < b[6] else (1, -1)
        return out

    @staticmethod
    def _one_each(obs):
        """A control panel has one start, one stop and one handle, and a pixel shows one of them: the best score wins.
        A sink has one faucet; two peaks on it in one frame would live on as two rival tracks."""
        out = []
        for o in sorted(obs, key=lambda o: -o[1]):
            if o[0] in Eye.SOLO and any(k[0] == o[0] and math.dist(k[2], o[2]) < 0.35 for k in out):
                continue
            if o[0].startswith("mw_") and any(
                    k[0] == o[0] and math.dist(k[2], o[2]) < 0.35 or k[0].startswith("mw_") and math.hypot(k[6] - o[6], k[7] - o[7]) < 4.0 for k in out):
                continue
            out.append(o)
        return out
