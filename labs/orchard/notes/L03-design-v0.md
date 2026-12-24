# L03 design v0 (written before any code or score)

Question: which observation clock makes a moving hand useful?

World. The public G1 geometry (right arm chain, waist chain, torso-fixed head camera). The waist sways (exogenous). Four targets per
episode appear one after another on a fixed schedule; each drifts slowly in the world. The camera sends pixel + depth of the target, the own palm and
four landmarks. Frames arrive late. Joint encoders are prompt. The hand must close on each target within a time window: one close per target.
Camera has an unknown constant pixel bias per episode, so every policy must compare the seen palm with the palm its joints predict. This is
where a wrong capture time hurts while the hand moves; the waist sway is the second place.

Primary: closes with the true palm within tolerance of the true target / all targets. No close = failure.
Guards: wrong closes (far outside tolerance) and non-attempts. Diagnostics: clock error, hand travel.

One shared estimator and arm controller. An arm changes only one thing:
- base: capture = arrival (body clock) - calibrated mean delay; nearest encoder sample; hold last target position.
- A: capture = camera stamp as written. B: stamp + running median(arrival - stamp) - mean delay.
- C: base clock, interpolated encoder history. D: base clock, target extrapolated to now by fitted velocity.
- E: time at which joints best explain the seen palm; base clock if palm hardly moved or the match is bad.
- F: same with mapped landmarks and waist motion. G: palm + landmarks + median clock, within bounds around the base clock.
- H: base, but does not move or close on stale data.

Regimes: fixed delay (constant per episode, off nominal by a small unknown amount); jitter and dropouts (zero-mean, base stays calibrated);
drifting clock (camera stamp drifts, arrival does not: base should be immune, stamp users should not).
Every regime: deliberate stamp offset, foreign-hand palm detections, one bumped landmark in some episodes.

Causal prediction: G >= E > base with jitter; no arm beats base much with fixed delay; A loses everywhere; B gains with jitter and loses that
gain with drift. D gains only through target motion, which is not a clock effect.
How a neutral learner could beat us: estimate one constant lag per episode by regressing palm residual on palm velocity.
Disproof: G's gain with jitter is <= 0, or a shuffled-lag placebo of G gains as much.
