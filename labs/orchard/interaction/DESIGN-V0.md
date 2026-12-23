# Interaction test, first design (written before any code or score)

**Pair: L02 arm C (late look) with L03 arm G (bounded fused clock).**

Why this pair:
- L02's own counterexample is timing: at 0.30 s latency the late look is worse than none. A late frame is taken while the hand moves, so an error in its capture time becomes a position error. That is the quantity L03's clock estimates.
- Both use the same geometry, camera, filter inputs and kind of score, so one world can hold both. L07 with L08 would need contact memory on a grid where saves and movable obstacles coexist, and the L08 review found that its planner adds nothing over a last-resort rule.

Blind prediction (no code exists yet): the late look (A) gains; the clock (B) gains less before the reach than during it, because the hand is then still. So AB - A - B + control is positive, about +0.02 to +0.04, largest with a still waist.

Ways this can be wrong:
- Waist sway makes the clock useful before the reach too, so B gains there and the interaction is zero or negative.
- Target and fingertip share one camera image, so timing errors partly cancel in their difference and the clock is not needed.
- The two mechanisms fix the same failures, so together they are worth less than their sum (negative interaction).
- With only 8 frames the clock may not learn enough to help at all.

World: one reach to one target on the public G1 geometry. The waist sways and is measured. Drift, joint offsets and camera pose errors are not. A free-running camera delivers frames late, with no capture time. All arms attend 8 frames; attending one slows the reach. Shared filter, controller, path and charge.
- Control: 6 extra frames immediately before the reach (no 0.4 s staleness, which the L02 review criticised), clock = arrival minus true mean delay, and measurements trusted less the faster things move (what the L03 review asked for).
- A: the 6 frames attended from phase 0.60. B: control with the fused clock. AB: both.

New conditions: target geometry and start offsets from neither lab; error sizes drawn per reach from 0.5 to 1.25 times L02's; (1) nearly still waist with unknown constant delay, (2) swaying waist with unknown constant delay, (3) swaying waist with uneven delay, lost frames and drifting stamps.

Difficulty will be set from the control and from perfect-knowledge ceilings only, never from A, B or AB.
