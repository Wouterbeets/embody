"""From one camera frame to the map: detections are matched to tracks, counted as votes, or start new tracks.

Contract
  Inputs   see(dets, cam, tick): detections of `eye_detector.py` and the Camera of the tick the frame was taken; self.own, the own-body mask.
  Outputs  self.tracks (`eye_track.py`), self.taps (`eye_tap.py`), self.things (`eye_things.py`), self.glimpses.
  When     Once per frame the net has finished, from `vision.py`.
  Failure  Detections on the own body, outside the picture or outside 0.1..3.5 m are dropped. A track that should have been seen and was not
           counts `gone`, and is dropped at min(40, 5 + 3 * votes).
  Used by  `eye_answers.view` publishes the result. expected() and hides() say whether a place was in clear view.
  Numbers  GATE (squared Mahalanobis distance), PLACED (m); score over 0.4 for a new track, over 0.3 for a loose object; in _merge 0.045 and 0.20 m.
"""
import itertools
import math

from robot_core import mat_vec as rot
from eye_camera import FOCAL, H, W
from eye_detector import CLASSES
from eye_tap import Tap
from eye_track import Track, noise_along


class Sightings:
    """Share of Eye: one frame's detections into tracks, votes and loose things."""
    VOTED = {"faucet", "coffee"}                                # small parts with a look-alike a few cm beside them: see Tap
    PLACED = 0.06          # m of doubt below which a handle's place tells which half of a pair it is
    GATE = 9.0             # squared Mahalanobis distance (2 across + 1 along)

    def see(self, dets, cam, tick):
        C, obs = cam.C, []
        self.glimpses.append((cam, [(d[2], d[3]) for d in dets if CLASSES[d[0]] == "door"], self.own))
        for c, score, u, v, depth, nc, on_body in dets:
            if on_body or not (0 <= u < W and 0 <= v < H) or not 0.1 < depth < 3.5:
                continue
            ray, k = cam.ray(u, v)
            r = depth * k
            n = rot(cam.R, nc)
            obs.append((CLASSES[c], score, tuple(C[i] + r * ray[i] for i in range(3)), ray, r, (n[0], n[1]), u, v))
        for o in obs:
            if o[0] in self.VOTED:
                self._tap(o[2], o[0]).add(C, o[3], o[4], o[1], o[5])
        for a, b in itertools.combinations([o for o in obs if o[0] == "coffee"], 2):
            du, dv, (near, far) = abs(a[6] - b[6]), abs(a[7] - b[7]), self.TWINS["coffee"]
            if near < math.hypot(du, dv) * 0.5 * (a[4] + b[4]) / FOCAL < far:
                self._tap(a[2], a[0]).stacked += (dv > 2 * du) - (du > 2 * dv)
        self.things.add(C, [(o[3], o[4], o[1]) for o in obs if o[0] == "object" and o[1] > 0.3], tick)
        obs = self._one_each([o for o in obs if o[0] != "object"])
        sides, unclear, spared = self._sides(obs), set(), set()
        pairs = []
        for i, (cls, score, p, ray, r, n, u, v) in enumerate(obs):
            for t in self.tracks:
                if t.cls != cls or sides[i] * t.side < 0:       # the left handle of a pair is never its right one
                    continue
                d = (p[0] - t.pos[0], p[1] - t.pos[1], p[2] - t.pos[2])
                a = d[0] * ray[0] + d[1] * ray[1] + d[2] * ray[2]
                x2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2] - a * a
                if x2 > 0.0225 or abs(a) > 0.6:
                    continue
                across, along = 0.012 + 0.012 * r, noise_along(r) + 0.02
                spread = t.sigma(ray)
                m = x2 / (across * across + 1e-4 * min(9.0, 9.0 / max(t.votes, 0.1)) + (0.15 * spread) ** 2) + a * a / (along * along + spread * spread)
                if m < self.GATE:
                    pairs.append((m, i, t))
            # one handle alone that fits both halves of a pair must not place either while their depth is still open
            both = [t for _, j, t in pairs if j == i and abs(t.side) > 0.5] if not sides[i] else ()
            if len({t.side > 0 for t in both}) == 2 and any(t.doubt() > self.PLACED for t in both):
                unclear.add(i)
                spared |= {t.id for t in both}
        pairs.sort(key=lambda e: e[0])
        used, hit = set(), set()
        for m, i, t in pairs:
            if i in used or i in unclear or t.id in hit:
                continue
            used.add(i)
            hit.add(t.id)
            _, score, p, ray, r, n, _, _ = obs[i]
            t.add(p, ray, r, C, n, score, tick)
            t.side += sides[i] * score
        for i, (cls, score, p, ray, r, n, _, _) in enumerate(obs):
            if i not in used and i not in unclear and score > 0.4:
                t = Track(self.next_id, cls, tick)
                self.next_id += 1
                t.add(p, ray, r, C, n, score, tick)
                t.side = sides[i] * score
                hit.add(t.id)
                self.tracks.append(t)
        for t in self.tracks:
            if t.id in hit:
                t.mates |= {o.id for o in self.tracks if o.cls == t.cls and o.id in hit and o is not t}
        for t in self.tracks:
            if t.id not in hit and t.id not in spared and self.expected(t, cam):
                t.gone += 1
        self.tracks = [t for t in self.tracks if t.gone < min(40, 5 + 3 * t.votes)]
        self._merge()

    def _tap(self, p, cls):
        tap = min((t for t in self.taps if t.cls == cls), key=lambda t: math.dist(t.at[:2], p[:2]), default=None)
        if tap is None or math.dist(tap.at[:2], p[:2]) > Tap.NEAR:
            tap = Tap(p, cls)
            self.taps = sorted(self.taps, key=lambda t: -len(t.rays))[:3] + [tap]       # a stray sighting makes way, not the real thing
        return tap

    def expected(self, t, cam):
        """Should this frame have shown the track? Only if it was once seen from about here and no limb is in the way."""
        if not any(math.dist(cam.C, c) < 0.15 for c, _ in t.views):
            return False
        s = cam.project(t.pos)
        return s is not None and 20 < s[0] < W - 20 and 20 < s[1] < H - 20 and s[2] < 1.8 and not self.hides(s[0], s[1])

    def hides(self, u, v, own=None):
        """is the robot's own body drawn within one cell of this pixel (latest frame, or the one `own` came with)?"""
        x, y, own = int(u) >> 2, int(v) >> 2, own or self.own
        return any(own[j * 80 + i] for j in range(max(0, y - 1), min(60, y + 2)) for i in range(max(0, x - 1), min(80, x + 2)))

    def _merge(self):
        """Tracks of a class that agree within their own uncertainty are one thing: pool their evidence.
        A pair split along the viewing ray (one too near, one too far) joins; neighbours across the ray do not."""
        L, dead = sorted(self.tracks, key=lambda t: -t.votes), set()
        for i, a in enumerate(L):
            if a.id in dead:
                continue
            for b in L[i + 1:]:
                if b.cls != a.cls or b.id in dead or a.side * b.side < 0:
                    continue
                far = math.dist(a.pos, b.pos)
                # a young track is too vague to tell from its neighbour
                if far < 0.045 or far < 0.20 and b.id not in a.mates and a.id not in b.mates and b.votes >= 3.0 and a.differs(b) < 4.0:
                    a.absorb(b)
                    dead.add(b.id)
        if dead:
            self.tracks = [t for t in self.tracks if t.id not in dead]
