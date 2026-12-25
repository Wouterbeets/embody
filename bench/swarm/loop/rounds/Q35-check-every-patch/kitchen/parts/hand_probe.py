"""Finding a surface by touch: the `probe` step.

Contract
  Inputs   The step: probe (direction and farthest way, m), v (m/s), f (N), lag (m), at (expected contact, m), press (m), bar, dodge, hop, lip (m), must.
           meas (tool place, m) and self.force (N), both in fixture axes.
  Outputs  Touch: self.offset moved along the probe so that `at` fits what was felt, the reference left `press` deep, log ("touch", step, place).
  Start    When `hand_steps.py` takes up such a step.
  End      Touch: force over `f` (or behind by `lag` with half of it) at under 0.4 of the speed, for 15 ticks. Missed: the whole way and 0.3 s more.
           Stopped more than `bar` early with a `dodge`: log "bar", and the probe is put into the skill once more, moved aside.
  Failure  Stopped more than `lip` early: log "lip" and jam. Missed: log "missed", and jam only with `must`.
  Used by  `task_verdict.py` reads the log; the offset holds for all later steps of the skill.
  Numbers  BAR, PASSED (m); 15 ticks, 0.2 s, 0.4 of the speed, 0.3 s in the code; defaults v 0.06 m/s, f 6 N, press 0.01 m.
"""
import math

from robot_core import DT

BAR = 0.012                                 # m a probe may stop before the expected front; more is a handle bar met end-on (the eye reads short, never deep)
PASSED = 0.015                              # m a probe may swing back from its farthest point and still count as touching: no surface stands where the hand has been


class Probe:
    """Share of ManipServo: finding a surface by touch."""

    def _probe(self, state, meas, s):
        """One tick of a probe step: advance, and decide between touch, bar, lip and missed."""
        d = s['probe']
        far = math.sqrt(sum(c * c for c in d))
        u = [c / far for c in d]
        gone = min(far, s.get('v', 0.06) * self.t)
        self.p_ref = [self.p0[i] + u[i] * gone for i in (0, 1, 2)]
        push = -sum(self.force[i] * u[i] for i in (0, 1, 2))
        here = sum(meas[i] * u[i] for i in (0, 1, 2))
        v = s.get('v', 0.06)
        self.speed += 0.04 * ((here - self.last) / DT - self.speed) if self.last is not None else 0.0
        self.farthest = here if self.last is None else max(self.farthest, here)
        self.last = here
        ahead = sum((self.p_ref[i] + self.offset[i] - meas[i]) * u[i] for i in (0, 1, 2))
        firm = push > s.get('f', 6.0) or ahead > s.get('lag', 9.9) and push > 0.5 * s.get('f', 6.0)     # `lag`: a stretched arm pushes softly
        still = firm and self.speed < 0.4 * v and self.t > 0.2 and here > self.farthest - PASSED
        self.stalled = self.stalled + 1 if still else 0
        if self.stalled >= 15:
            touch = [meas[i] for i in (0, 1, 2)]
            want = s.get('at')                       # where contact should have been, fixture frame
            short = sum((want[m] - touch[m] + self.offset[m]) * u[m] for m in (0, 1, 2)) if want else 0.0
            if 'dodge' in s and short > s.get('bar', BAR):         # that was the end of a handle bar, not the front behind it: pass beside it
                steps, again = self.skill['steps'], {k: v for k, v in s.items() if k != 'dodge'}
                self.log.append(('bar', self.i, round(short, 3)))
                aside, rest = [{'to': list(self.p0), 't': 0.5}, {'by': [0, 0, 0], 'shift': s['dodge'], 't': 0.4}], steps[self.i + 1:]
                if 'hop' in s:                       # it stands on the thing: up, over its edge and down beside it; the next stroke is that much longer
                    up = [touch[m] - self.offset[m] - u[m] * s['hop'] for m in (0, 1, 2)]
                    aside = [{'to': up, 't': 0.5}, {'to': [a + b for a, b in zip(up, s['dodge'])], 't': 0.6, 'need': 0.03},
                             {'to': [a + b for a, b in zip(self.p0, s['dodge'])], 't': 0.8, 'need': 0.03}]
                    if rest and 'by' in rest[0]:
                        rest = [dict(rest[0], by=[a - b for a, b in zip(rest[0]['by'], s['dodge'])]), *rest[1:]]
                self.skill = dict(self.skill, steps=steps[:self.i + 1] + aside + [again] + rest)
                self.integ = [0.0, 0.0, 0.0]
                self._next(state)
                return
            if short > s.get('lip', 9.9):            # a worktop lip in front of the gap this motion needs: another one must do it
                self.log.append(('lip', self.i, round(short, 3)))
                self.jam = True
                return
            if want is not None:
                self.offset = [self.offset[i] + u[i] * sum((touch[m] - self.offset[m] - want[m]) * u[m]
                                                           for m in (0, 1, 2)) for i in (0, 1, 2)]
            self.p_ref = [touch[i] - self.offset[i] + u[i] * s.get('press', 0.01) for i in (0, 1, 2)]
            self.integ = [0.0, 0.0, 0.0]
            self.log.append(('touch', self.i, [round(c, 3) for c in touch]))
            self._next(state)
        elif gone >= far and self.t > far / s.get('v', 0.06) + 0.3:
            self.log.append(('missed', self.i))
            self.jam = s.get('must', False)
            self._next(state)
