"""Portable K2 selector. Call once BEFORE the first K2 command; retain until K3."""
import hashlib
import json
import math
import sys
from pathlib import Path


def features(s):
    d, b, q = s['derived'], s['body'], s['motors']['q']
    # Four-fold orientation feature of the pelvis Z axis relative to the room.
    head = d['axes'][2]
    a = 4 * math.atan2(head[1], head[0])
    return [math.cos(a), math.sin(a), d['z'], d['xfz'], d['ylz'], d['upright'],
            d['rel_fwd'], d['rel_left'], *b['pelvis_vel'], *b['pelvis_angvel'],
            *b['foot_fn'], *[q[j] for j in (0, 1, 3, 4, 6, 7, 9, 10, 14, 15, 18, 22, 25)]]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


dot = getattr(math, 'sumprod', _dot)


class Swing:
    def __init__(self, path):
        with open(path) as f:
            w = json.load(f)
        self.mean, self.scale = w['mean'], w['scale']
        self.actions = w['actions']
        if not self.actions or not set(self.actions) <= set(range(240, 341, 10)):
            raise ValueError('unexpected candidate duration')
        self.w1, self.b1 = w['w1'], w['b1']
        self.wa = [row.pop() for row in self.w1]
        self.w2, self.b2 = w['w2'], w['b2']
        self.w3 = w['w3'][0]

    def choose(self, x, fallback=320):
        if len(x) != len(self.mean) or not all(map(math.isfinite, x)):
            return fallback
        x = [max(-5., min(5., (a - b) / c)) for a, b, c in zip(x, self.mean, self.scale, strict=True)]
        base = [dot(x, w) + b for w, b in zip(self.w1, self.b1, strict=True)]
        best, winner = -math.inf, fallback
        for ms in self.actions:
            u = (ms - 300) / 40
            h = [math.tanh(b + u * a) for b, a in zip(base, self.wa, strict=True)]
            z = [math.tanh(dot(h, w) + b) for w, b in zip(self.w2, self.b2, strict=True)]
            score = dot(z, self.w3)  # final bias is common to every timing
            if score > best:
                best, winner = score, ms
        return winner


class Canary:
    """Trial once per recovery, latch at K2 entry, leave all other timings alone."""

    def __init__(self, path, digest):
        self.model = None
        self.armed = True
        self.pending = None
        self.failures = self.stable = 0
        try:
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
                raise ValueError('weight mismatch')
            self.model = Swing(path)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            print('K2 disabled:', exc, file=sys.stderr, flush=True)
        else:
            print('K2 ready:', digest[:12], file=sys.stderr, flush=True)

    def watch(self, state):
        if self.armed or self.model is None:
            return
        d = state['derived']
        up = state.get('valid') and d['z'] >= .65 and d['upright'] >= .88 and d['sum_fn'] >= 150
        self.stable = self.stable + 1 if up else 0
        now = state['tick']
        if self.pending is not None and (self.stable >= 500 or now - self.pending >= 2500):
            ok = self.stable >= 500
            self.failures = 0 if ok else self.failures + 1
            print('K2 proxy', self.pending, now, 'upright' if ok else 'timeout', self.failures,
                  file=sys.stderr, flush=True)
            self.pending = None
            if self.failures >= 2:
                self.model = None
        if self.stable >= 500:
            self.armed = True
            self.stable = 0

    def select(self, state, strategy, baseline):
        if self.model is None or not self.armed or strategy != 'kip_up':
            return baseline
        self.armed = False
        try:
            tick = state['tick']
            if not state.get('valid') or not state['body']['valid'] or not state['derived']['min_m'] >= .4:
                print('K2 skip', tick, 'clearance/validity', file=sys.stderr, flush=True)
                return baseline
            x = features(state)
            # 4-fold yaw quadrant normalization (Astra allpose.py swing_choice):
            # preserves pyramidal cone, body-frame features, and four-fold heading.
            vx, vy = x[8], x[9]
            x[8], x[9] = max(((vx, vy), (-vy, vx), (-vx, -vy), (vy, -vx)), key=lambda v: v[1])
            m = self.model
            distance = max(abs((a - b) / c) for a, b, c in zip(x, m.mean, m.scale, strict=True))
            if not all(map(math.isfinite, x)) or distance > 3.5:
                print('K2 skip', tick, 'out-of-range', round(distance, 2), file=sys.stderr, flush=True)
                return baseline
            ms = m.choose(x, round(baseline * 1000))
            if ms not in (240, 260, 280, 300, 320, 340):
                return baseline
            print('K2 select', tick, 'baseline_ms', round(baseline * 1000), 'selected_ms', ms,
                  'distance', round(distance, 2), file=sys.stderr, flush=True)
            if ms != round(baseline * 1000):
                self.pending = tick
            return ms / 1000
        except (ValueError, TypeError, IndexError, KeyError, ArithmeticError) as exc:
            self.model = None
            print('K2 disabled:', exc, file=sys.stderr, flush=True)
            return baseline
