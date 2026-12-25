**Controller** (`body/controller.py`, `wbc.c`, compiled at start)
Every tick it solves one whole-body constrained least-squares problem, with torque, friction, foot-twist and joint limits inside the solve. Balance is by capture point and foot placement. It estimates each trial's delay online and predicts the state forward. It also handles tilt jumps, weak knees, payload and new message layouts.

**Practice scores** (60 trials, 22.5 min)
- The exact final file ran only twice: shove:14 0.811, weak_knee:16 0.781, no falls.
- Near-final versions, no falls:
  - payload:13 0.883
  - shove:11 0.925
  - shove:14 0.824
  - weak_knee:12 0.718 and 0.727
- One near-final run fell once: shove:14, 0.733. I then widened the sideways step and slowed slightly for long delays.
- imu_bias (0.836) and new_firmware (0.837) last ran on an older, slower version. Ice last ran on a version before delay estimation (0.819).
- Slide was 0.16–0.29 and effort 0.14–0.18, so effort is fairly near its 0.20 ceiling.
- Layout "3.1" was only checked on a synthetic message; the real trials gave "2.0".

I expect 0.80–0.85 with occasional falls, mostly on shove, weak_knee and long-delay seeds.

**Wish I had known**
- Delay differs a lot by seed; estimating it stopped most falls.
- Accept early touchdowns (after 85% of the step, or 60% if within 0.22 m).
- Late in the step, foot height must outrank body height, or the foot lifts when support fails.
- Hip yaw range and hip pitch torque limit speed here.

**Notes that held**
- Whole-body solve, capture-point balance and reference path.
- Foot twist as the first speed limit; low heading weight.
- Tilt-jump and weak-knee detection, layout "2.0", climb cap, 0.22 m touchdown rule.
- About 0.26 s between touchdowns; real speed about 0.9 of the setting.

**Wrong or misleading here**
- Pelvis at 0.80 m: this short shin hits the ankle limit, so I used 0.86 m.
- Trunk mass and joint order (the interface gives this robot's).
- Half-cosine forward swing: replanning each tick worked better.
- Speed setting 2.4–2.5: I had falls at 2.1–2.2 until later fixes, and use 2.2 at most.
- Weak knee at 2.3 or more: I use 1.8 or less.
- Turning-circle rule: my version of it still orbited a waypoint, so I slow down more.

**Missing**
- Delay estimation, stance hip yaw limit, toe-in.

**Little use or untested**
- The ice card needed no action.
- The slow flat-foot tilt check and slowing before pushes were not used.
- Layout "3.1" never appeared in my trials.
